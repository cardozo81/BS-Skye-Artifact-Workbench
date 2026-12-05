import io
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from bs_skye_workbench.catalog import CatalogService
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE, PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.lots import LotService, SelectionError
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence import schema
from bs_skye_workbench.web_queries import catalog_versions, fields
from test_recovered_shape import package


class LotTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        schema.migrate(self.db)
        self.ops=OperationalService(self.db,actor="synthetic",app_version="test")
        self.lots=LotService(self.ops)
        self.data={"a.zip":package(),
                   "b.sql":observed_statement(ROOT,ATTRIBUTE).encode()}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.data[path.name]) as stream:
                yield stream
        self.catalog=CatalogService(self.ops,opener=opener)
        self.correlation=CorrelationService(self.ops,opener=opener)
        self.a=self.ingest(Environment.DEV)

    def ingest(self, origin):
        self.catalog.ingest(LoadContext(LoadMode.CATALOG,origin),[Path.cwd()/"a.zip"])
        return catalog_versions(self.db)[-1][0]

    def draft(self, ids=None):
        return self.lots.create("Synthetic","", "DEV", [self.a] if ids is None else ids)

    def test_filter_dynamic(self):
        self.lots.save_filter("DEV",{"origin":"DEV"})
        criteria=self.lots.filters()[0][2]
        self.assertEqual(len(catalog_versions(self.db,**criteria)),1)
        self.ingest(Environment.DEV)
        self.assertEqual(len(catalog_versions(self.db,**criteria)),2)
        self.assertEqual(self.lots.events()[0][1],"FILTER_SAVED")

    def test_conflicts_are_atomic(self):
        other=self.ingest(Environment.DEV)
        foreign=self.ingest(Environment.UAT)
        for selection in ([self.a,other],[self.a,foreign],[self.a,self.a],[9999]):
            with self.subTest(selection=selection),self.assertRaises(SelectionError):
                self.draft(selection)
        self.assertEqual(self.lots.list(),[])
        self.assertEqual(self.lots.events(),[])

    def test_frozen_revision_and_new_draft(self):
        first=self.draft()
        self.lots.confirm(first)
        second=self.ingest(Environment.DEV)
        with self.assertRaises(SelectionError):
            self.lots.edit(first,[second])
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM definition_lot_members WHERE revision_id=?",(first,))
        self.db.rollback()
        new=self.lots.revise(first)
        self.lots.edit(new,[second])
        self.lots.confirm(new)
        self.assertEqual(self.lots.detail(first)["members"][0][0],self.a)
        self.assertEqual(self.lots.detail(new)["members"][0][0],second)

    def test_reuse_without_ingesting_definition(self):
        rev=self.draft()
        with self.assertRaises(SelectionError):
            self.lots.create_review(rev,"UAT")
        self.lots.confirm(rev)
        self.ingest(Environment.DEV)
        before=len(catalog_versions(self.db))
        result=self.correlation.ingest_lot(rev,"UAT",[Path.cwd()/"b.sql"])
        self.assertEqual(len(catalog_versions(self.db)),before)
        self.assertEqual(self.db.execute("SELECT count(*) FROM catalog_items WHERE load_id=?",(result.load_id,)).fetchone(),(0,))
        self.assertEqual(self.correlation.summary(result.load_id)["definitions"],{"SUCCEEDED":1})
        self.assertEqual(len(fields(self.db,result.load_id)),1)
        self.assertEqual(len(self.correlation.root_coverage(result.load_id)),1)
        self.assertEqual(self.correlation.sql_roots(result.load_id)[0][-1],1)
        self.assertEqual(self.lots.detail(rev)["uses"][0][0],result.load_id)
        self.assertEqual(self.correlation.summary(result.load_id)["generation"],"BLOCKED")
        self.assertEqual(self.correlation.block_links(result.load_id)[0][4],self.a)
        self.assertEqual(self.correlation.summary(result.load_id)["observed_shape_reviews"],{"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED":1})

    def test_many_to_many_without_lookup_outside_lot(self):
        root2="55555555-5555-5555-5555-555555555555"
        root3="66666666-6666-6666-6666-666666666666"
        self.data["a.zip"]=package(PRODUCT.replace(ROOT.encode(),root2.encode()))
        b=self.ingest(Environment.DEV)
        self.data["a.zip"]=package(PRODUCT.replace(ROOT.encode(),root3.encode()))
        self.ingest(Environment.DEV)  # outside lot
        self.data["b.sql"]=(observed_statement(ROOT,ATTRIBUTE)+observed_statement(root2,ATTRIBUTE)).encode()
        self.data["c.sql"]=(observed_statement(ROOT,ATTRIBUTE)+observed_statement(root3,ATTRIBUTE)).encode()
        rev=self.draft([self.a,b])
        self.lots.confirm(rev)
        result=self.correlation.ingest_lot(rev,"UAT",[Path.cwd()/"b.sql",Path.cwd()/"c.sql"])
        links=self.correlation.block_links(result.load_id)
        self.assertEqual([(r[1],r[4]) for r in links],[("b.sql",self.a),("b.sql",b),("c.sql",self.a),("c.sql",None)])
        self.assertEqual(links[-1][6],"ROOT_NOT_IN_LOT")
        self.assertEqual(self.correlation.summary(result.load_id)["confirmed_candidates"],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM sql_items WHERE load_id=?",(result.load_id,)).fetchone(),(2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM retained_sql_sources").fetchone(),(2,))

    def test_v5_upgrade_and_rollback(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch.object(schema,"SCHEMA_VERSION",5):
            schema.migrate(db)
        before=set(db.execute("SELECT type,name,sql FROM sqlite_schema"))
        with patch.dict(schema._MIGRATIONS,{6:(schema._V6[0],"INVALID DDL")}):
            with self.assertRaises(sqlite3.Error):
                schema.migrate(db)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(5,))
        self.assertEqual(set(db.execute("SELECT type,name,sql FROM sqlite_schema")),before)
        self.assertEqual(schema.migrate(db),schema.SCHEMA_VERSION)
        self.assertTrue(before<=set(db.execute("SELECT type,name,sql FROM sqlite_schema")))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
