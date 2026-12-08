"""Generation workflow against synthetic sources; real journal, test storage adapter.

The non-elevated test below uses the actual private workspace and publication
controls. Elevated CI proves core/state/bytes, not owner/DACL acceptance.
"""
from contextlib import contextmanager
import ctypes
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_local_qualification import evidence_fixture
from test_publication import open_core, stop_at, Interrupted, ROOT
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.generation_workflow import (GenerationWorkflow,history,validate_request,
    PREPARE,APPROVE,PUBLISH,REVOKE,VERIFY,DISCARD,RECONCILED_EVENT)
from bs_skye_workbench.publication import Publication
from bs_skye_workbench.operational_workspace import open_analysis_workspace
from bs_skye_workbench.windows import WindowsApi

ELEVATED = os.name=="nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())


class TestApi:
    @contextmanager
    def handle(self,path,**kw):
        if not path.is_file() or path.is_symlink() or path.stat().st_nlink != 1:
            raise AssertionError("test file invalid")
        yield path
    def require_private(self,handle,actor,**kw):
        pass


@contextmanager
def open_test_record(workspace,repo,operation,*,create=False):
    path=workspace/("operation-"+operation)
    if create:
        path.mkdir(exist_ok=False)
    if not path.is_dir():
        raise IntegrityError("GEN_OPERATION_MISSING")
    yield path,TestApi(),None


def prepare_request(req,doc):
    return {"op":PREPARE,"id":req.load,"plan_sha256":req.plan_sha256,
            "script_orders":list(req.script_orders),"block_decisions":req.block_decisions,
            "confirmed":True,"evidence":json.dumps(doc)}


def approval(prepared):
    return {"op":APPROVE,"operation":prepared["operation"],
            "intent_sha256":prepared["intent_sha256"],"confirmed":True}


def action(op,req,prepared):
    return {"op":op,"id":req.load,"operation":prepared["operation"],"confirmed":True}


def core(svc,root):
    return GenerationWorkflow(svc,root,ROOT,open_record=open_test_record,open_store=open_core)


