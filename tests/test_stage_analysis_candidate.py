"""Distribution-only tests; fake runtime bytes are never executed."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("stage_candidate",ROOT/"scripts"/"stage-analysis-candidate.py")
stage=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


def zip_bytes(files, compression=zipfile.ZIP_STORED):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=compression) as z:
        for name,raw in files:
            z.writestr(name,raw)
    return out.getvalue()


def fixture():
    files={name:("fake bytes: "+name).encode("ascii") for name in stage.release.REQUIRED}
    record=stage.release.parse_json(stage.RECORD.read_bytes())
    manifest={k:record[k] for k in ("kind","commit","runtime")}
    manifest["files"]={name:stage.digest(raw) for name,raw in files.items()}
    files["manifest.json"]=json.dumps(manifest).encode("ascii")
    raw=zip_bytes(sorted(files.items()))
    return raw,{**record,"package_sha256":stage.digest(raw)},files


class TransportTests(unittest.TestCase):
    def test_explicit_trusted_candidate_records(self):
        self.assertEqual(set(stage.RECORDS),{"op8","op9","op10","op15","uiv2","uiv2r1","op16","op17","op19","op20","op21rc1","op23final","op23finalr1","op23finalr2"})
        self.assertEqual(stage.RECORDS["op8"],stage.RECORD)
        records=[stage.release.parse_json(stage.RECORDS[key].read_bytes())
                 for key in ("op8","op9","op10","op15","uiv2","uiv2r1","op16","op17","op19","op20","op21rc1","op23final","op23finalr1","op23finalr2")]
        self.assertEqual(records[0]["inner_name"],"OP8-REVIEWED-BUNDLE-candidate.zip")
        self.assertEqual(records[1]["inner_name"],"OP9-OPERATIONAL-READINESS-candidate.zip")
        self.assertEqual(records[2]["inner_name"],"OP10-HOMOLOGATION-PREP-candidate.zip")
        self.assertEqual(records[3]["inner_name"],"OP15-CATALOG-LOT-candidate.zip")
        self.assertEqual(records[4]["inner_name"],"UI-V2-OP15-candidate.zip")
        self.assertEqual(records[5]["inner_name"],"UI-V2-OP15-candidate.zip")
        self.assertEqual(records[6]["inner_name"],"OP16-HUMAN-TEST-candidate.zip")
        self.assertEqual(records[7]["inner_name"],"OP17-CONTROLLED-REVIEW-candidate.zip")
        self.assertEqual(records[8]["inner_name"],"OP19-QUALIFICATION-PREP-candidate.zip")
        self.assertEqual(records[9]["inner_name"],"OP20-REVIEW-INTEGRITY-candidate.zip")
        self.assertEqual(records[10]["inner_name"],"OP21-RC1-candidate.zip")
        self.assertEqual(records[11]["inner_name"],"OP23-FINAL-candidate.zip")
        self.assertEqual(records[12]["inner_name"],"OP23-FINAL-R1-candidate.zip")
        self.assertEqual(records[13]["inner_name"],"OP23-FINAL-R2-candidate.zip")
        self.assertEqual(len({r["commit"] for r in records}),14)
        self.assertEqual(len({r["package_sha256"] for r in records}),14)
        self.assertEqual(records[-1]["scope"],"HOMOLOGATION_GENERATION_CANDIDATE")
        self.assertEqual(stage.record_scope(records[-1]),{"scope":"VERSIONED_HOMOLOGATION_CODE_ONLY","generation":"NOT_STARTED"})
        for record in records:
            self.assertEqual(record["scope"],"ANALYSIS_CANDIDATE_ONLY" if record not in records[-3:] else "HOMOLOGATION_GENERATION_CANDIDATE")
            self.assertEqual(record["status"],"CI_PASS_NOT_OPERATIONAL_ACCEPTANCE")
            self.assertTrue(stage.release.hex_digest(record["package_sha256"],64))


    def test_direct_and_compressed_outer_same_pinned_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw,record,_=fixture()
            inner=Path(tmp)/"renamed-download.zip"
            inner.write_bytes(raw)
            self.assertEqual(stage.resolve_inner(inner,record),(raw,"INNER"))
            outer=Path(tmp)/"outer.zip"
            outer.write_bytes(zip_bytes([(record["inner_name"],raw),("SHA256.txt",b"untrusted transport note")],
                                       zipfile.ZIP_DEFLATED))
            self.assertEqual(stage.resolve_inner(outer,record),(raw,"OUTER"))

    def test_wrong_hash_and_ambiguous_transport_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw,record,_=fixture()
            package=Path(tmp)/"download.zip"
            package.write_bytes(zip_bytes([(record["inner_name"],raw+b"x")]))
            with self.assertRaisesRegex(stage.release.VerificationError,"PACKAGE_HASH"):
                stage.resolve_inner(package,record)
            package.write_bytes(zip_bytes([(record["inner_name"],raw),("nested/"+record["inner_name"],raw)]))
            with self.assertRaisesRegex(stage.release.VerificationError,"TRANSPORT_INNER_COUNT"):
                stage.resolve_inner(package,record)
            package.write_bytes(zip_bytes([("../"+record["inner_name"],raw)]))
            with self.assertRaisesRegex(stage.release.VerificationError,"TRANSPORT_INNER_FORMAT"):
                stage.resolve_inner(package,record)

    def test_unrelated_zip_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            _,record,_=fixture()
            package=Path(tmp)/"download.zip"
            package.write_bytes(zip_bytes([("Definition.xml",b"x")]))
            with self.assertRaisesRegex(stage.release.VerificationError,"TRANSPORT_INNER_COUNT"):
                stage.resolve_inner(package,record)


@unittest.skipUnless(os.name=="nt","Windows no-replace staging")
class StagingTests(unittest.TestCase):
    def test_extracted_inventory_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            raw,record,files=fixture()
            package=root/"download.zip"
            package.write_bytes(zip_bytes([(record["inner_name"],raw)]))
            result=stage.stage(package,root,record)
            target=Path(result["application"])
            self.assertEqual(result["workspace"],"NOT_OPENED")
            self.assertEqual(result["generation"],"BLOCKED")
            self.assertEqual({p.relative_to(target).as_posix():p.read_bytes()
                              for p in target.rglob("*") if p.is_file()},files)
            sentinel=target/"retained.txt"
            sentinel.write_bytes(b"preserve")
            with self.assertRaisesRegex(stage.release.VerificationError,"INSTALL_EXISTS"):
                stage.stage(package,root,record)
            self.assertEqual(sentinel.read_bytes(),b"preserve")
            self.assertFalse(list(root.glob(".bs-skye-stage-*")))

    def test_invalid_manifest_no_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            _,record,files=fixture()
            files["INICIAR.cmd"]+=b"x"
            raw=zip_bytes(sorted(files.items()))
            package=root/"download.zip"
            package.write_bytes(raw)
            with self.assertRaisesRegex(stage.release.VerificationError,"MEMBER_HASH"):
                stage.stage(package,root,{**record,"package_sha256":stage.digest(raw)})
            self.assertEqual(list(root.iterdir()),[package])

    def test_workspace_marker_refused_without_modifying(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            raw,record,_=fixture()
            package=root/"download.zip"
            package.write_bytes(raw)
            marker=root/"analysis-workspace.v1"
            marker.write_bytes(b"workspace marker")
            child=root/"code"
            child.mkdir()
            with self.assertRaisesRegex(stage.release.VerificationError,"INSTALL_WORKSPACE"):
                stage.stage(package,child,record)
            self.assertEqual(marker.read_bytes(),b"workspace marker")
            self.assertEqual(list(child.iterdir()),[])
