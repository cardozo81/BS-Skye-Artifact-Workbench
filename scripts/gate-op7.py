"""Integrated durable synthetic generation proof; no operational inputs."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

from bs_skye_workbench.publication import open_publication, digest
from bs_skye_workbench.windows import WindowsApi

spec=importlib.util.spec_from_file_location("op6_lab",Path(__file__).with_name("gate-op6.py"))
lab=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=lab
spec.loader.exec_module(lab)


class SyntheticInterruption(RuntimeError):
    pass


def run(root):
    repository=Path(__file__).resolve().parents[1]
    root=Path(root)
    # All content is generated internally; only the destination is selectable.
    root.mkdir(mode=0o700,exist_ok=False)
    operation=root/"private-operation"
    actor=WindowsApi().actor().value
    with lab.laboratory() as (svc,load,expected):
        frozen=lab.prepare(svc,load,expected)
        approval=lab.approve(frozen,frozen.fingerprint)
        with open_publication(operation,repository_root=repository) as store:
            store.approve(plan_hash=frozen.fingerprint,explicit_hash=approval.plan_sha256,actor=actor)
        # Persist approval across a full SQLite close/reopen, then revalidate.
        fresh=lab.prepare(svc,load,expected)
        members=lab.verified_members(frozen,fresh,approval,{"scope":lab.KIND,"stage":"PRE_PUBLICATION",
                     "events":[{"code":"SYNTHETIC_APPROVAL_PERSISTED"},{"code":"FRESH_PLAN_MATCH"}]})
        raw=lab.encode_zip(members)
        lab.verify_zip(raw,members,frozen)
        def interrupt(phase):
            if phase=="RENAMED":
                raise SyntheticInterruption()
        with open_publication(operation,repository_root=repository) as store:
            try:
                store.publish(raw,plan_hash=fresh.fingerprint,approved_hash=approval.plan_sha256,actor=actor,checkpoint=interrupt)
            except SyntheticInterruption:
                lab.require(store.row()[4]=="PREPARED","OP7_PREPARED")
            else:
                raise RuntimeError("OP7_INTERRUPTION_NOT_OBSERVED")
        with open_publication(operation,repository_root=repository) as store:
            recovered=store.read_committed()
            lab.require(recovered==raw,"OP7_RECOVERED_BYTES")
            lab.verify_zip(recovered,members,frozen)
            events=[row[0] for row in store.db.execute("SELECT code FROM publication_events ORDER BY id")]
            lab.require(events==["APPROVED","PREPARED","RECOVERED_COMMIT"],"OP7_EVENTS")
        manifest=json.loads(members["manifest.json"])
        result={"status":"PASS","scope":"OP7_SYNTHETIC_DURABLE_PUBLICATION",
                "generation":"BLOCKED","coverage":"INDETERMINATE","approval":"PERSISTED",
                "replay":"PASS","private_windows_controls":"PASS","recovery":"COMMITTED",
                "scripts":manifest["scripts_count"],"changed":manifest["changed_scripts"],
                "unchanged":manifest["unchanged_scripts"],"sha256":digest(recovered),"events":events}
        # Only sanitized evidence is exported from the lab, never SID/journal.
        with (root/"OP7-EVIDENCE.json").open("x",encoding="ascii") as stream:
            json.dump(result,stream,sort_keys=True)
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run(args.output_dir),sort_keys=True))


if __name__=="__main__":
    main()
