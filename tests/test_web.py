import http.client
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

from bs_skye_workbench.upload_stage import StageStore
from bs_skye_workbench.web_local import LocalServer, Session, authorized, identifier, selected_paths, query, MAX_REQUEST
from bs_skye_workbench.web_queries import fields, field_detail, batch_review, audit_overview, artifact_versions, catalog_versions, catalog_fields
from bs_skye_workbench.catalog import CatalogService
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from test_catalog import sample, packed
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE


class RequestContracts(unittest.TestCase):
    def test_cancel_status_scoped_to_active_job(self):
        session = Session(None, None, None)
        session.change(phase="ready")
        session.submit({"op":"ingest"})
        session.queue.get_nowait()
        session.change(stage="xml", nodes=2000)
        session.request_cancel()
        self.assertTrue(session.status()["cancelling"])
        session.change(phase="done")
        session.submit({"op":"query"})
        session.request_cancel()
        self.assertFalse(session.cancel.is_set())
        for key in ("cancelling", "stage", "nodes"):
            self.assertNotIn(key, session.status())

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
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stage=StageStore(Path(tmp.name),free=lambda _:10*1024**3)
        self.server=LocalServer(FakeSession(),{},self.stage)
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

    def test_generation_channel_requires_released_session_and_exact_request(self):
        from bs_skye_workbench.web_local import MAX_QUAL_REQUEST
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        req={"op":"generation_prepare","id":1,"plan_sha256":"a"*64,"script_orders":[1],
             "block_decisions":"K","confirmed":True,"evidence":"{}"}
        self.assertEqual(self.call("POST","/qualification",json.dumps(req),headers)[0],400)
        self.server.session.released=True
        received=[]
        self.server.session.submit=lambda body: received.append(body) or 17
        self.assertEqual(self.call("POST","/api",json.dumps(req),headers)[0],400)
        self.assertEqual(self.call("POST","/qualification",json.dumps(req),{**headers,"Authorization":"Bearer bad"})[0],403)
        self.assertEqual(self.call("POST","/qualification",json.dumps({"op":"status"}),headers)[0],400)
        self.assertEqual(self.call("POST","/qualification",json.dumps({**req,"approved":True}),headers)[0],400)
        self.assertEqual(self.call("POST","/qualification",json.dumps(req),headers)[0],200)
        self.assertEqual(received,[req])
        self.assertEqual(self.call("POST","/api",json.dumps({"op":"generation_publish","id":1,"operation":"../x","confirmed":True}),headers)[0],400)
        self.assertEqual(self.call("POST","/api",json.dumps({"op":"generation_publish","id":1,"operation":"d"*32,"confirmed":True}),headers)[0],200)

    def test_upload_checks_exact_bytes_and_authorization(self):
        raw=b"synthetic test"
        self.server.approved["sample-a.zip"]=(len(raw),hashlib.sha256(raw).hexdigest())
        headers={"Content-Type":"application/octet-stream","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token,"X-Artifact-Name":"sample-a.zip"}
        self.assertEqual(self.call("POST","/upload",raw,{**headers,"Authorization":"Bearer bad"})[0],403)
        self.assertEqual(self.call("POST","/upload",raw,{**headers,"X-Artifact-Name":"../sample-a.zip"})[0],400)
        self.assertEqual(self.call("POST","/upload",b"x"*len(raw),headers)[0],400)
        self.assertNotIn("sample-a.zip",self.stage.entries)
        self.assertEqual(self.call("POST","/upload",raw,headers)[0],200)
        self.assertIn("sample-a.zip",self.stage.entries)
        status,_,body=self.call("POST","/upload",raw+b"x",headers)
        self.assertEqual(status,400)
        self.assertEqual(json.loads(body)["code"],"UPLOAD_SIZE")
        self.assertNotIn("sample-a.zip",self.stage.entries)

    def test_upload_preflight_and_recovery(self):
        raw=b"synthetic test"
        self.server.approved["sample-a.zip"]=(len(raw),hashlib.sha256(raw).hexdigest())
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        def check(name,size):
            status,_,body=self.call("POST","/api",json.dumps({"op":"upload_check","name":name,"size":size}),headers)
            return status,json.loads(body)
        self.assertEqual(check("sample-a.zip",len(raw)+1)[1]["code"],"UPLOAD_SIZE")
        self.assertEqual(check("unknown.zip",len(raw))[1]["code"],"UPLOAD_NOT_APPROVED")
        self.assertEqual(check("sample-a.zip",0)[1]["code"],"UPLOAD_LIMIT")
        self.assertEqual(check("sample-a.zip",len(raw)),(200,{"ok":True}))
        self.assertNotIn("sample-a.zip",self.stage.entries)
        upload={**headers,"Content-Type":"application/octet-stream","X-Artifact-Name":"sample-a.zip"}
        self.assertEqual(self.call("POST","/upload",raw,upload)[0],200)
        self.assertIn("sample-a.zip",self.stage.entries)
        self.assertEqual(check("sample-a.zip",len(raw)+1)[0],400)
        self.assertNotIn("sample-a.zip",self.stage.entries)
        self.assertEqual(self.call("POST","/upload",raw,upload)[0],200)

    def test_upload_reset_revokes_previous_verification(self):
        raw=b"synthetic test"
        self.server.approved["sample-a.zip"]=(len(raw),hashlib.sha256(raw).hexdigest())
        upload={"Content-Type":"application/octet-stream","Origin":"http://"+self.server.host,
                "Authorization":"Bearer "+self.server.token,"X-Artifact-Name":"sample-a.zip"}
        self.assertEqual(self.call("POST","/upload",raw,upload)[0],200)
        staged=self.stage.entries["sample-a.zip"].path
        self.assertEqual(staged.read_bytes(),raw)
        body=json.dumps({"op":"upload_reset"})
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        self.assertEqual(self.call("POST","/api",body,{**headers,"Authorization":"Bearer bad"})[0],403)
        self.assertIn("sample-a.zip",self.stage.entries)
        status,_,payload=self.call("POST","/api",body,headers)
        self.assertEqual((status,json.loads(payload)),(200,{"ok":True}))
        self.assertEqual(self.stage.entries,{})
        self.assertFalse(staged.exists())
        ingest=json.dumps({"op":"ingest","zips":["sample-a.zip"],"scripts":[]})
        self.assertEqual(self.call("POST","/api",ingest,headers)[0],400)

    def test_ingest_requires_transfer(self):
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        body=json.dumps({"op":"ingest","zips":["sample-a.zip"],"scripts":[]})
        self.assertEqual(self.call("POST","/api",body,headers)[0],400)


    def test_verify_sources_validation_and_queue(self):
        from unittest.mock import Mock
        session=self.server.session
        session.submit=Mock(return_value=7)
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        for invalid in (None,True,"1",0,-1,2**63):
            status,_,_=self.call("POST","/api",json.dumps({"op":"verify_sources","id":invalid}),headers)
            self.assertEqual(status,400)
        session.submit.assert_not_called()
        body=json.dumps({"op":"verify_sources","id":1})
        self.assertEqual(self.call("POST","/api",body,{**headers,"Authorization":"Bearer bad"})[0],403)
        session.submit.assert_not_called()
        status,_,payload=self.call("POST","/api",body,headers)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(payload),{"job":7})
        session.submit.assert_called_once_with({"op":"verify_sources","id":1})

    def test_controlled_check_only_released_session_and_strict_request(self):
        from unittest.mock import Mock
        session=self.server.session
        session.submit=Mock(return_value=7)
        headers={"Content-Type":"application/json","Origin":"http://"+self.server.host,
                 "Authorization":"Bearer "+self.server.token}
        req={"op":"controlled_memory_check","id":1,"plan_sha256":"a"*64,
             "script_orders":[1],"block_orders":[],"block_decisions":"","confirmed":True}
        self.assertEqual(self.call("POST","/api",json.dumps(req),headers)[0],400)
        session.released=True
        for bad in ({**req,"confirmed":False},{**req,"script_orders":[True]},{**req,"generation":"ALLOWED"}):
            self.assertEqual(self.call("POST","/api",json.dumps(bad),headers)[0],400)
        self.assertEqual(self.call("POST","/api",json.dumps(req),{**headers,"Authorization":"Bearer bad"})[0],403)
        session.submit.assert_not_called()
        self.assertEqual(self.call("POST","/api",json.dumps(req),headers)[0],200)
        session.submit.assert_called_once_with(req)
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

    def test_zip_versions_independent_of_environment_module_and_hash(self):
        self.catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.PRD),[Path.cwd()/"a.zip"])
        rows=artifact_versions(self.db,"DEFINITION_ZIP",name="a.zip")
        self.assertEqual([r[3] for r in rows],[1,2,3])
        self.assertEqual(len({r[0] for r in rows}),3)
        self.assertEqual(len({r[10] for r in rows}),1)
        self.assertEqual([r[12] for r in rows],[0,1,1])
        self.assertEqual([r[6] for r in rows],["DEV","DEV","PRD"])
        self.assertEqual(len(artifact_versions(self.db,"DEFINITION_ZIP",root=ROOT)),3)
        self.data["renamed.zip"]=self.data["a.zip"]
        self.catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.HF),[Path.cwd()/"renamed.zip"])
        self.assertEqual(len(artifact_versions(self.db,"DEFINITION_ZIP",root=ROOT)),4)
        self.assertEqual(len(artifact_versions(self.db,"DEFINITION_ZIP",name="a.zip")),3)

    def test_sql_versions_independent_of_destination(self):
        self.correlation.ingest(LoadContext(LoadMode.CORRELATION,Environment.PRD,Environment.HF),
                                [Path.cwd()/"a.zip"],[Path.cwd()/"a.sql"])
        rows=artifact_versions(self.db,"SQL_SCRIPT",name="a.sql")
        self.assertEqual([r[3] for r in rows],[1,2])
        self.assertEqual([r[7] for r in rows],["UAT","HF"])
        self.assertEqual(rows[0][10],rows[1][10])
        self.assertNotEqual(rows[0][0],rows[1][0])
        self.assertEqual(rows[1][12],1)

    def test_shared_catalog_scope_and_literal_filters(self):
        rows=catalog_versions(self.db)
        self.assertEqual([r[4] for r in rows],[self.c,self.s])
        self.assertEqual([r[2] for r in rows],[1,2])
        self.assertEqual(len({r[0] for r in rows}),2)
        self.assertEqual(len({r[10] for r in rows}),1)
        self.assertTrue(all(r[5]=="DEV" and r[12]=="SUCCEEDED" for r in rows))
        self.assertEqual(catalog_versions(self.db,search="A.ZIP"),rows)
        self.assertEqual(catalog_versions(self.db,search="%"),[])
        self.assertEqual(catalog_versions(self.db,search="' OR 1=1 --"),[])
        self.assertEqual(catalog_versions(self.db,root=ROOT,origin="DEV",version=2),rows[1:])
        self.assertEqual(catalog_versions(self.db,origin="UAT"),[])
        self.assertEqual(catalog_versions(self.db,after=rows[0][0]),rows[1:])
        day=rows[0][6][:10].split("/")
        self.assertIn(rows[0],catalog_versions(self.db,day="-".join(reversed(day))))
        for invalid in ({"origin":"bad"},{"version":True},{"day":"2026-02-31"},{"search":[]},{"root":"x"*513}):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                catalog_versions(self.db,**invalid)

    def test_catalog_fields_scope_is_version_not_correlation_load(self):
        rows=query(self.ops,self.catalog,self.correlation,{"view":"catalog_versions"})
        counts=self.db.execute("SELECT count(*) FROM load_artifacts").fetchone()
        for r in rows:
            result=query(self.ops,self.catalog,self.correlation,{"view":"catalog_fields","id":r[0]})
            self.assertEqual(len(result),1)
            detail=field_detail(self.db,result[0][0])
            self.assertEqual(detail["identity"][9:],(r[0],"DEV"))
        self.assertNotEqual(catalog_fields(self.db,rows[0][0])[0][0],catalog_fields(self.db,rows[1][0])[0][0])
        sql=artifact_versions(self.db,"SQL_SCRIPT")[0][0]
        with self.assertRaises(ValueError):
            catalog_fields(self.db,sql)
        self.assertEqual(self.db.execute("SELECT count(*) FROM load_artifacts").fetchone(),counts)

    def test_catalog_history_excludes_sql_execution_and_virtual_reuse(self):
        rows=query(self.ops,self.catalog,self.correlation,{"view":"catalog_history"})
        self.assertEqual([r[0] for r in rows],[self.c,self.s])
        attempts=query(self.ops,self.catalog,self.correlation,{"view":"catalog_attempts","id":self.s})
        self.assertEqual(len(attempts),1)
        self.assertEqual(attempts[0][2],"a.zip")
        runs=query(self.ops,self.catalog,self.correlation,{"view":"catalog_history_executions","id":self.s})
        self.assertEqual(len(runs),1)
        self.assertEqual(runs[0][1],"Importação de Definitions")
        self.assertEqual(query(self.ops,self.catalog,self.correlation,{"view":"catalog_version","id":attempts[0][5]})[0],attempts[0][5])

    def test_default_filters_do_not_confuse_missing_resolution_with_absence(self):
        rows=fields(self.db,self.c,default_state="PRESENT")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][7]," 0 false & ' ")
        self.assertEqual(fields(self.db,self.c,default_state="EMPTY"),[])
        version=catalog_versions(self.db)[0][0]
        self.assertEqual(query(self.ops,self.catalog,self.correlation,
            {"view":"catalog_fields","id":version,"default_state":"PRESENT"}),rows)
        with self.assertRaises(ValueError):
            fields(self.db,self.c,default_state="invalid")
        node=rows[0][0]
        self.db.execute("DELETE FROM attribute_defaults WHERE node_id=?",(node,))
        self.assertEqual(fields(self.db,self.c,default_state="ABSENT"),[])
        self.assertEqual(fields(self.db,self.c,default_state="INDETERMINATE")[0][0],node)
        self.assertEqual(field_detail(self.db,node)["identity"][6],"INDETERMINATE")
        self.assertIsNone(field_detail(self.db,node)["default_preview"])

    def test_literal_piece_preserves_long_fragments_and_whitespace(self):
        node=field_detail(self.db,fields(self.db,self.c)[0][0])["identity"][7]
        text=" 0 false "+("á"*9000)+"\n "
        self.db.execute("DELETE FROM xml_text WHERE node_id=?",(node,))
        self.db.executemany("INSERT INTO xml_text VALUES (?,?,?)",[(node,1,text),(node,2,"0 false ")])
        pieces=[]
        position={}
        while True:
            result=query(self.ops,self.catalog,self.correlation,
                {"view":"literal_piece","mode":"CATALOG","id":node,**position})
            pieces.append(result["text"])
            self.assertLessEqual(len(result["text"]),4096)
            position=result["next"]
            if position is None:
                break
        self.assertEqual("".join(pieces),text+"0 false ")

    def test_default_type_column_uses_full_persisted_literal_and_preserves_it(self):
        row=fields(self.db,self.c)[0]
        self.assertEqual(len(row),9)
        self.assertIn("String",row[8])
        node=field_detail(self.db,row[0])["identity"][7]
        self.db.execute("DELETE FROM xml_text WHERE node_id=?",(node,))
        self.db.executemany("INSERT INTO xml_text VALUES (?,?,?)",[(node,1," 12,"),(node,2,"50 ")])
        current=fields(self.db,self.c)[0]
        self.assertEqual(current[7]," 12,50 ")
        self.assertIn("Numérico",current[8])
        self.assertIn("12.50",current[8])
        self.assertIn("revisar",current[8])
        info=field_detail(self.db,row[0])["default_type"]
        self.assertEqual((info["kind"],info["suggestion"],info["outer_whitespace"]),("NUMERIC","12.50",True))
        self.db.execute("DELETE FROM xml_text WHERE node_id=?",(node,))
        self.db.executemany("INSERT INTO xml_text VALUES (?,?,?)",[(node,1,"  %"),(node,2,"{{x}} ")])
        current=fields(self.db,self.c)[0]
        self.assertEqual(current[7],"  %{{x}} ")
        self.assertIn("Função",current[8])
        self.assertIn("revisar",current[8])
        self.assertEqual(field_detail(self.db,row[0])["default_type"]["prefix"],"%{{")

    def test_combined_type_filter_across_pages(self):
        from uuid import UUID
        from test_catalog import VALUE
        target=str(UUID(int=999))
        def attr(index,ref):
            return (f"<ProductPolicyAttribute name='synthetic-{index}'><UUID>{UUID(int=index)}</UUID>"
                    f"<DefinitionValueRelation><DefinitionValueUUID>{ref}</DefinitionValueUUID>"
                    "</DefinitionValueRelation></ProductPolicyAttribute>")
        extra="".join(attr(i,VALUE if i<=45 else target) for i in range(1,89))
        extra+=f"<ProductValue><UUID>{target}</UUID><Value> %{{synthetic}} </Value></ProductValue>"
        self.data["filter.zip"]=packed(sample(extra=extra)).getvalue()
        load=self.catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.DEV),
                                 [Path.cwd()/"filter.zip"]).load_id
        first=fields(self.db,load,default_state="PRESENT",default_type="FUNCTION")
        self.assertEqual(len(first),40)
        self.assertTrue(all(r[8].startswith("Função") for r in first))
        second=fields(self.db,load,first[-1][0],default_state="PRESENT",default_type="FUNCTION")
        self.assertEqual(len(second),3)
        self.assertFalse(set(r[0] for r in first)&set(r[0] for r in second))
        self.assertEqual(fields(self.db,load,second[-1][0],default_type="FUNCTION"),[])
        self.assertEqual(fields(self.db,load,default_state="EMPTY",default_type="FUNCTION"),[])
        self.assertEqual(fields(self.db,self.c,default_type="FUNCTION"),[])
        version=self.db.execute("SELECT id FROM load_artifacts WHERE load_id=?",(load,)).fetchone()[0]
        self.assertEqual(query(self.ops,self.catalog,self.correlation,
            {"view":"catalog_fields","id":version,"default_state":"PRESENT","default_type":"FUNCTION"}),first)
        for invalid in ("UNKNOWN",[],True):
            with self.assertRaises(ValueError):
                fields(self.db,load,default_type=invalid)

    def test_catalog_selected_versions_fields_and_definition_filter(self):
        versions=catalog_versions(self.db)
        ids=[r[0] for r in versions]
        self.assertEqual(len(ids),2)
        # Both versions have the same filename/root; they must remain distinct.
        self.assertEqual(versions[0][1],versions[1][1])
        before=self.db.total_changes
        def selected(**extra):
            return query(self.ops,self.catalog,self.correlation,
                {"view":"catalog_selection_fields","ids":ids,**extra})
        rows=selected()
        self.assertEqual(len(rows),2)
        self.assertEqual({r[9] for r in rows},set(ids))
        self.assertEqual(len({r[0] for r in rows}),2)
        for aid in ids:
            filtered=selected(definition=aid,default_state="PRESENT",default_type="STRING")
            self.assertEqual(len(filtered),1)
            self.assertEqual(filtered[0][9],aid)
            self.assertEqual(filtered[0][:9],catalog_fields(self.db,aid)[0])
        self.assertEqual(selected(default_type="FUNCTION"),[])
        self.assertEqual(selected(default_state="EMPTY"),[])
        self.assertEqual(selected(after=rows[0][0]),rows[1:])
        self.assertEqual(self.db.total_changes,before)
        sql_id=artifact_versions(self.db,"SQL_SCRIPT")[0][0]
        for invalid in ([],[ids[0],ids[0]],[sql_id],[999999],[True],list(range(1,34))):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                selected(ids=invalid)
        for outside in (999999,sql_id,True,"1"):
            with self.subTest(outside=outside),self.assertRaises(ValueError):
                selected(definition=outside)
        with self.assertRaises(ValueError):
            selected(ids=[ids[0]],definition=ids[1])
