import io
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment,LoadContext,LoadMode
from bs_skye_workbench.gate_o2 import statement
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence import schema
from bs_skye_workbench.reporting import report_rows
from test_catalog import sample, packed, ROOT, ATTRIBUTE


class CorrelationTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        schema.migrate(self.db)
        self.sources={"a.zip":packed(sample()).getvalue(),"b.zip":packed(sample()).getvalue(),
                      "bad.zip":packed("<broken>").getvalue(),
                      "a.sql":statement(ROOT,ATTRIBUTE).encode(),
                      "filled.sql":statement(ROOT,ATTRIBUTE,"'0'").encode(),
                      "absent.sql":statement(ROOT,"44444444-4444-4444-4444-444444444444").encode(),
                      "root.sql":statement("55555555-5555-5555-5555-555555555555",ATTRIBUTE).encode(),
                      "bad.sql":b"/* -- Add attribute synthetic */ UPDATE t SET value_field='x';",
                      "unknown.sql":b"SELECT 1;"}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.sources[path.name]) as stream:
                yield stream
        self.service=CorrelationService(OperationalService(self.db,actor="synthetic",app_version="test"),opener=opener)
        self.context=LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT)

    def ingest(self,definitions,scripts):
        base=Path.cwd()
        return self.service.ingest(self.context,[base/n for n in definitions],[base/n for n in scripts])

    def test_report_never_confirms_or_generates(self):
        result=self.ingest(["a.zip"],["a.sql","filled.sql","absent.sql","root.sql","bad.sql"])
        summary=self.service.summary(result.load_id)
        self.assertEqual(summary["coverage"],"INDETERMINATE")
        self.assertEqual(summary["generation"],"BLOCKED")
        self.assertEqual(summary["confirmed_candidates"],0)
        rows=self.service.sql_coverage(result.load_id)
        self.assertEqual([r[3] for r in rows][:2],["EMPTY_LITERAL","NONEMPTY_LITERAL"])
        self.assertEqual(rows[0][4],"AMBIGUOUS_SQL_PAIR_OBSERVED")
        self.assertIn("ATTRIBUTE_NOT_OBSERVED",[r[4] for r in rows])
        self.assertIn("ROOT_NOT_OBSERVED",[r[4] for r in rows])
        self.assertEqual(summary["sql"],{"INDETERMINATE":4,"UNSUPPORTED":1})
        self.assertEqual(report_rows(summary)[-1][0],"Geração .sql")
        self.assertIn("BLOQUEADA",report_rows(summary)[-1][1])

    def test_bidirectional_and_no_fallback(self):
        result=self.ingest(["a.zip"],["a.sql"])
        self.assertEqual(self.service.sql_coverage(result.load_id)[0][4],"PAIR_OBSERVED_UNCONFIRMED")
        self.assertEqual(self.service.definition_coverage(result.load_id)[0][4],"PAIR_OBSERVED_UNCONFIRMED")
        self.assertEqual(self.service.root_coverage(result.load_id)[0][4],1)
        self.assertEqual(self.service.sql_roots(result.load_id)[0][4],1)
        absent=self.ingest(["a.zip"],["unknown.sql"])
        self.assertEqual(self.service.definition_coverage(absent.load_id)[0][4],"NO_PAIR_OBSERVED_INCOMPLETE_SCOPE")
        self.assertEqual(self.service.summary(absent.load_id)["blocks"],0)

    def test_duplicate_roots_and_failures(self):
        result=self.ingest(["a.zip","bad.zip","b.zip"],["a.sql"])
        self.assertEqual(result.failed,1)
        self.assertEqual(self.service.sql_coverage(result.load_id)[0][4],"AMBIGUOUS_ROOT_OBSERVED")
        self.assertEqual(self.service.summary(result.load_id)["definitions"],{"FAILED":1,"SUCCEEDED":2})
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_context_and_artifact_ordinals(self):
        result=self.ingest(["a.zip"],["a.sql"])
        self.assertEqual(self.db.execute("SELECT mode,definition_origin,sql_destination FROM loads WHERE id=?",(result.load_id,)).fetchone(),
                         ("CORRELATION","DEV","UAT"))
        self.assertEqual(self.db.execute("SELECT ordinal,kind FROM load_artifacts ORDER BY ordinal").fetchall(),
                         [(1,"DEFINITION_ZIP"),(2,"SQL_SCRIPT")])
        with self.assertRaises(ValueError):
            self.service.ingest(LoadContext(LoadMode.CATALOG,Environment.DEV),[Path.cwd()/"a.zip"],[Path.cwd()/"a.sql"])

    def test_v3_migration_preserves_existing_schema(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch.object(schema,"SCHEMA_VERSION",3):
            schema.migrate(db)
        before=set(db.execute("SELECT type,name,sql FROM sqlite_schema"))
        schema.migrate(db)
        self.assertTrue(before<=set(db.execute("SELECT type,name,sql FROM sqlite_schema")))
        self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(schema.SCHEMA_VERSION,))
