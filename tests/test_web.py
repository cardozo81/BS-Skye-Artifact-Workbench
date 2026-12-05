import http.client
import io
import json
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

from bs_skye_workbench.web_local import LocalServer, authorized, identifier, selected_paths, query, MAX_REQUEST
from bs_skye_workbench.web_queries import fields, field_detail, batch_review, audit_overview
from bs_skye_workbench.catalog import CatalogService
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from test_catalog import sample, packed
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE


class RequestContracts(unittest.TestCase):
    def test_host_origin_and_token(self):
        host="127.0.0.1:12345"
        headers={"Host":host,"Origin":"http://"+host,"Authorization":"Bearer test"}
        self.assertTrue(authorized(headers,host,"test"))
        for name in headers:
            with self.subTest(name=name):
                self.assertFalse(authorized({**headers,name:"invalid"},host,"test"))

    def test_identifiers(self):
        for invalid in (None,True,"1",0,-1,2**63):
            with self.assertRaises(ValueError):
                identifier(invalid)
        self.assertEqual(identifier(0,zero=True),0)

    def test_only_allowed_fixture_paths(self):
        a,b=Path("sample-a.zip"),Path("sample-a.sql")
        allowed={"a":a,"b":b}
        self.assertEqual(selected_paths([a.name],allowed,".zip"),[a])
        for bad in ([b.name],["../sample-a.zip"],[a.name,a.name],[]):
            with self.assertRaises(ValueError):
                selected_paths(bad,allowed,".zip")


class HttpContracts(unittest.TestCase):
    def setUp(self):
        class FakeSession:
            def status(self):
                return {"phase":"ready","job":0}
        self.server=LocalServer(FakeSession(),{})
        self.thread=Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join,5)  # shutdown runs first
        self.addCleanup(self.server.shutdown)

    def call(self,method,path,body=None,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            conn.request(method,path,body=body,headers=headers or {})
            response=conn.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:
            conn.close()

    def test_static_assets_and_security_headers(self):
        for path in ("/","/app.js","/style.css"):
            status,headers,body=self.call("GET",path)
            self.assertEqual(status,200)
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
            self.assertTrue(body)
        self.assertEqual(self.call("GET","/../web_local.py")[0],404)
        self.assertEqual(self.call("GET","/",headers={"Host":"example.test"})[0],403)

    def test_api_requires_session_and_origin(self):
        body=json.dumps({"op":"status"})
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        self.assertEqual(self.call("POST","/api",body,headers)[0],200)
        self.assertEqual(self.call("POST","/api",body,{**headers,"Origin":"http://example.test"})[0],403)
        self.assertEqual(self.call("POST","/api",body,{**headers,"Authorization":"Bearer bad"})[0],403)
        self.assertEqual(self.call("POST","/api",body.encode()+b" "*MAX_REQUEST,headers)[0],400)
        self.assertEqual(self.call("POST","/api",json.dumps({"op":"generate"}),headers)[0],400)


class FunctionalQueries(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.ops=OperationalService(self.db,actor="synthetic",app_version="test")
        xml=sample(extra="").replace("<ProductPolicyAttribute>","<ProductPolicyAttribute name='test-field' type='synthetic'>")
        self.data={"a.zip":packed(xml).getvalue(),"a.sql":observed_statement(ROOT,ATTRIBUTE).encode()}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.data[path.name]) as stream:
                yield stream
        self.catalog=CatalogService(self.ops,opener=opener)
        self.correlation=CorrelationService(self.ops,opener=opener)
        self.c=self.catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.DEV),[Path.cwd()/"a.zip"]).load_id
        self.s=self.correlation.ingest(LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT),
                                     [Path.cwd()/"a.zip"],[Path.cwd()/"a.sql"]).load_id

    def test_field_properties_literal_and_module_scope(self):
        rows=fields(self.db,self.c)
        self.assertEqual(len(rows),1)
        detail=field_detail(self.db,rows[0][0])
        self.assertEqual(detail["identity"][4],"test-field")
        self.assertIn(("type","synthetic",9),detail["xml_attributes"])
        self.assertIn("Unknown",[r[1] for r in detail["properties"]])
        self.assertEqual("".join(r[1] for r in detail["default_preview"])," 0 false & ' ")
        with self.assertRaises(ValueError):
            query(self.ops,self.catalog,self.correlation,{"view":"fields","id":self.s,"mode":"CATALOG"})

    def test_audit_general_without_opening_module(self):
        rows=audit_overview(self.db)
        self.assertEqual({r[1] for r in rows},{"CATALOG","CORRELATION"})
        self.assertEqual({r[2] for r in audit_overview(self.db,"CATALOG")},{self.c})
        self.assertEqual({r[2] for r in query(self.ops,self.catalog,self.correlation,{"view":"audit_overview","scope":"CORRELATION"})},{self.s})

    def test_batch_includes_every_script_but_never_authorizes_generation(self):
        rows=batch_review(self.db,self.s)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1],"a.sql")
        self.assertEqual(rows[0][-1],"BLOCKED")
        self.assertEqual(self.correlation.summary(self.s)["confirmed_candidates"],0)
