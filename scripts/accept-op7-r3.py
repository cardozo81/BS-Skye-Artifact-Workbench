"""Pinned binary recovery of OP7 gate code; no checkout, input files or existing data."""
import ctypes
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import uuid

COMMIT = "2a06dbc273426948f800b580f5ad7976a156b09a"
PATHS = ("src","tests/test_publication.py","tests/test_publication_windows.py",
         "scripts/gate-op6.py","scripts/gate-op7.py")


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def main():
    require(os.name=="nt" and sys.version_info[:3]==(3,13,14)
            and sys.maxsize>2**32,"REFERENCE_WINDOWS_PYTHON_REQUIRED")
    require(not ctypes.windll.shell32.IsUserAnAdmin(),"NON_ELEVATED_REQUIRED")
    repo,git=sys.argv[1:]
    repo=Path(repo).resolve(strict=True)
    def git_bytes(*args):
        return subprocess.check_output([git,"--no-replace-objects","-C",str(repo),*args])
    git_bytes("merge-base","--is-ancestor",COMMIT,"origin/main")
    entries=[]
    seen=set()
    for record in git_bytes("ls-tree","-r","-z","--full-tree",COMMIT,"--",*PATHS).split(b"\0"):
        if not record:
            continue
        metadata,name=record.split(b"\t",1)
        mode,kind,blob=metadata.decode("ascii").split()
        relative=name.decode("utf-8")
        parts=relative.split("/")
        require(kind=="blob" and mode in ("100644","100755"),"SOURCE_TYPE")
        require(all(p and p not in (".","..") and not os.path.isreserved(p)
                    and "\\" not in p and ":" not in p for p in parts),"SOURCE_PATH")
        require(relative.casefold() not in seen,"SOURCE_COLLISION")
        seen.add(relative.casefold())
        entries.append((relative,blob))
    require(len(entries)==50 and all(p in {name for name,_ in entries} for p in PATHS[1:]),"SOURCE_INVENTORY")
    parent=Path(os.environ["LOCALAPPDATA"])
    require(parent.is_absolute() and parent.resolve(strict=True)==parent,"LOCAL_WORK_PATH")
    work=parent/("BS-Skye-OP7-R3-"+uuid.uuid4().hex)
    work.mkdir(mode=0o700,exist_ok=False)
    code=work/"code"
    code.mkdir(mode=0o700)
    for relative,blob in entries:
        raw=git_bytes("cat-file","blob",blob)
        target=code.joinpath(*relative.split("/"))
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
        saved=target.read_bytes()
        require(hashlib.sha1(f"blob {len(saved)}\0".encode("ascii")+saved).hexdigest()==blob,
                "SOURCE_INTEGRITY_FAIL "+relative)
    require({p.relative_to(code).as_posix() for p in code.rglob("*") if p.is_file()}
            =={name for name,_ in entries},"SOURCE_INVENTORY_MISMATCH")
    print("SOURCE_INTEGRITY PASS",flush=True)
    print("VERIFIED_FILES",len(entries),flush=True)
    env=os.environ.copy()
    env["PYTHONPATH"]=str(code/"src")
    env["PYTHONDONTWRITEBYTECODE"]="1"
    env["PYTHONNOUSERSITE"]="1"
    def run(*args):
        subprocess.run([sys.executable,"-B",*args],cwd=code,env=env,check=True)
    print("=== SEGURANCA DE PUBLICACAO ===",flush=True)
    run("-m","unittest","discover","-s",str(code/"tests"),"-p","test_publication_windows.py","-v")
    print("=== RECUPERACAO INTEGRADA ===",flush=True)
    run(str(code/"scripts"/"gate-op7.py"),"--output-dir",str(work/"evidence"))
    print("OP7_PRIVATE_WINDOWS_GATE PASS",flush=True)
    print("OP3_PRESERVED",flush=True)
    print("GENERATION BLOCKED",flush=True)


if __name__=="__main__":
    main()
