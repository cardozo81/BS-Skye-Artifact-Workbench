"""Focused presentation selection tests; no real workspace or source data."""
import hashlib
import http.client
import json
from pathlib import Path
import re
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from bs_skye_workbench import __main__ as cli
from bs_skye_workbench.web_local import LocalServer, ASSETS, UI_V2_ASSETS
from bs_skye_workbench.upload_stage import StageStore

ASSET_ROOT=Path(__file__).resolve().parents[1]/"src"/"bs_skye_workbench"/"web_assets"


class UiV2Tests(unittest.TestCase):
    def test_legacy_bytes_and_dom_contract(self):
        expected={"index.html":"72aee962243222ef94fcaf9f07aafd6621249d23",
                  "style.css":"0f58072e8a0e1db568d7b5d2c9670b246356be7e",
                  "app.js":"5a764711cac2b1487e651090e594d91b15cfdd1b"}
        for name,sha in expected.items():
            # Git checkout on Windows can use CRLF; package bytes use git archive.
            data=(ASSET_ROOT/name).read_bytes().replace(b"\r\n",b"\n")
            self.assertEqual(hashlib.sha1(f"blob {len(data)}\0".encode("ascii")+data,
                                          usedforsecurity=False).hexdigest(),sha)
        original=(ASSET_ROOT/"index.html").read_text("utf-8")
        v2=(ASSET_ROOT/"ui-v2"/"index.html").read_text("utf-8")
        ids=lambda s:re.findall(r'\bid="([^"]+)"',s)
        self.assertLessEqual(set(ids(original)),set(ids(v2)))
        self.assertEqual(len(ids(v2)),len(set(ids(v2))))
        self.assertIn('src="/app.js" defer',v2)
        self.assertIn('src="/ui-v2.js" defer',v2)
        self.assertNotIn("Demonstração sintética",v2)
        self.assertNotIn('href="#',v2)  # Fragment carries the session token on initial load.
        self.assertEqual(set(ASSETS),{"/","/app.js","/style.css"})
        self.assertEqual(set(UI_V2_ASSETS),set(ASSETS)|{"/ui-v2.css","/ui-v2.js"})
        self.assertEqual(UI_V2_ASSETS["/app.js"],ASSETS["/app.js"])

    def test_cli_opt_in_default_and_invalid(self):
        with patch("bs_skye_workbench.analysis_entry.run") as run:
            run.return_value=None
            self.assertEqual(cli.main(["workbench-analysis"]),0)
            self.assertEqual(run.call_args.kwargs["ui"],"legacy")
            self.assertEqual(cli.main(["workbench-analysis","--ui","v2"]),0)
            self.assertEqual(run.call_args.kwargs["ui"],"v2")
            with self.assertRaises(SystemExit) as caught:
                cli.main(["workbench-analysis","--ui","invalid"])
            self.assertEqual(caught.exception.code,2)
            self.assertEqual(run.call_count,2)
        with patch("bs_skye_workbench.web_local.launch") as launch:
            self.assertEqual(cli.main(["workbench-preview","--workspace","synthetic","--ui","v2"]),0)
            self.assertEqual(launch.call_args.kwargs["ui"],"v2")

    def test_http_asset_selection_and_security(self):
        class Session:
            def status(self):
                return {"phase":"ready","job":0}
        with tempfile.TemporaryDirectory() as tmp:
            stage=StageStore(Path(tmp),free=lambda _:10*1024**3)
            with self.assertRaises(ValueError):
                LocalServer(Session(),{},stage,ui="invalid")
            for ui in ("legacy","v2"):
                with self.subTest(ui=ui),LocalServer(Session(),{},stage,ui=ui) as server:
                    thread=Thread(target=server.serve_forever,daemon=True)
                    thread.start()
                    def call(method,path,body=None,headers=None):
                        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                        try:
                            conn.request(method,path,body=body,headers=headers or {})
                            r=conn.getresponse()
                            return r.status,dict(r.getheaders()),r.read()
                        finally:
                            conn.close()
                    try:
                        status,headers,body=call("GET","/")
                        self.assertEqual(status,200)
                        self.assertEqual(headers["Cache-Control"],"no-store")
                        self.assertIn("script-src 'self'",headers["Content-Security-Policy"])
                        self.assertNotIn("unsafe-inline",headers["Content-Security-Policy"])
                        self.assertEqual(body,(ASSET_ROOT/("ui-v2/index.html" if ui=="v2" else "index.html")).read_bytes())
                        for path in ("/app.js","/style.css"):
                            self.assertEqual(call("GET",path)[2],(ASSET_ROOT/ASSETS[path][0]).read_bytes())
                        for path in ("/ui-v2.css","/ui-v2.js"):
                            self.assertEqual(call("GET",path)[0],200 if ui=="v2" else 404)
                        self.assertEqual(call("GET","/ui-v2/index.html")[0],404)
                        self.assertEqual(call("GET","/../web_local.py")[0],404)
                        self.assertEqual(call("GET","/",headers={"Host":"external.test"})[0],403)
                        auth={"Content-Type":"application/json","Origin":"http://"+server.host,
                              "Authorization":"Bearer "+server.token}
                        self.assertEqual(call("POST","/api",json.dumps({"op":"status"}),auth)[0],200)
                        self.assertEqual(call("POST","/api",json.dumps({"op":"status"}),{**auth,"Authorization":"Bearer bad"})[0],403)
                        self.assertEqual(call("POST","/api",json.dumps({"op":"status"}),{**auth,"Origin":"http://external.test"})[0],403)
                        self.assertEqual(call("POST","/api",json.dumps({"op":"generate"}),auth)[0],400)
                    finally:
                        server.shutdown()
                        thread.join(5)


if __name__=="__main__":
    unittest.main()
