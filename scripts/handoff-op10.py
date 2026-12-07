"""OP10 local partial homologation handoff. No qualification or generation."""
import argparse
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "op10_stage", Path(__file__).with_name("stage-analysis-candidate.py"))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
require = stage.require


def require_host():
    require(os.name == "nt", "WINDOWS_REQUIRED")
    require(sys.version_info[:2] == (3, 13), "PYTHON_313_REQUIRED")
    require(not ctypes.windll.shell32.IsUserAnAdmin(), "NON_ELEVATED_REQUIRED")


def checked_parent(path):
    parent = stage._parent(path, ROOT)
    # Do not nest a new installation or workspace in any existing application.
    for ancestor in (parent, *parent.parents):
        require(not os.path.lexists(ancestor / "manifest.json"), "EXISTING_APPLICATION_PARENT")
    return parent


def handoff(package, install_parent, *, launch=False, workspace_parent=None):
    require_host()
    require(launch == (workspace_parent is not None), "EXPLICIT_WORKSPACE_PARENT_REQUIRED")
    parent = checked_parent(install_parent)
    record = stage.release.parse_json(stage.RECORDS["op10"].read_bytes())
    target = parent / ("BS-Skye-" + record["commit"][:12])
    workspace = None
    if launch:
        data_parent = checked_parent(workspace_parent)
        # A new, separate directory; no automatic reuse, migration or recovery
        # of the operator's existing catalog, even if explicitly named here.
        require(not data_parent.is_relative_to(target), "WORKSPACE_IN_APPLICATION")
        workspace = data_parent / ("BS-Skye-OP10-Homologacao-" + uuid4().hex)
        require(not target.is_relative_to(workspace), "APPLICATION_IN_WORKSPACE")
        require(not os.path.lexists(workspace), "WORKSPACE_EXISTS")
    receipt = stage.stage(package, parent, record)
    require(receipt["status"] == "PASS" and receipt["commit"] == record["commit"]
            and receipt["package_sha256"] == record["package_sha256"]
            and receipt["workspace"] == "NOT_OPENED"
            and receipt["extraction"] == "PASS" and receipt["no_overwrite"] == "PASS"
            and receipt["generation"] == "BLOCKED"
            and Path(receipt["application"]) == target, "STAGING_RECEIPT")
    result = {"scope": "OP10_PARTIAL_ANALYSIS_HOMOLOGATION_ONLY",
              "application_commit": record["commit"], "package": "VERIFIED_AND_STAGED",
              "session": "NOT_STARTED", "analysis_acceptance": "NOT_RECORDED",
              "E07": "NOT_PROVEN", "E08": "INDETERMINATE",
              "generation": "BLOCKED", "integral_homologation": "BLOCKED"}
    print("LOCAL_ONLY_APPLICATION " + str(target), flush=True)
    if launch:
        # Exclusive creation; let the existing runtime validate owner, protected
        # DACL, NTFS, path, workspace identity and lock. No permission changes.
        workspace.mkdir(mode=0o700, exist_ok=False)
        print("LOCAL_ONLY_WORKSPACE " + str(workspace), flush=True)
        print("Select only locally authorized sources. Do not execute SQL. "
              "Close via the interface. Return only the sanitized checklist.", flush=True)
        process = subprocess.run([str(target / "runtime" / "python.exe"), "-B", "-m",
                                  "bs_skye_workbench", "workbench-analysis",
                                  "--workspace", str(workspace)], cwd=target, check=False)
        result["session"] = "CLOSED_NOT_ACCEPTED" if process.returncode == 0 else "LAUNCH_OR_SESSION_FAILED"
        result["status"] = "READY_FOR_REVIEW" if process.returncode == 0 else "FAIL"
    else:
        result["status"] = "PREPARED_NOT_ACCEPTED"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--install-parent", type=Path, required=True)
    parser.add_argument("--launch", action="store_true",
                        help="Explicitly launch analysis in a new workspace only")
    parser.add_argument("--workspace-parent", type=Path,
                        help="Existing local parent for a new dedicated workspace; only with --launch")
    args = parser.parse_args(argv)
    try:
        result = handoff(args.package, args.install_parent, launch=args.launch,
                         workspace_parent=args.workspace_parent)
        print(json.dumps(result, sort_keys=True), flush=True)
        return 2 if result["status"] == "FAIL" else 0
    except stage.release.VerificationError as exc:
        code = str(exc)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile):
        code = "IO_OR_FORMAT"
    print(json.dumps({"status": "FAIL", "code": code,
                      "analysis_acceptance": "NOT_RECORDED", "generation": "BLOCKED",
                      "integral_homologation": "BLOCKED"}, sort_keys=True), flush=True)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
