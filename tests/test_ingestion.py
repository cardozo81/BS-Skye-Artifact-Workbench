import io
import struct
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


def raw_name_fixture(name):
    """Escreve bytes de nome nos dois cabeçalhos sem normalização do host."""
    encoded = name.encode("ascii")
    placeholder = "x" * len(encoded)
    raw = bytearray(fixture([(placeholder, "<r/>")]).getvalue())
    central = raw.index(b"PK\x01\x02")
    local_length = struct.unpack_from("<H", raw, 26)[0]
    central_length = struct.unpack_from("<H", raw, central + 28)[0]
    assert local_length == central_length == len(encoded)
    raw[30:30 + local_length] = encoded
    raw[central + 46:central + 46 + central_length] = encoded
    return io.BytesIO(raw)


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
        for name in ("../x.xml", "/x.xml", "C:/x.xml", "C:x.xml", "a\\x.xml",
                     "CON.xml", "x.xml:stream", "a//x.xml", "x.xml\x00", "a//"):
            with self.subTest(name=name), self.assertRaisesRegex(IngestError, "^ZIP_PATH$"):
                inspect_archive(raw_name_fixture(name), lambda e: None,
                                budget=BatchBudget(IngestLimits()))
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


    def test_unicode_path_alias_and_valid_nested_name(self):
        import zlib
        info = zipfile.ZipInfo("safe.xml")
        alias = b"other.xml"
        payload = struct.pack("<BI", 1, zlib.crc32(b"safe.xml")) + alias
        info.extra = struct.pack("<HH", 0x7075, len(payload)) + payload
        with self.assertRaisesRegex(IngestError, "^ZIP_PATH_ALIAS$"):
            self.inspect([(info, "<r/>")])
        result, events = self.inspect([("folder/", b""), ("folder/safe.xml", "<r/>")])
        self.assertEqual(result.xml_members, 1)
        self.assertTrue(all(e.member == "folder/safe.xml" for e in events))

    def test_history_reparse_deferred_after_multiple_chunks(self):
        import base64
        import random
        # Deterministic synthetic history, no real payloads. A substantial
        # prefix ensures a deferred index must not be interpreted as byte zero.
        rng=random.Random(17)
        prefix="<History>"+("<Entry>synthetic</Entry>"*100000)
        value=base64.b64encode(rng.randbytes(1050000)).decode("ascii")
        xml=prefix+'<Entry payload="'+value+'"/></History>'
        result,events=self.inspect([("history.log",xml)])
        self.assertEqual(result.xml_members,1)
        self.assertEqual([e.attributes for e in events if e.kind=="start" and e.attributes],
                         [(("payload",value),)])

    def test_history_budget_does_not_extend_current_document(self):
        import base64
        import random
        value=base64.b64encode(random.Random(19).randbytes(1050000)).decode("ascii")
        for root,body in (("Product",'<Entry payload="'+value+'"/>'),
                          ("Product",'<History><Entry payload="'+value+'"/></History>'),
                          ("History xmlns=\"urn:synthetic\"",'<Entry payload="'+value+'"/>')):
            close=root.split()[0]
            with self.subTest(root=root),self.assertRaises(IngestError):
                self.inspect([("any.log",f"<{root}>{body}</{close}>")])
        too_large=base64.b64encode(random.Random(20).randbytes(3300000)).decode("ascii")
        with self.assertRaises(IngestError):
            self.inspect([("history.log",'<History><Entry payload="'+too_large+'"/></History>')])
        with self.assertRaises(IngestError):
            self.inspect([("history.log","<History><!--"+("x"*8192)+"--></History>")],
                         replace(IngestLimits(),max_history_token_bytes=1024,chunk_bytes=512,max_ratio=1000))


    def test_large_history_event_preserves_all_attributes(self):
        # Synthetic 3 Mi-character aggregate, deliberately above the old 2 Mi limit.
        value = "x" * (3 * 1024**2)
        attrs = ' payload="' + value + '"' + ''.join(f' a{i}="v"' for i in range(6))
        xml = "<History><Entry" + attrs + "/></History>"
        for encoding in ("utf-8", "utf-16"):
            with self.subTest(encoding=encoding):
                events = []
                result = inspect_archive(fixture([("history.log", xml.encode(encoding))],
                    zipfile.ZIP_STORED), events.append, budget=BatchBudget(IngestLimits()))
                self.assertEqual(result.xml_members, 1)
                actual = next(e.attributes for e in events if e.name == "Entry" and e.kind == "start")
                self.assertEqual(dict(actual), {"payload":value, **{f"a{i}":"v" for i in range(6)}})
        for root, close in (("Product","Product"), ("Product><History","History></Product"),
                            ('History xmlns="urn:test"',"History")):
            with self.subTest(root=root), self.assertRaises(IngestError):
                inspect_archive(fixture([("history.log", "<"+root+"><Entry"+attrs+"/></"+close+">")],
                    zipfile.ZIP_STORED), lambda e:None, budget=BatchBudget(IngestLimits()))

    def test_history_character_limit_exact_boundary_and_pending_guard(self):
        limit = IngestLimits().max_history_token_bytes
        # start event counts element name plus attribute name and value.
        for length, accepted in ((limit-len("Entry")-len("payload"),True),
                                 (limit-len("Entry")-len("payload")+1,False)):
            xml = '<History><Entry payload="' + ("x"*length) + '"/></History>'
            raw = fixture([("history.log",xml)],zipfile.ZIP_STORED)
            if accepted:
                self.assertEqual(inspect_archive(raw,lambda e:None,budget=BatchBudget(IngestLimits())).xml_members,1)
            else:
                with self.assertRaisesRegex(IngestError,"^XML_TOKEN_LIMIT$"):
                    inspect_archive(raw,lambda e:None,budget=BatchBudget(IngestLimits()))
        # An unterminated token cannot grow indefinitely.
        xml = '<History><Entry payload="' + ("x"*(9*1024**2))
        with self.assertRaisesRegex(IngestError,"^XML_PENDING_TOKEN_LIMIT$"):
            inspect_archive(fixture([("history.log",xml)],zipfile.ZIP_STORED),
                            lambda e:None,budget=BatchBudget(IngestLimits()))
