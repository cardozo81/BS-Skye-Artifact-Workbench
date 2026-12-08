"""Offline staging of trusted pinned analysis candidates, not a workspace upgrade."""
import argparse
import ctypes
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RECORD=ROOT/"releases"/"op8-analysis-candidate.json"
RECORDS={"op8":RECORD,"op9":ROOT/"releases"/"op9-analysis-candidate.json",
         "op10":ROOT/"releases"/"op10-analysis-candidate.json",
         "op15":ROOT/"releases"/"op15-analysis-candidate.json",
         "uiv2":ROOT/"releases"/"ui-v2-analysis-candidate.json",
         "uiv2r1":ROOT/"releases"/"ui-v2-r1-analysis-candidate.json",
         "op16":ROOT/"releases"/"op16-human-test-candidate.json",
         "op17":ROOT/"releases"/"op17-controlled-review-candidate.json",
         "op19":ROOT/"releases"/"op19-qualification-preparation-candidate.json",
         "op20":ROOT/"releases"/"op20-review-integrity-candidate.json",
         "op21rc1":ROOT/"releases"/"op21-rc1-candidate.json",
         "op23final":ROOT/"releases"/"op23-final-candidate.json",
         "op23finalr1":ROOT/"releases"/"op23-final-r1-candidate.json",
         "op23finalr2":ROOT/"releases"/"op23-final-r2-candidate.json"}
spec=importlib.util.spec_from_file_location("release_tools",Path(__file__).with_name("release-tools.py"))
release=importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

MAX_TRANSPORT=release.MAX_PACKAGE+16*1024**2
require=release.require


def record_scope(record):
    require(record["scope"] in ("ANALYSIS_CANDIDATE_ONLY", "HOMOLOGATION_GENERATION_CANDIDATE")
            and record["status"] == "CI_PASS_NOT_OPERATIONAL_ACCEPTANCE", "RECORD_SCOPE")
    if record["scope"] == "HOMOLOGATION_GENERATION_CANDIDATE":
        return {"scope": "VERSIONED_HOMOLOGATION_CODE_ONLY", "generation": "NOT_STARTED"}
    return {"scope": "VERSIONED_ANALYSIS_CODE_ONLY", "generation": "BLOCKED"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def resolve_inner(selected, record):
    """Accept exact inner bytes, or one pinned member of an outer transport ZIP."""
    require(release.hex_digest(record["package_sha256"],64)
            and release.hex_digest(record["commit"],40),"RECORD_FORMAT")
    name=record["inner_name"]
    require(release.safe_member(name) and PurePosixPath(name).name==name
            and name.endswith(".zip"),"RECORD_INNER_NAME")
    with selected.open("rb") as stream:
        transport=stream.read(MAX_TRANSPORT+1)
    require(0<len(transport)<=MAX_TRANSPORT,"TRANSPORT_LIMIT")
    if digest(transport)==record["package_sha256"]:
        return transport,"INNER"
    try:
        with zipfile.ZipFile(io.BytesIO(transport)) as outer:
            infos=outer.infolist()
            require(0<len(infos)<=32,"TRANSPORT_INVENTORY")
            matches=[i for i in infos if PurePosixPath(i.filename).name.casefold()==name.casefold()]
            require(len(matches)==1,"TRANSPORT_INNER_COUNT")
            info=matches[0]
            require(info.orig_filename==info.filename and release.safe_member(info.filename)
                    and PurePosixPath(info.filename).name==name and not info.is_dir()
                    and 0<info.file_size<=release.MAX_PACKAGE and not info.flag_bits&1
                    and info.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                    and (info.external_attr>>16)&0o170000!=0o120000,"TRANSPORT_INNER_FORMAT")
            with outer.open(info) as stream:
                raw=stream.read(release.MAX_PACKAGE+1)
            require(len(raw)==info.file_size,"TRANSPORT_INNER_SIZE")
    except zipfile.BadZipFile as exc:
        raise release.VerificationError("TRANSPORT_FORMAT") from exc
    require(digest(raw)==record["package_sha256"],"PACKAGE_HASH")
    return raw,"OUTER"


def _parent(path, repository):
    """Explicit existing local code parent; never adopt a workspace."""
    require(os.name=="nt","WINDOWS_REQUIRED")
    # Code-only file extraction requires no privilege. No workspace access,
    # security policy adjustment, installation or launch is performed here.
    require(path.is_absolute() and re.fullmatch(r"[A-Za-z]:",path.drive) is not None
            and len(path.parts)>1 and all(not os.path.isreserved(x) and x!=".." for x in path.parts[1:]),
            "INSTALL_PARENT")
    require(ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor))==3,"INSTALL_VOLUME")
    resolved=path.resolve(strict=True)
    require(resolved==path and resolved.is_dir(),"INSTALL_PARENT")
    require(not resolved.is_relative_to(repository) and not repository.is_relative_to(resolved),"INSTALL_REPOSITORY")
    for ancestor in (resolved,*resolved.parents):
        info=ancestor.lstat()
        require(not getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "INSTALL_REPARSE")
        require(not os.path.lexists(ancestor/"analysis-workspace.v1")
                and not os.path.lexists(ancestor/"catalog-data"),"INSTALL_WORKSPACE")
    return resolved


