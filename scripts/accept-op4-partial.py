"""Focused offline OP4 acceptance; never launch the recovered OP3 procedure."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

TOOL_BLOB = "02a6f2579ede52f62d3e172e8424bde594d36d56"
RECORD_BLOB = "e494f9303ba70508b6d325c968ecc609bdfe4572"
OP3_COMMIT = "d3465328b9af9ea409a22d1c60220401692b645c"
OP3_BLOB = "ada0ea2bc76ff086b0e94af3be51f16bffa44ce5"
OP3_PATH = "scripts/accept-op3.ps1"


def check(condition, code):
    if not condition:
        raise ValueError(code)


def git_blob_id(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data, usedforsecurity=False).hexdigest()


def read_blob(repo, blob):
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args],
                                       stderr=subprocess.DEVNULL)
    check(git("cat-file", "-t", blob).strip() == b"blob", "BLOB_TYPE")
    size = int(git("cat-file", "-s", blob))
    check(0 < size <= 1024**2, "BLOB_LIMIT")
    raw = git("cat-file", "blob", blob)
    check(len(raw) == size and git_blob_id(raw) == blob, "BLOB_INTEGRITY")
    return raw


def accept(repo, package):
    repo = repo.resolve(strict=True)
    package = package.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="BS-Skye-OP4-") as directory:
        root = Path(directory).resolve(strict=True)
        check(not root.is_relative_to(repo), "TEMP_LOCATION")
        scripts = root / "scripts"
        releases = root / "releases"
        scripts.mkdir()
        releases.mkdir()
        tool = scripts / "release-tools.py"
        record_path = releases / "op3-analysis.json"
        tool.write_bytes(read_blob(repo, TOOL_BLOB))
        record_path.write_bytes(read_blob(repo, RECORD_BLOB))
        check(git_blob_id(tool.read_bytes()) == TOOL_BLOB and
              git_blob_id(record_path.read_bytes()) == RECORD_BLOB, "TOOL_INTEGRITY")
        record = json.loads(record_path.read_bytes())

        def run(*args):
            result = subprocess.run([sys.executable, "-I", str(tool), *map(str, args)],
                                    capture_output=True, check=False)
            return result.returncode, json.loads(result.stdout)

        code, report = run("verify-package", package)
        check(code == 0 and report.get("status") == "PASS" and
              report.get("commit") == OP3_COMMIT == record["commit"] and
              report.get("package_sha256") == record["package_sha256"] and
              report.get("generation") == "BLOCKED" and
              report.get("scope") == "PACKAGE_BYTES_ONLY" and
              isinstance(report.get("files"), int) and report["files"] > 0, "PACKAGE_VERIFICATION")
        output = root / "recovered-op3.ps1"
        args = ("recover-procedure", "--repo", repo, "--commit", OP3_COMMIT,
                "--blob", OP3_BLOB, "--path", OP3_PATH, "--output", output)
        code, recovered = run(*args)
        check(code == 0 and recovered == {"status": "PASS", "commit": OP3_COMMIT,
              "blob": OP3_BLOB, "executed": False}, "RECOVERY")
        original = output.read_bytes()
        check(git_blob_id(original) == OP3_BLOB, "RECOVERED_BLOB")
        code, rejected = run(*args)
        check(code == 2 and rejected == {"status": "FAIL", "code": "IO_OR_FORMAT"} and
              output.read_bytes() == original, "NO_OVERWRITE")
        return {"status": "PASS", "package": "PASS", "manifest_inventory": "PASS",
                "files": report["files"], "tool_integrity": "PASS", "recovered_blob": "PASS",
                "no_overwrite": "PASS", "recovered_procedure_executed": False,
                "generation": "BLOCKED", "scope": "OP4_PARTIAL_FOCUSED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    try:
        check(sys.platform == "win32" and sys.version_info[:3] == (3, 13, 14), "WINDOWS_REFERENCE_REQUIRED")
        result = accept(args.repo, args.package)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError):
        print(json.dumps({"status": "FAIL", "scope": "OP4_PARTIAL_FOCUSED"}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
