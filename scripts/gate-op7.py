"""Integrated durable synthetic generation proof; no operational inputs."""
import argparse
import ctypes
import importlib.util
import json
from pathlib import Path
import sys

from bs_skye_workbench.publication import open_publication, digest
from bs_skye_workbench.windows import WindowsApi, WindowsControlError, local_path

spec=importlib.util.spec_from_file_location("op6_lab",Path(__file__).with_name("gate-op6.py"))
lab=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=lab
spec.loader.exec_module(lab)


class SyntheticInterruption(RuntimeError):
    pass


def run_protocol(root, *, open_store, actor):
    """Internal synthetic protocol. The caller supplies an already isolated store."""
    repository=Path(__file__).resolve().parents[1]
    root=Path(root)
    root.mkdir(mode=0o700,exist_ok=False)
    operation=root/"private-operation"
    with lab.laboratory() as (svc,load,expected):
        frozen=lab.prepare(svc,load,expected)
        approval=lab.approve(frozen,frozen.fingerprint)
        with open_store(operation,repository_root=repository) as store:
            store.approve(plan_hash=approval.reviewed.fingerprint,explicit_hash=approval.review_sha256,actor=actor)
        # Persist approval across a full SQLite close/reopen, then revalidate.
        fresh=lab.prepare(svc,load,expected)
        members=lab.verified_members(frozen,fresh,approval,{"scope":lab.KIND,"stage":"PRE_PUBLICATION",
                     "events":[{"code":"SYNTHETIC_APPROVAL_PERSISTED"},{"code":"FRESH_PLAN_MATCH"}]})
        raw=lab.encode_zip(members)
        lab.verify_zip(raw,members,frozen)
        def interrupt(phase):
            if phase=="RENAMED":
                raise SyntheticInterruption()
        with open_store(operation,repository_root=repository) as store:
            try:
                store.publish(raw,plan_hash=lab.review(fresh,approval.reviewed.decisions).fingerprint,approved_hash=approval.review_sha256,actor=actor,checkpoint=interrupt)
            except SyntheticInterruption:
                lab.require(store.row()[4]=="PREPARED","OP7_PREPARED")
            else:
                raise RuntimeError("OP7_INTERRUPTION_NOT_OBSERVED")
        with open_store(operation,repository_root=repository) as store:
            recovered=store.read_committed()
            lab.require(recovered==raw,"OP7_RECOVERED_BYTES")
            lab.verify_zip(recovered,members,frozen)
            events=[row[0] for row in store.db.execute("SELECT code FROM publication_events ORDER BY id")]
            lab.require(events==["APPROVED","PREPARED","RECOVERED_COMMIT"],"OP7_EVENTS")
        manifest=json.loads(members["manifest.json"])
        result={"status":"PASS","scope":"OP7_SYNTHETIC_DURABLE_PUBLICATION",
                "generation":"BLOCKED","coverage":"INDETERMINATE","approval":"PERSISTED",
                "replay":"PASS","recovery":"COMMITTED","review_sha256":approval.review_sha256,
                "scripts":manifest["scripts_count"],"changed":manifest["changed_scripts"],
                "unchanged":manifest["unchanged_scripts"],"sha256":digest(recovered),"events":events}
        return result


def run(root):
    api=WindowsApi()
    actor=api.actor()
    if ctypes.windll.shell32.IsUserAnAdmin():
        raise WindowsControlError("Execute sem privilégios administrativos.")
    path=Path(local_path(root))
    api.check_volume(path.drive)
    repo=Path(__file__).resolve().parents[1]
    lab.require(path.parent.resolve(strict=True)==path.parent and not path.is_relative_to(repo)
                and not repo.is_relative_to(path),"OP7_OUTPUT_LOCATION")
    result=run_protocol(path,open_store=open_publication,actor=actor.value)
    result["private_windows_controls"]="PASS"
    with (path/"OP7-EVIDENCE.json").open("x",encoding="ascii") as stream:
        json.dump(result,stream,sort_keys=True)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run(args.output_dir),sort_keys=True))


if __name__=="__main__":
    main()
