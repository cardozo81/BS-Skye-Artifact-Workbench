"""Prepare or reverify a pinned analysis installation; never launch or open a workspace."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stage_candidate", Path(__file__).with_name("stage-analysis-candidate.py"))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
release = stage.release
require = release.require
MAX_CANDIDATES = 16


def safe_stat(path):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "CODE_REPARSE")
    return info


def local_absolute(path, code):
    require(path.is_absolute() and ".." not in path.parts, code)
    if os.name == "nt":
        require(re.fullmatch(r"[A-Za-z]:", path.drive) is not None, code)
        require(stage.ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 3,
                "SOURCE_VOLUME")


def source_file(path):
    local_absolute(path, "PACKAGE_PATH")
    for parent in reversed(path.parents):
        require(stat.S_ISDIR(safe_stat(parent).st_mode), "PACKAGE_PARENT")
    require(stat.S_ISREG(safe_stat(path).st_mode), "PACKAGE_NOT_FILE")
    return path


def select_package(directory, record):
    """Only the expected browser download names, never recursively search arbitrary ZIPs."""
    local_absolute(directory, "DOWNLOAD_DIRECTORY")
    for parent in (*reversed(directory.parents), directory):
        require(stat.S_ISDIR(safe_stat(parent).st_mode), "DOWNLOAD_DIRECTORY")
    stem = PurePosixPath(record["inner_name"]).stem
    pattern = re.compile(re.escape(stem) + r"(?: \([0-9]{1,4}\))?\.zip", re.IGNORECASE)
    candidates = []
    for path in directory.iterdir():
        if pattern.fullmatch(path.name):
            candidates.append(path)
            require(len(candidates) <= MAX_CANDIDATES, "DOWNLOAD_CANDIDATE_LIMIT")
    require(bool(candidates), "DOWNLOAD_NOT_FOUND")
    for path in sorted(candidates, key=lambda p: p.name.casefold()):
        try:
            raw, transport = stage.resolve_inner(source_file(path), record)
            release.verify_package_bytes(raw, record)
        except (release.VerificationError, OSError, ValueError, RuntimeError, zipfile.BadZipFile):
            continue
        return path, raw, transport
    raise release.VerificationError("DOWNLOAD_NO_PIN_MATCH")


def expected_inventory(raw, record):
    receipt = release.verify_package_bytes(raw, record)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        manifest_raw = archive.read("manifest.json")
        manifest = release.parse_json(manifest_raw)
        hashes = {**manifest["files"], "manifest.json": stage.digest(manifest_raw)}
        sizes = {name: archive.getinfo(name).file_size for name in hashes}
    return receipt, hashes, sizes


def verify_installation(target, hashes, sizes):
    """Read-only exact inventory, size and SHA-256 comparison to pinned archive."""
    require(stat.S_ISDIR(safe_stat(target).st_mode), "INSTALL_NOT_DIRECTORY")
    expected_dirs = {str(parent) for name in hashes for parent in PurePosixPath(name).parents
                     if str(parent) != "."}
    seen_files, seen_dirs = set(), set()
    pending = [target]
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            name = path.relative_to(target).as_posix()
            info = safe_stat(path)
            if stat.S_ISDIR(info.st_mode):
                require(name in expected_dirs, "INSTALL_INVENTORY")
                seen_dirs.add(name)
                pending.append(path)
            else:
                require(name in hashes and stat.S_ISREG(info.st_mode), "INSTALL_INVENTORY")
                require(info.st_nlink == 1, "INSTALL_HARDLINK")
                require(info.st_size == sizes[name], "INSTALL_FILE_SIZE")
                with path.open("rb") as stream:
                    require(hashlib.file_digest(stream, "sha256").hexdigest() == hashes[name],
                            "INSTALL_FILE_HASH")
                seen_files.add(name)
    require(seen_files == set(hashes) and seen_dirs == expected_dirs, "INSTALL_INVENTORY")


def prepare(record, install_parent, *, package=None, download_dir=None):
    require((package is None) != (download_dir is None), "PACKAGE_SELECTION")
    require(record["scope"] == "ANALYSIS_CANDIDATE_ONLY"
            and record["status"] == "CI_PASS_NOT_OPERATIONAL_ACCEPTANCE", "RECORD_SCOPE")
    parent = stage._parent(install_parent, ROOT)
    for ancestor in (parent, *parent.parents):
        require(not os.path.lexists(ancestor / "manifest.json"), "EXISTING_APPLICATION_PARENT")
    if package is None:
        package, raw, transport = select_package(download_dir, record)
    else:
        raw, transport = stage.resolve_inner(source_file(package), record)
    receipt, hashes, sizes = expected_inventory(raw, record)
    target = parent / ("BS-Skye-" + record["commit"][:12])
    if os.path.lexists(target):
        outcome = "EXISTING_VERIFIED"
    else:
        stage.stage(package, parent, record)
        outcome = "NEW_STAGED"
    verify_installation(target, hashes, sizes)
    return {**receipt, "scope": "VERSIONED_ANALYSIS_CODE_ONLY", "transport": transport,
            "installation": outcome, "installed_bytes": "PASS", "no_overwrite": "PASS",
            "manifest_sha256": hashes["manifest.json"], "workspace": "NOT_OPENED",
            "session": "NOT_STARTED", "application": str(target)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", choices=tuple(stage.RECORDS), required=True)
    parser.add_argument("--install-parent", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--package", type=Path)
    selection.add_argument("--download-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        record = release.parse_json(stage.RECORDS[args.candidate].read_bytes())
        print(json.dumps(prepare(record, args.install_parent, package=args.package,
                                 download_dir=args.download_dir), sort_keys=True))
        return 0
    except release.VerificationError as exc:
        code = str(exc)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile):
        code = "IO_OR_FORMAT"
    print(json.dumps({"status": "FAIL", "code": code, "workspace": "NOT_OPENED",
                      "session": "NOT_STARTED", "generation": "BLOCKED"}, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
