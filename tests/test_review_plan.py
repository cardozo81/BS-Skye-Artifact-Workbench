import io
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path

from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE, PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.lots import LotService, SelectionError
from bs_skye_workbench.web_queries import artifact_versions
from unittest.mock import patch
from bs_skye_workbench.sql_static import SqlUnsupported
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.web_local import query
from test_recovered_shape import package


class ReviewPlanTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.ops=OperationalService(self.db,actor="synthetic",app_version="test")
        self.data={}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.data[path.name]) as stream:
                yield stream
        self.svc=CorrelationService(self.ops,opener=opener)
        self.catalog=self.svc.catalog
        self.lots=LotService(self.ops)
        self.base=Path.cwd()

    def version(self,name,product=PRODUCT,origin=Environment.DEV):
        self.data[name]=package(product)
        load=self.catalog.ingest(LoadContext(LoadMode.CATALOG,origin),[self.base/name]).load_id
        return self.db.execute("SELECT id FROM load_artifacts WHERE load_id=?",(load,)).fetchone()[0]

    def review(self,ids,sql,name="MigrationScript_product_2026-01-01.sql"):
        self.data[name]=sql.encode()
        revision=self.lots.create("synthetic","",Environment.DEV,ids)
        self.lots.confirm(revision)
        return self.svc.ingest_lot(revision,Environment.UAT,[self.base/name]).load_id

    def q(self,load,view,**kwargs):
        return query(self.ops,self.catalog,self.svc,{"view":view,"mode":"CORRELATION","id":load,**kwargs})

    def test_candidate_and_read_only_diagnostics(self):
        product=PRODUCT.replace(b" 0 false &amp; ' ",b" 12,50 ")
        aid=self.version("product.zip",product)
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        before=self.db.total_changes
        reasons=self.q(load,"review_reasons")
        self.assertEqual([(r[0],r[2]) for r in reasons],[("STRUCTURAL_CANDIDATE_REVIEW_REQUIRED",1)])
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(set(detail["checks"].values()),{"MATCH"})
        self.assertEqual(detail["scope_definition"][0],aid)
        self.assertEqual(detail["field"][3],"PRESENT")
        self.assertIn("12.50",detail["default_type"])
        self.assertIn("Revisão humana",detail["action"])
        self.assertEqual(detail["generation"],"BLOCKED")
        self.assertEqual(self.svc.summary(load)["confirmed_candidates"],0)
        self.assertEqual(self.db.total_changes,before)

    def test_catalog_suggestions_never_expand_frozen_scope(self):
        missing="44444444-4444-4444-4444-444444444444"
        selected=self.version("product.zip",PRODUCT.replace(ATTRIBUTE.encode(),missing.encode()))
        better=self.version("product.zip")
        other=self.version("product.zip",origin=Environment.PRD)
        load=self.review([selected],observed_statement(ROOT,ATTRIBUTE))
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"ATTRIBUTE_MISSING_OR_AMBIGUOUS")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(detail["checks"]["root"],"MATCH")
        self.assertEqual(detail["checks"]["attribute"],"NOT_OBSERVED")
        self.assertIsNone(detail["field"])
        candidates={r[0]:r for r in detail["root_suggestions"]}
        self.assertEqual(set(candidates),{selected,better})
        self.assertNotIn(other,candidates)
        self.assertEqual(candidates[selected][4:],(1,1,0))
        self.assertEqual(candidates[better][4:],(0,1,1))
        self.assertEqual({r[0] for r in detail["name_suggestions"]},{selected,better})
        self.assertEqual(self.svc.summary(load)["confirmed_candidates"],0)

    def test_different_root_and_filters(self):
        other_root="55555555-5555-5555-5555-555555555555"
        selected=self.version("product.zip",PRODUCT.replace(ROOT.encode(),other_root.encode()))
        outside=self.version("other.zip")
        load=self.review([selected],observed_statement(ROOT,ATTRIBUTE))
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"DEFINITION_NOT_OBSERVED")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(detail["scope_roots"],0)
        self.assertIsNone(detail["field"])
        self.assertEqual([r[0] for r in detail["root_suggestions"]],[outside])
        self.assertEqual([r[0] for r in detail["name_suggestions"]],[selected])
        self.assertEqual(detail["name_suggestions"][0][5],0)
        script=self.q(load,"review_scripts")[0]
        self.assertEqual(script[3:],(1,0,0,1))
        self.assertEqual(self.q(load,"review_blocks",script=script[0],review_state=row[6]),[row])
        self.assertEqual(self.q(load,"review_blocks",after=row[0]),[])
        self.assertEqual(self.q(load,"review_blocks",review_state="DEFAULT_EMPTY_IGNORED"),[])
        with self.assertRaises(ValueError):
            self.q(load,"review_blocks",script=999999)
        with self.assertRaises(ValueError):
            self.q(load,"review_block_detail",block=999999)

    def test_context_mismatch_is_not_a_default_proposal(self):
        aid=self.version("product.zip")
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE,header_text="other"))
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"TEXT_ID_MISMATCH")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(detail["checks"]["text_id"],"MISMATCH")
        self.assertEqual(detail["field"][3],"PRESENT")
        self.assertNotIn("preenchimento",detail["action"])
        self.assertEqual(detail["generation"],"BLOCKED")


    def test_reanalysis_reuses_original_occurrence_and_resolves_changed_scope(self):
        missing="44444444-4444-4444-4444-444444444444"
        old_version=self.version("product.zip",PRODUCT.replace(ATTRIBUTE.encode(),missing.encode()))
        new_version=self.version("product.zip")
        old=self.review([old_version],observed_statement(ROOT,ATTRIBUTE))
        self.assertEqual(self.q(old,"attribute_diagnosis"),[("NOT_OBSERVED","UUID do atributo não encontrado",1)])
        old_result=self.q(old,"review_blocks")
        old_sources=self.db.execute("SELECT artifact_id FROM sql_items WHERE load_id=?",(old,)).fetchall()
        rev=self.lots.create("replacement","",Environment.DEV,[new_version])
        self.lots.confirm(rev)
        options=self.q(old,"reuse_options")
        self.assertTrue(options["eligible"])
        self.assertIn(rev,[r[0] for r in options["lots"]])
        before={t:self.db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in
                ("load_artifacts","retained_sql_sources","catalog_items","snapshots","xml_nodes")}
        with patch.object(self.svc,"opener",side_effect=AssertionError("No original filesystem read")), \
             patch.object(self.svc.catalog,"_ingest_definitions",side_effect=AssertionError("No XML import")):
            result=self.svc.reanalyze_retained(old,rev)
        new=result.load_id
        self.assertNotEqual(old,new)
        self.assertEqual((result.succeeded,result.failed,result.cancelled),(1,0,0))
        self.assertEqual(self.db.execute("SELECT artifact_id FROM sql_items WHERE load_id=?",(new,)).fetchall(),old_sources)
        self.assertEqual(self.q(old,"review_blocks"),old_result)
        self.assertEqual(self.q(new,"review_blocks")[0][6],"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED")
        self.assertEqual(self.q(new,"attribute_diagnosis"),[])
        self.assertEqual(self.svc.summary(new)["confirmed_candidates"],0)
        comparison=self.q(new,"compare_reviews",source=old)
        self.assertTrue(comparison["same_sources"])
        self.assertEqual({r[0]:r[2:] for r in comparison["reasons"]},
            {"ATTRIBUTE_MISSING_OR_AMBIGUOUS":(1,0),"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED":(0,1)})
        self.assertEqual({t:self.db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in before},before)
        self.assertEqual(len(artifact_versions(self.db,"SQL_SCRIPT")),1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM audit_events WHERE load_id=? AND event_code='SQL_SOURCE_REUSED'",(new,)).fetchone(),(1,))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_reuse_rejects_wrong_context_and_corrupt_source_before_creating_load(self):
        aid=self.version("product.zip")
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        draft=self.lots.create("draft","",Environment.DEV,[aid])
        prd=self.version("prd.zip",origin=Environment.PRD)
        foreign=self.lots.create("foreign","",Environment.PRD,[prd])
        self.lots.confirm(foreign)
        before=self.db.execute("SELECT count(*) FROM loads").fetchone()
        for revision in (draft,foreign,999999):
            with self.assertRaises(SelectionError):
                self.svc.reanalyze_retained(load,revision)
        self.lots.confirm(draft)
        with patch.object(self.svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
            with self.assertRaises(SelectionError):
                self.svc.reanalyze_retained(load,draft)
        with self.assertRaises(SelectionError):
            self.svc.reanalyze_retained(load,draft,cancelled=lambda:True)
        self.assertEqual(self.db.execute("SELECT count(*) FROM loads").fetchone(),before)

    def test_attribute_diagnosis_distinguishes_collision_and_other_kind(self):
        other="44444444-4444-4444-4444-444444444444"
        collision=PRODUCT.replace(b"</Product>",f"<Unknown><UUID>{ATTRIBUTE}</UUID></Unknown></Product>".encode())
        aid=self.version("collision.zip",collision)
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        self.assertEqual(self.q(load,"attribute_diagnosis")[0][0::2],("AMBIGUOUS",1))
        unknown=PRODUCT.replace(ATTRIBUTE.encode(),other.encode()).replace(b"</Product>",
              f"<Unknown><UUID>{ATTRIBUTE}</UUID></Unknown></Product>".encode())
        aid=self.version("unknown.zip",unknown)
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        self.assertEqual(self.q(load,"attribute_diagnosis")[0][0::2],("KIND_OR_IDENTITY_MISMATCH",1))


    def test_reuse_keeps_all_distinct_import_occurrences_even_if_same_bytes(self):
        aid=self.version("product.zip")
        rev=self.lots.create("synthetic","",Environment.DEV,[aid])
        self.lots.confirm(rev)
        self.data["a.sql"]=self.data["b.sql"]=observed_statement(ROOT,ATTRIBUTE).encode()
        old=self.svc.ingest_lot(rev,Environment.UAT,[self.base/"b.sql",self.base/"a.sql"]).load_id
        original=self.db.execute("SELECT original_name,artifact_id FROM sql_items WHERE load_id=? ORDER BY ordinal",(old,)).fetchall()
        self.assertEqual(len({r[1] for r in original}),2)
        new=self.svc.reanalyze_retained(old,rev).load_id
        self.assertEqual(self.db.execute("SELECT original_name,artifact_id FROM sql_items WHERE load_id=? ORDER BY ordinal",(new,)).fetchall(),original)
        self.assertEqual(self.db.execute("SELECT count(*) FROM retained_sql_sources").fetchone(),(1,))
        self.assertEqual(self.q(new,"compare_reviews",source=old)["same_sources"],True)
        self.assertEqual({r[6] for r in self.q(new,"review_blocks")},{"AMBIGUOUS_SQL_PAIR_OBSERVED"})

    def test_reuse_missing_source_blocks_entire_batch(self):
        aid=self.version("product.zip")
        rev=self.lots.create("synthetic","",Environment.DEV,[aid])
        self.lots.confirm(rev)
        self.data["ok.sql"]=observed_statement(ROOT,ATTRIBUTE).encode()
        self.data["empty.sql"]=b""
        old=self.svc.ingest_lot(rev,Environment.UAT,[self.base/"ok.sql",self.base/"empty.sql"]).load_id
        options=self.q(old,"reuse_options")
        self.assertFalse(options["eligible"])
        self.assertEqual([r[5] for r in options["scripts"]],["AVAILABLE","UNAVAILABLE"])
        before=self.db.execute("SELECT count(*) FROM loads").fetchone()
        with self.assertRaises(SelectionError):
            self.svc.reanalyze_retained(old,rev)
        self.assertEqual(self.db.execute("SELECT count(*) FROM loads").fetchone(),before)

    def test_retained_source_preflight_replays_complete_order_without_writes(self):
        from bs_skye_workbench.source_preflight import verify_review_sources
        aid=self.version("product.zip")
        rev=self.lots.create("synthetic","",Environment.DEV,[aid])
        self.lots.confirm(rev)
        self.data["b.sql"]=observed_statement(ROOT,ATTRIBUTE).encode()
        self.data["a.sql"]=self.data["b.sql"]
        load=self.svc.ingest_lot(rev,Environment.UAT,[self.base/"b.sql",self.base/"a.sql"]).load_id
        expected=self.db.execute("SELECT id FROM sql_items WHERE load_id=? ORDER BY ordinal",(load,)).fetchall()
        before=self.db.total_changes
        progress=[]
        with patch.object(self.svc,"opener",side_effect=AssertionError("No original file access")):
            report=verify_review_sources(self.svc,load,progress=lambda done,total:progress.append((done,total)))
        self.assertEqual(progress,[(0,2),(1,2),(2,2)])
        self.assertTrue(report["all_observed_records_match"])
        self.assertEqual(report["scripts"],[(row[0],"REPLAY_MATCH_OBSERVED") for row in expected])
        self.assertEqual(report["counts"],{"REPLAY_MATCH_OBSERVED":2})
        self.assertTrue(report["all_records_match"])
        self.assertEqual(report["coverage"],"INDETERMINATE")
        self.assertEqual(report["generation"],"BLOCKED")
        self.assertEqual(self.db.total_changes,before)

    def test_retained_source_preflight_rejects_missing_and_corrupt_sources(self):
        from bs_skye_workbench.source_preflight import verify_review_sources
        aid=self.version("product.zip")
        rev=self.lots.create("synthetic","",Environment.DEV,[aid])
        self.lots.confirm(rev)
        self.data["ok.sql"]=observed_statement(ROOT,ATTRIBUTE).encode()
        self.data["empty.sql"]=b""
        load=self.svc.ingest_lot(rev,Environment.UAT,[self.base/"ok.sql",self.base/"empty.sql"]).load_id
        report=verify_review_sources(self.svc,load)
        self.assertFalse(report["all_records_match"])
        self.assertFalse(report["all_observed_records_match"])
        self.assertEqual(report["counts"],{"REPLAY_MATCH_OBSERVED":1,"SOURCE_UNAVAILABLE":1})
        with patch.object(self.svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
            report=verify_review_sources(self.svc,load)
        self.assertEqual(report["counts"],{"SOURCE_INTEGRITY_OR_PARSE_FAILED":1,"SOURCE_UNAVAILABLE":1})
        self.assertEqual(report["generation"],"BLOCKED")

    def test_retained_source_preflight_preserves_bom_and_crlf_offsets(self):
        from bs_skye_workbench.source_preflight import verify_review_sources
        aid=self.version("product.zip")
        rev=self.lots.create("synthetic","",Environment.DEV,[aid])
        self.lots.confirm(rev)
        sql=observed_statement(ROOT,ATTRIBUTE).replace("\r\n","\n").replace("\n","\r\n")
        self.data["bom.sql"]=b"\xff\xfe"+sql.encode("utf-16-le")
        load=self.svc.ingest_lot(rev,Environment.UAT,[self.base/"bom.sql"]).load_id
        report=verify_review_sources(self.svc,load)
        self.assertEqual(report["counts"],{"REPLAY_MATCH_OBSERVED":1})
        self.assertTrue(report["all_records_match"])
        self.assertEqual(report["generation"],"BLOCKED")

    def test_preflight_cancel_rolls_back_only_own_read_transaction(self):
        from bs_skye_workbench.source_preflight import verify_review_sources
        aid=self.version("product.zip")
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        before=self.db.total_changes
        def stop_after_progress(done,total):
            if done:
                raise InterruptedError
        with self.assertRaises(InterruptedError):
            verify_review_sources(self.svc,load,progress=stop_after_progress)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.db.total_changes,before)
        self.assertTrue(verify_review_sources(self.svc,load)["all_observed_records_match"])

    def test_preflight_separates_unsupported_from_observed(self):
        from bs_skye_workbench.source_preflight import verify_review_sources
        aid=self.version("product.zip")
        load=self.review([aid],"/* -- Add attribute unsupported */")
        report=verify_review_sources(self.svc,load)
        self.assertEqual(report["counts"],{"REPLAY_MATCH_UNSUPPORTED":1})
        self.assertTrue(report["all_records_match"])
        self.assertFalse(report["all_observed_records_match"])
        self.assertEqual(report["generation"],"BLOCKED")
