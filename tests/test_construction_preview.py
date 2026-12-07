import io
import unittest
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.construction_preview import block_edits, apply_preview, preview_view
from bs_skye_workbench.literal_codec import represent
from bs_skye_workbench.sql_static import analyze_sql
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE, PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
import test_review_plan


class PreviewByteTests(unittest.TestCase):
    def test_exact_patch_bom_and_line_endings(self):
        for enc,bom in (("ascii",b""),("utf-8",b"\xef\xbb\xbf"),("utf-16-le",b"\xff\xfe"),("utf-16-be",b"\xfe\xff")):
            for value in ("  ", "O'Brien", "a\\b\r\n😀", "*/"):
                text = "-- synthetic\r\n"+observed_statement(ROOT, ATTRIBUTE)+"SELECT 1;\r\n"
                raw = bom+text.encode(enc)
                block = analyze_sql(io.BytesIO(raw)).blocks[0]
                literal = represent(value)
                edited = apply_preview(raw, block_edits(raw,enc,block,literal))
                expected = text.replace("/* -- Add attribute", " -- Add attribute",1).replace("r.uuid, '', 0","r.uuid, "+literal.sql+", 0",1).replace("\r\n*/\r\n","\r\n\r\n",1)
                self.assertEqual(edited,bom+expected.encode(enc))
                self.assertEqual(raw,bom+text.encode(enc))

    def test_never_overwrite(self):
        for value in ("' '","'0'","NULL","'filled'"):
            raw = observed_statement(ROOT,ATTRIBUTE,value).encode()
            block = analyze_sql(io.BytesIO(raw)).blocks[0]
            with self.assertRaises(IntegrityError):
                block_edits(raw,"ascii",block,represent("new"))