class WorkflowTests(unittest.TestCase):
    def test_request_contract_refuses_flags_and_paths(self):
        for req in ({"op":PUBLISH,"approved":True},{"op":VERIFY,"id":1,"operation":"../x","confirmed":True},
                    {"op":APPROVE,"operation":"d"*32,"intent_sha256":"a"*64,"confirmed":False},
                    {"op":DISCARD,"path":"x"}):
            with self.assertRaises(ValueError):
                validate_request(req)

    def test_challenge_ephemeral_approval_and_revoke_persist(self):
        with evidence_fixture() as (svc,req,doc,_), tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch("bs_skye_workbench.generation_workflow.require_space"):
                flow=core(svc,root)
                p=flow.run(prepare_request(req,doc))
                self.assertEqual(list(root.iterdir()),[])
                self.assertEqual(history(svc,req.load)["rows"],[])
                with self.assertRaisesRegex(IntegrityError,"GEN_CHALLENGE_STALE"):
                    core(svc,root).run(approval(p))
                flow.run({"op":DISCARD})
                with self.assertRaisesRegex(IntegrityError,"GEN_CHALLENGE_STALE"):
                    flow.run(approval(p))
                p=flow.run(prepare_request(req,doc))
                flow.run(approval(p))
                self.assertEqual(len(history(svc,req.load)["rows"]),1)
                flow=core(svc,root)
                self.assertEqual(flow.run(action(VERIFY,req,p))["status"],"APPROVED")
                self.assertEqual(flow.run(action(REVOKE,req,p))["status"],"ABORTED")
                with self.assertRaisesRegex(IntegrityError,"GEN_APPROVAL_STALE"):
                    flow.run(action(PUBLISH,req,p))
                with self.assertRaisesRegex(IntegrityError,"GEN_OPERATION_NOT_REGISTERED"):
                    flow.run({**action(VERIFY,req,p),"id":req.load+999})

    @unittest.skipUnless(os.name=="nt","Windows no-replace publication")
    def test_complete_generation_mixed_and_zero(self):
        for scenario in ("mixed","zero"):
            with self.subTest(scenario=scenario), evidence_fixture(scenario=scenario) as (svc,req,doc,expected), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                with patch("bs_skye_workbench.generation_workflow.require_space"):
                    flow=core(svc,root)
                    p=flow.run(prepare_request(req,doc))
                    flow.run(approval(p))
                    result=core(svc,root).run(action(PUBLISH,req,p))
                    self.assertEqual(result["changed_scripts"],3 if scenario=="mixed" else 0)
                    with zipfile.ZipFile(result["package_path"]) as z:
                        manifest=json.loads(z.read("manifest.json"))
                        self.assertEqual([z.read(s["member"]) for s in manifest["scripts"]],list(expected.values()))
                    again=core(svc,root).run(action(VERIFY,req,p))
                    self.assertEqual(again["package_sha256"],result["package_sha256"])
                    self.assertTrue(history(svc,req.load)["rows"][0]["recorded_commit"])
                    with self.assertRaisesRegex(IntegrityError,"GEN_APPROVAL_STALE"):
                        core(svc,root).run(action(PUBLISH,req,p))

    @unittest.skipUnless(os.name=="nt","Windows no-replace publication")
    def test_recover_after_rename_and_preserve_failed_history(self):
        with evidence_fixture() as (svc,req,doc,_), tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch("bs_skye_workbench.generation_workflow.require_space"):
                flow=core(svc,root)
                p=flow.run(prepare_request(req,doc))
                flow.run(approval(p))
                original=Publication.publish
                def crash(store,raw,**kw):
                    return original(store,raw,checkpoint=stop_at("RENAMED"),**kw)
                with patch.object(Publication,"publish",crash):
                    with self.assertRaises(Interrupted):
                        flow.run(action(PUBLISH,req,p))
                self.assertEqual(history(svc,req.load)["rows"][0]["last_execution"],"FAILED")
                for _ in range(2):
                    self.assertEqual(core(svc,root).run(action(VERIFY,req,p))["status"],"COMMITTED_VERIFIED")
                self.assertEqual(svc.db.execute("SELECT count(*) FROM audit_events WHERE event_code=?",
                                                (RECONCILED_EVENT,)).fetchone(),(1,))
                row=history(svc,req.load)["rows"][0]
                self.assertEqual(row["last_execution"],"FAILED")
                self.assertTrue(row["recorded_commit"])

    @unittest.skipUnless(os.name=="nt" and not ELEVATED,"Private Windows integration requires non-elevated host")
    def test_private_workspace_publication(self):
        with evidence_fixture() as (svc,req,doc,_), tempfile.TemporaryDirectory() as tmp:
            svc.ops._actor=WindowsApi().actor().value
            workspace=Path(tmp).resolve()/"workspace"
            with open_analysis_workspace(workspace,ROOT,released=True) as root:
                with patch("bs_skye_workbench.generation_workflow.require_space"):
                    flow=GenerationWorkflow(svc,root,ROOT)
                    p=flow.run(prepare_request(req,doc))
                    flow.run(approval(p))
                    result=flow.run(action(PUBLISH,req,p))
                    self.assertTrue(Path(result["package_path"]).is_file())
            with open_analysis_workspace(workspace,ROOT,released=True) as root:
                result=GenerationWorkflow(svc,root,ROOT).run(action(VERIFY,req,p))
                self.assertEqual(result["status"],"COMMITTED_VERIFIED")


    def test_historical_approval_requires_current_version_and_recheck(self):
        with evidence_fixture() as (svc,req,doc,_), tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch("bs_skye_workbench.generation_workflow.require_space"):
                flow=core(svc,root)
                prepared=flow.run(prepare_request(req,doc))
                flow.run(approval(prepared))
                verified=flow.run(action(VERIFY,req,prepared))
                self.assertTrue(verified["can_publish"])
                self.assertTrue(verified["can_revoke"])
                svc.ops._app_version="d"*40
                stale=flow.run(action(VERIFY,req,prepared))
                self.assertEqual(stale["status"],"APPROVAL_STALE")
                self.assertNotIn("can_publish",stale)
                self.assertTrue(stale["can_revoke"])
                with self.assertRaisesRegex(IntegrityError,"GEN_VERSION_MISMATCH"):
                    flow.run(action(PUBLISH,req,prepared))
                self.assertEqual(flow.run(action(REVOKE,req,prepared))["status"],"ABORTED")
