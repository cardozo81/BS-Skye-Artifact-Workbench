import io
import unittest
import zipfile
from dataclasses import replace
from bs_skye_workbench.config import IngestLimits
from bs_skye_workbench.ingestion import BatchBudget, IngestError, inspect_archive


def fixture(entries, method=zipfile.ZIP_DEFLATED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=method) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return stream


class IngestionTests(unittest.TestCase):
    def inspect(self, entries, limits=IngestLimits()):
        events = []
        result = inspect_archive(fixture(entries), events.append, budget=BatchBudget(limits))
        return result, events

    def test_incremental_utf16_and_namespace(self):
        xml = '<?xml version="1.0" encoding="UTF-16"?><r xmlns="urn:test"><v> 0 false &amp; x </v></r>'
        result, events = self.inspect([("sample.xml", xml.encode("utf-16"))], replace(IngestLimits(), chunk_bytes=13))
        self.assertEqual(result.xml_members, 1)
        self.assertIn("urn:test}v", [e.name for e in events])
        self.assertEqual("".join(e.text for e in events if e.kind=="text"), " 0 false & x ")

    def test_invalid_names_and_collisions(self):
        for name in ("../x.xml", "/x.xml", "C:/x.xml", "a\\x.xml", "CON.xml", "x.xml:stream"):
            with self.subTest(name=name), self.assertRaises(IngestError):
                self.inspect([(name, "<r/>")])
        with self.assertRaises(IngestError):
            self.inspect([("A.xml", "<r/>"), ("a.xml", "<r/>")])
        with self.assertRaises(IngestError):
            self.inspect([("a", "x"), ("a/b.xml", "<r/>")])

    def test_link_and_bad_crc(self):
        link = zipfile.ZipInfo("link.xml")
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        with self.assertRaises(IngestError):
            self.inspect([(link, "target")])
        raw = fixture([("a.xml", "<r>abc</r>")], zipfile.ZIP_STORED).getvalue()
        with self.assertRaises(IngestError):
            inspect_archive(io.BytesIO(raw.replace(b"abc", b"xyz", 1)), lambda e: None, budget=BatchBudget(IngestLimits()))

    def test_xml_rejections(self):
        for xml in ('<!DOCTYPE r [<!ENTITY e "x">]><r>&e;</r>', '<!DOCTYPE r SYSTEM "file:///secret"><r/>', '<r>', '<?xml version="1.0" encoding="ISO-8859-1"?><r/>'):
            with self.subTest(xml=xml), self.assertRaises(IngestError):
                self.inspect([("a.xml", xml)])
        with self.assertRaises(IngestError):
            self.inspect([("a.xml", "<r><x/></r>")], replace(IngestLimits(), max_depth=1))

    def test_limits_and_batch(self):
        with self.assertRaises(IngestError):
            self.inspect([("a.xml", "<r>abc</r>")], replace(IngestLimits(), max_member_bytes=5))
        with self.assertRaises(IngestError):
            self.inspect([("a.xml", "<r>abc</r>")], replace(IngestLimits(), max_ratio=1, max_member_bytes=1))
        budget = BatchBudget(replace(IngestLimits(), max_files=1))
        inspect_archive(fixture([("a.xml", "<r/>")]), lambda e: None, budget=budget)
        with self.assertRaises(IngestError):
            inspect_archive(fixture([("b.xml", "<r/>")]), lambda e: None, budget=budget)


    def test_forged_declared_size_and_pending_token(self):
        import struct
        raw=bytearray(fixture([("a.xml","<r>"+("x"*10000)+"</r>")]).getvalue())
        central=raw.index(b"PK\x01\x02")
        struct.pack_into("<I",raw,22,5)
        struct.pack_into("<I",raw,central+24,5)
        with self.assertRaises(IngestError):
            inspect_archive(io.BytesIO(raw),lambda e:None,budget=BatchBudget(IngestLimits()))
        with self.assertRaises(IngestError):
            self.inspect([("a.xml",'<r attr="'+("x"*8192)+'"/>')],replace(IngestLimits(),max_token_bytes=1024,chunk_bytes=512))