def stage(selected, install_parent, record, *, repository=ROOT):
    """Verify, extract exclusive bytes to a new version, and publish by no-replace rename."""
    parent=_parent(install_parent,repository.resolve(strict=True))
    scope=record_scope(record)
    raw,transport=resolve_inner(selected,record)
    target=parent/("BS-Skye-"+record["commit"][:12])
    require(not os.path.lexists(target),"INSTALL_EXISTS")
    with tempfile.TemporaryDirectory(prefix=".bs-skye-stage-",dir=parent) as temporary:
        stage_root=Path(temporary)
        pinned=stage_root/"verified.zip"
        with pinned.open("xb") as stream:
            stream.write(raw)
        receipt=release.verify_package(pinned,record)
        payload=stage_root/"application"
        payload.mkdir(mode=0o700)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest=release.parse_json(archive.read("manifest.json"))
            expected={**manifest["files"],"manifest.json":digest(archive.read("manifest.json"))}
            # All names, file types, sizes, SHA-256s and layout were checked
            # against these exact immutable bytes by the trusted verifier.
            for name,expected_hash in expected.items():
                path=payload.joinpath(*PurePosixPath(name).parts)
                path.parent.mkdir(parents=True,exist_ok=True)
                data=archive.read(name)
                with path.open("xb") as stream:
                    stream.write(data)
                with path.open("rb") as stream:
                    require(hashlib.file_digest(stream,"sha256").hexdigest()==expected_hash,"EXTRACTED_HASH")
            require({p.relative_to(payload).as_posix() for p in payload.rglob("*") if p.is_file()}
                    ==set(expected),"EXTRACTED_INVENTORY")
        # Windows os.rename fails if target exists, including concurrent creation.
        # No existing code or workspace is deleted, upgraded, opened or launched.
        os.rename(payload,target)
    return {**receipt,**scope,"transport":transport,"extraction":"PASS","no_overwrite":"PASS",
            "workspace":"NOT_OPENED","application":str(target)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate",choices=tuple(RECORDS),default="op8",
                        help="Pinned candidate; OP8 remains the backward-compatible default")
    parser.add_argument("--package",required=True,type=Path)
    parser.add_argument("--install-parent",required=True,type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(stage(args.package,args.install_parent,release.parse_json(RECORDS[args.candidate].read_bytes())),sort_keys=True))
        return 0
    except release.VerificationError as exc:
        code=str(exc)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile):
        code="IO_OR_FORMAT"
    print(json.dumps({"status":"FAIL","code":code,"workspace":"NOT_OPENED","generation":"BLOCKED"},sort_keys=True))
    return 2


if __name__=="__main__":
    raise SystemExit(main())