# Reuse the actual ingestion/review fixture without re-running its tests.
class PreviewIntegrationTests(unittest.TestCase):
    setUp = test_review_plan.ReviewPlanTests.setUp
    version = test_review_plan.ReviewPlanTests.version
    review = test_review_plan.ReviewPlanTests.review
    q = test_review_plan.ReviewPlanTests.q

    def test_preview_real_services_read_only(self):
        aid = self.version("product.zip", PRODUCT.replace(b" 0 false &amp; ' ", b"   "))
        load = self.review([aid], observed_statement(ROOT,ATTRIBUTE))
        item = self.q(load,"review_scripts")[0][0]
        before = self.db.total_changes
        data = self.q(load,"construction_preview",script=item)
        self.assertEqual(data["status"],"SIMULATION_ONLY")
        self.assertEqual(data["totals"]["simulated"],1)
        self.assertEqual(data["totals"]["with_alerts"],1)
        self.assertEqual(data["blocks"][0]["alerts"],["WHITESPACE_ONLY","LEADING_WHITESPACE","TRAILING_WHITESPACE"])
        self.assertEqual(data["byte_verification"],"PASS")
        self.assertEqual(data["generation"],"BLOCKED")
        self.assertEqual(data["coverage"],"INDETERMINATE")
        result = "\n".join("".join(p[1] for p in row[1]) for row in data["lines"])
        self.assertIn("r.uuid, '   ', 0",result)
        original = self.q(load,"construction_preview",script=item,side="original")
        self.assertEqual(original["blocks"],data["blocks"])
        batch = self.q(load,"construction_batch")
        self.assertTrue(batch["all_sources_previewed"])
        self.assertEqual(batch["totals"]["simulated"],1)
        self.assertEqual(batch["totals"]["with_alerts"],1)
        self.assertEqual(self.db.total_changes,before)

    def test_missing_identity_and_existing_values(self):
        aid = self.version("product.zip")
        for sql in (observed_statement(ROOT,ATTRIBUTE,"' '"),
                    observed_statement(ROOT,"44444444-4444-4444-4444-444444444444"),
                    observed_statement(ROOT,ATTRIBUTE)*2):
            load = self.review([aid],sql)
            item = self.q(load,"review_scripts")[0][0]
            data = self.q(load,"construction_preview",script=item)
            self.assertEqual(data["status"],"SIMULATION_ONLY")
            self.assertEqual(data["totals"]["simulated"],0)
            self.assertEqual(data["generation"],"BLOCKED")
            if "r.uuid, ' ', 0" in sql:
                self.assertEqual(data["blocks"][0]["alert_origin"],"ORIGINAL_SQL")
                self.assertIn("WHITESPACE_ONLY",data["blocks"][0]["alerts"])

    def test_expression_not_activated(self):
        aid = self.version("product.zip", PRODUCT.replace(b" 0 false &amp; ' ",b" %{test} "))
        load = self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        item = self.q(load,"review_scripts")[0][0]
        data = self.q(load,"construction_preview",script=item)
        self.assertEqual(data["totals"]["simulated"],0)
        self.assertEqual(data["blocks"][0]["reason"],"POSSIBLE_SKYE_EXPRESSION")

    def test_batch_preserves_order_and_includes_markerless_script(self):
        aid = self.version("product.zip")
        self.data["a.sql"] = observed_statement(ROOT,ATTRIBUTE).encode()
        self.data["b.sql"] = b"SELECT 1;\r\n"
        from bs_skye_workbench.domain.contracts import Environment
        revision = self.lots.create("synthetic","",Environment.DEV,[aid])
        self.lots.confirm(revision)
        load = self.svc.ingest_lot(revision,Environment.UAT,[self.base/"a.sql",self.base/"b.sql"]).load_id
        batch = self.q(load,"construction_batch")
        self.assertEqual([r["name"] for r in batch["scripts"]],["a.sql","b.sql"])
        self.assertTrue(batch["all_sources_previewed"])
        self.assertEqual(batch["scripts"][1]["totals"]["simulated"],0)
        self.assertEqual(batch["generation"],"BLOCKED")

    def test_corrupt_source_no_preview(self):
        from unittest.mock import patch
        from bs_skye_workbench.sql_static import SqlUnsupported
        aid = self.version("product.zip")
        load = self.review([aid], observed_statement(ROOT,ATTRIBUTE))
        item = self.q(load,"review_scripts")[0][0]
        with patch.object(self.svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
            data = self.q(load,"construction_preview",script=item)
        self.assertEqual(data["status"],"PREVIEW_INTEGRITY_OR_ENCODING_FAILED")
        self.assertNotIn("lines",data)
        self.assertEqual(data["generation"],"BLOCKED")

    def test_two_distinct_candidates_preserve_all_blocks_and_lines(self):
        root2 = "55555555-5555-5555-5555-555555555555"
        attr2 = "66666666-6666-6666-6666-666666666666"
        p1 = PRODUCT.replace(b" 0 false &amp; ' ", b"  ")
        p2 = PRODUCT.replace(ROOT.encode(),root2.encode()).replace(ATTRIBUTE.encode(),attr2.encode())
        value2 = "\u00a0A\\B\u00a0"
        p2 = p2.replace(b" 0 false &amp; ' ", value2.encode("utf-8"))
        ids = [self.version("a.zip",p1),self.version("b.zip",p2)]
        sql = observed_statement(ROOT,ATTRIBUTE)+observed_statement(root2,attr2)+"SELECT 1;\r\n"
        load = self.review(ids,sql)
        item = self.q(load,"review_scripts")[0][0]
        data = self.q(load,"construction_preview",script=item)
        self.assertEqual(data["status"],"SIMULATION_ONLY")
        self.assertEqual(data["totals"]["simulated"],2)
        self.assertEqual(data["totals"]["with_alerts"],2)
        self.assertEqual(data["totals"]["alerts"]["LEADING_WHITESPACE"],2)
        self.assertEqual(data["totals"]["alerts"]["TRAILING_WHITESPACE"],2)
        rendered = "\n".join("".join(part[1] for part in row[1]) for row in data["lines"])
        self.assertIn( represent(value2).sql, rendered)
        self.assertIn("SELECT 1;",rendered)
        original = self.q(load,"construction_preview",script=item,side="original")
        self.assertEqual(data["line_count"],original["line_count"])
        self.assertEqual(data["byte_verification"],"PASS")

    def test_batch_reports_unavailable_source_without_false_success(self):
        from unittest.mock import patch
        from bs_skye_workbench.sql_static import SqlUnsupported
        aid = self.version("product.zip")
        load = self.review([aid], observed_statement(ROOT,ATTRIBUTE))
        with patch.object(self.svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
            data = self.q(load,"construction_batch")
        self.assertFalse(data["all_sources_previewed"])
        self.assertEqual(data["totals"]["previewed"],0)
        self.assertEqual(data["totals"]["simulated"],0)
        self.assertIsNone(data["scripts"][0]["totals"])
        self.assertEqual(data["generation"],"BLOCKED")
