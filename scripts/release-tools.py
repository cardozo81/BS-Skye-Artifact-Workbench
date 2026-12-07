"""Offline verification of the accepted analysis ZIP and binary Git procedure recovery."""
import argparse
import hashlib
import json
import ntpath
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

MAX_PACKAGE = 128 * 1024**2
MAX_MEMBERS = 2048
MAX_MANIFEST = 1024**2
MAX_PROCEDURE = 1024**2
RECORD = Path(__file__).resolve().parents[1] / "releases" / "op3-analysis.json"
REQUIRED = {"INICIAR.cmd", "runtime/python.exe", "runtime/python313.dll",
            "runtime/python313.zip", "runtime/python313._pth", "runtime/LICENSE.txt",
            "src/bs_skye_workbench/__main__.py", "src/bs_skye_workbench/analysis_entry.py",
            "src/bs_skye_workbench/tzdata/sao_paulo.tzif", "README.md"}


class VerificationError(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise VerificationError(code)


def hex_digest(value, length):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{%d}" % length, value) is not None


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def parse_json(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def safe_member(name):
    path = PurePosixPath(name)
    return (bool(path.parts) and not path.is_absolute() and str(path) == name
            and all(part not in (".", "..") and not part.endswith((".", " "))
                    and not re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", part.split(".")[0])
                    for part in path.parts)
            and not any(ord(ch) < 32 or ch in '\\:<>"|?*' for ch in name))


def verify_package(path, record):
    """Read one pinned package, never extract or execute its members."""
    with path.open("rb") as stream:
        # Bound the entire archive before parsing and use the very same bytes for all checks.
        raw = stream.read(MAX_PACKAGE + 1)
    return verify_package_bytes(raw, record)


def verify_package_bytes(raw, record):
    """Same trust anchor and checks for already bounded immutable transport bytes."""
    require(hex_digest(record["package_sha256"], 64) and hex_digest(record["commit"], 40), "RECORD_FORMAT")
    require(len(raw) <= MAX_PACKAGE, "PACKAGE_LIMIT")
    require(hashlib.sha256(raw).hexdigest() == record["package_sha256"], "PACKAGE_HASH")
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        require(0 < len(infos) <= MAX_MEMBERS, "MEMBER_COUNT")
        names, folded = {}, set()
        for info in infos:
            name = info.filename
            require(info.orig_filename == name and safe_member(name) and not info.is_dir(), "MEMBER_NAME")
            require(name.casefold() not in folded, "MEMBER_DUPLICATE")
            require(info.compress_type == zipfile.ZIP_STORED and not info.flag_bits & 1
                    and (info.external_attr >> 16) & 0o170000 != 0o120000, "MEMBER_FORMAT")
            names[name] = info
            folded.add(name.casefold())
        require(sum(info.file_size for info in infos) <= MAX_PACKAGE, "EXPANDED_LIMIT")
        require("manifest.json" in names and names["manifest.json"].file_size <= MAX_MANIFEST, "MANIFEST_LIMIT")
        manifest = parse_json(archive.read(names["manifest.json"]))
        require(isinstance(manifest, dict) and set(manifest) == {"kind", "commit", "runtime", "files"}, "MANIFEST_FORMAT")
        require(all(manifest[key] == record[key] for key in ("kind", "commit", "runtime")), "MANIFEST_IDENTITY")
        files = manifest["files"]
        require(isinstance(files, dict) and set(files) == set(names) - {"manifest.json"}, "MANIFEST_INVENTORY")
        require(REQUIRED <= set(files) and "ACEITE-OP1.cmd" not in files, "ANALYSIS_LAYOUT")
        for name, expected in files.items():
            require(hex_digest(expected, 64), "MEMBER_HASH_FORMAT")
            with archive.open(names[name]) as member:
                require(hashlib.file_digest(member, "sha256").hexdigest() == expected, "MEMBER_HASH")
    return {"status": "PASS", "commit": record["commit"], "package_sha256": record["package_sha256"],
            "files": len(files), "generation": "BLOCKED", "scope": "PACKAGE_BYTES_ONLY"}


def recover_procedure(repo, commit, blob, relative, output):
    """Recover exact bytes of a pinned .ps1 blob, exclusively create an output, never execute."""
    require(hex_digest(commit, 40) and hex_digest(blob, 40), "GIT_PIN_FORMAT")
    require(safe_member(relative) and relative.startswith("scripts/") and relative.endswith(".ps1"), "PROCEDURE_PATH")
    repo = repo.resolve(strict=True)
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args], stderr=subprocess.DEVNULL)

    root = Path(git("rev-parse", "--show-toplevel").decode("utf-8").rstrip("\r\n")).resolve(strict=True)
    require(root == repo, "REPO_ROOT")
    require(safe_member(output.name) and not ntpath.isreserved(output.name)
            and output.suffix.lower() == ".ps1", "OUTPUT_LOCATION")
    # Resolve only the parent: exclusive creation must not follow the final link.
    output = output.parent.resolve(strict=True) / output.name
    require(not output.is_relative_to(repo), "OUTPUT_LOCATION")
    if output.is_symlink():
        raise FileExistsError("OUTPUT_EXISTS")

    require(git("cat-file", "-t", commit).strip() == b"commit", "GIT_COMMIT_TYPE")
    require(git("rev-parse", commit + ":" + relative).strip() == blob.encode("ascii"), "TREE_BLOB")
    require(git("cat-file", "-t", blob).strip() == b"blob", "GIT_BLOB_TYPE")
    size = int(git("cat-file", "-s", blob))
    require(0 < size <= MAX_PROCEDURE, "PROCEDURE_LIMIT")
    data = git("cat-file", "blob", blob)
    header = f"blob {len(data)}\0".encode("ascii")
    require(len(data) == size and hashlib.sha1(header + data, usedforsecurity=False).hexdigest() == blob, "PROCEDURE_HASH")
    with output.open("xb") as stream:
        stream.write(data)
    require(output.read_bytes() == data, "OUTPUT_BYTES")
    return {"status": "PASS", "commit": commit, "blob": blob, "executed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify-package")
    verify.add_argument("package", type=Path)
    recover = sub.add_parser("recover-procedure")
    recover.add_argument("--repo", type=Path, required=True)
    recover.add_argument("--commit", required=True)
    recover.add_argument("--blob", required=True)
    recover.add_argument("--path", required=True)
    recover.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "verify-package":
            result = verify_package(args.package, parse_json(RECORD.read_bytes()))
        else:
            result = recover_procedure(args.repo, args.commit, args.blob, args.path, args.output)
        print(json.dumps(result, sort_keys=True))
        return 0
    except VerificationError as exc:
        code = str(exc)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError):
        code = "IO_OR_FORMAT"
    print(json.dumps({"status": "FAIL", "code": code}, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
