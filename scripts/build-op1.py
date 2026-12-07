"""Reproducible Windows analysis or synthetic acceptance package; no network/install."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

RUNTIME_SHA256="90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907"
RUNTIME_VERSION="3.13.14"
RUNTIME_SOURCE="https://www.python.org/downloads/release/python-31314/"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_archive(raw):
    result={}
    folded=set()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for item in archive.infolist():
            if item.is_dir():
                continue
            name=item.filename
            path=PurePosixPath(name)
            if (path.is_absolute() or ".." in path.parts or str(path)!=name or
                    any(c in name for c in "\\:\x00") or name.casefold() in folded or
                    (item.external_attr>>16)&0o170000==0o120000):
                raise ValueError("Archive contains unsafe member.")
            folded.add(name.casefold())
            result[name]=archive.read(item)
    return result


def package(repository,commit,runtime,output,*,analysis=False,human_lab=False):
    if human_lab and not analysis:
        raise ValueError("Human lab requires analysis candidate.")
    if re.fullmatch(r"[0-9a-f]{40}",commit) is None:
        raise ValueError("Expected full commit SHA.")
    repository=repository.resolve(strict=True)
    output=output.resolve()
    if output.is_relative_to(repository) or output.suffix.lower()!=".zip":
        raise ValueError("Use a new ZIP outside the repository.")
    head=subprocess.check_output(["git","-C",str(repository),"rev-parse","HEAD"],text=True).strip()
    if head!=commit:
        raise ValueError("Unexpected repository HEAD.")
    with runtime.open("rb") as stream:
        raw=stream.read(20*1024**2+1)
    if digest(raw)!=RUNTIME_SHA256:
        raise ValueError("Official embedded runtime hash mismatch.")
    embedded=read_archive(raw)
    if not {"python.exe","python313.dll","python313.zip","python313._pth","LICENSE.txt"}<=set(embedded):
        raise ValueError("Unexpected runtime layout.")
    # Retain isolation; no import site and no global Python/registry/PATH dependencies.
    embedded["python313._pth"]=b"python313.zip\r\n.\r\n..\\src\r\n"
    source=subprocess.check_output(["git","-C",str(repository),"archive","--format=zip",commit,
                                    "src/bs_skye_workbench","docs","README.md"])
    files=read_archive(source)
    if not {"src/bs_skye_workbench/__main__.py","src/bs_skye_workbench/tzdata/sao_paulo.tzif"}<=set(files):
        raise ValueError("Missing application files.")
    files.update({"runtime/"+name:raw for name,raw in embedded.items()})
    files["ACEITE-OP1.cmd"]=(
        '@echo off\r\nsetlocal\r\n'
        'if "%~1"=="" (echo Informe um novo diretorio sintetico absoluto.& exit /b 2)\r\n'
        '"%~dp0runtime\\python.exe" -B -m bs_skye_workbench gate-op1 --workspace "%~1" --manual-ui\r\n'
        'exit /b %errorlevel%\r\n').encode("ascii")
    if analysis:
        del files["ACEITE-OP1.cmd"]
        files["INICIAR.cmd"]=(
            '@echo off\r\nsetlocal\r\n'
            '"%~dp0runtime\\python.exe" -B -m bs_skye_workbench workbench-analysis\r\n'
            'if errorlevel 1 (echo A sessao nao foi iniciada. Confira a mensagem acima.& pause & exit /b 2)\r\n'
            'exit /b 0\r\n').encode("ascii")
        files["INICIAR-UI-V2.cmd"]=(
            '@echo off\r\nsetlocal\r\n'
            '"%~dp0runtime\\python.exe" -B -m bs_skye_workbench workbench-analysis --ui v2\r\n'
            'if errorlevel 1 (echo A sessao nao foi iniciada. Confira a mensagem acima.& pause & exit /b 2)\r\n'
            'exit /b 0\r\n').encode("ascii")
    if human_lab:
        lab_source=subprocess.check_output(["git","-C",str(repository),"archive","--format=zip",commit,
                                            "scripts/gate-op6.py","scripts/corporate-lab.py"])
        for name,payload in read_archive(lab_source).items():
            files["lab/"+PurePosixPath(name).name]=payload
        files["TESTAR-GERACAO-SINTETICA.cmd"]=(
            '@echo off\r\nsetlocal\r\n'
            '"%~dp0runtime\\python.exe" -B "%~dp0lab\\corporate-lab.py"\r\n'
            'set "RC=%errorlevel%"\r\npause\r\nexit /b %RC%\r\n').encode("ascii")
    manifest={"kind":"BS_SKYE_OP1_LOCAL_ANALYSIS" if analysis else "BS_SKYE_OP1_SYNTHETIC_CANDIDATE","commit":commit,
              "runtime":{"version":RUNTIME_VERSION,"architecture":"amd64","source":RUNTIME_SOURCE,"sha256":RUNTIME_SHA256},
              "files":{name:digest(payload) for name,payload in sorted(files.items())}}
    files["manifest.json"]=(json.dumps(manifest,ensure_ascii=True,sort_keys=True,indent=2)+"\n").encode("ascii")
    created=False
    try:
        with output.open("xb") as stream:
            created=True
            with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_STORED) as archive:
                for name,payload in sorted(files.items()):
                    item=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
                    item.create_system=0
                    item.external_attr=0x20
                    archive.writestr(item,payload)
    except BaseException:
        if created:
            output.unlink()
        raise
    with output.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--runtime",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--analysis",action="store_true",help="Build explicit local analysis launcher")
    parser.add_argument("--human-lab",action="store_true",help="Include separate fixed-fixture human test launcher")
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    print("OP1_PACKAGE_SHA256",package(root,args.commit,args.runtime,args.output,analysis=args.analysis,human_lab=args.human_lab))


if __name__=="__main__":
    main()
