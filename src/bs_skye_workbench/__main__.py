import argparse
from pathlib import Path
import sqlite3
import tempfile

from .config import Settings


def _probe_windows(repository_root: Path) -> None:
    from .domain.contracts import Environment, LoadContext, LoadMode
    from .operational import ExecutionState
    from .persistence.storage import _open_candidate
    from .timekeeping import format_utc
    from .windows import WindowsApi

    WindowsApi().actor()  # Recusar outros sistemas antes de criar a área sintética.
    with tempfile.TemporaryDirectory(prefix="bs-skye-probe-") as tmp:
        data = Path(tmp).resolve() / "synthetic"
        with _open_candidate(data, repository_root=repository_root, app_version="O1-L01-probe") as service:
            load = service.create_load(LoadContext(LoadMode.CATALOG, Environment.DEV))
            execution = service.start_execution(load, "SYNTHETIC_PROBE")
            service.finish_execution(execution, state=ExecutionState.SUCCEEDED)
        if format_utc("2026-12-04T12:00:00Z") != "04/12/2026 09:00:00":
            raise RuntimeError("Fuso operacional inválido.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BS Skye Artifact Workbench")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Verificar configuração inicial")
    check.add_argument("--data-dir", type=Path, required=True, help="Diretório absoluto de dados, fora do repositório")
    commands.add_parser("probe-windows", help="Executar prova sintética local; não recebe dados do usuário")
    web = commands.add_parser("workbench-preview", help="Central HTML local, exclusivamente sintética")
    web.add_argument("--workspace", type=Path, required=True)
    web.add_argument("--ui",choices=("legacy","v2"),default="legacy",help="Interface opcional; padrão legado")
    gate = commands.add_parser("gate-o1", help="Gerar fixtures e executar prova integrada sintética")
    gate.add_argument("--workspace", type=Path, required=True, help="Novo diretório temporário, fora do repositório")
    gate2 = commands.add_parser("gate-o2", help="Prova macro de análise estática, somente sintética")
    gate2.add_argument("--workspace", type=Path, required=True)
    ds2 = commands.add_parser("gate-ds2", help="Aceite macro sintético de volume, staging HTTP e lotes")
    ds2.add_argument("--workspace", type=Path, required=True)
    op1=commands.add_parser("gate-op1",help="Aceite sintético OP1, sem dados do usuário")
    op1.add_argument("--workspace",type=Path,required=True)
    op1.add_argument("--manual-ui",action="store_true")
    analysis=commands.add_parser("workbench-analysis",help="Análise local Windows, sem geração SQL")
    analysis.add_argument("--workspace",type=Path,help="Diretório dedicado; padrão LOCALAPPDATA/BS-Skye-Workbench-Data")
    analysis.add_argument("--verify-only",action="store_true",help="Inicializar/verificar armazenamento exclusivo, sem ingestão nem navegador")
    analysis.add_argument("--ui",choices=("legacy","v2"),default="legacy",help="Interface opcional; padrão legado")
    args = parser.parse_args(argv)
    repository_root = Path(__file__).resolve().parents[2]
    if args.command == "workbench-analysis":
        import json
        try:
            from .analysis_entry import run
            result=run(args.workspace,repository_root,verify_only=args.verify_only,ui=args.ui)
            if result is not None:
                print(json.dumps(result,ensure_ascii=True),flush=True)
        except (ValueError,OSError,RuntimeError,ImportError,sqlite3.Error) as exc:
            parser.exit(2,"Análise local indisponível ("+type(exc).__name__+"). Confira caminho dedicado, permissões e sessão exclusiva.\n")
        return 0
    if args.command == "gate-op1":
        import json
        import re
        try:
            from .gate_op1 import run
            print(json.dumps(run(args.workspace,repository_root),ensure_ascii=True),flush=True)
            if args.manual_ui:
                from .web_local import _launch_analysis_candidate
                print("Use exclusivamente as fixtures sintéticas em:",args.workspace/"inputs",flush=True)
                _launch_analysis_candidate(args.workspace/"analysis",repository_root)
        except Exception as exc:
            code=str(exc)
            safe=code if re.fullmatch(r"(?:OP1|DS2|O2)_[A-Z0-9_]{1,80}",code) else type(exc).__name__
            parser.exit(2,"Gate OP1 falhou: "+safe+". Preserve diagnóstico local.\n")
        return 0
    if args.command == "gate-ds2":
        import json
        import re
        try:
            from .gate_ds2 import run
            print(json.dumps(run(args.workspace,repository_root),ensure_ascii=True))
        except Exception as exc:
            code=str(exc)
            safe=code if re.fullmatch(r"(?:DS2|O2)_[A-Z0-9_]{1,80}",code) else type(exc).__name__
            parser.exit(2,"Gate DS2 falhou: "+safe+". Preserve diagnóstico local.\n")
        return 0
    if args.command == "gate-o2":
        import json
        import re
        try:
            from .gate_o2 import run
            print(json.dumps(run(args.workspace,repository_root),ensure_ascii=True))
        except Exception as exc:
            code=str(exc)
            safe=code if re.fullmatch(r"O2_[A-Z0-9_]{1,80}",code) else type(exc).__name__
            parser.exit(2,"Gate O2 falhou: "+safe+". Preserve diagnóstico local.\n")
        return 0
    if args.command == "workbench-preview":
        try:
            from .web_local import launch
            launch(args.workspace,repository_root,ui=args.ui)
        except (ValueError,OSError,RuntimeError,ImportError,sqlite3.Error):
            parser.exit(2,"Central local indisponível ou workspace inválido.\n")
        return 0
    if args.command == "gate-o1":
        import json
        try:
            from .gate_o1 import run
            print(json.dumps(run(args.workspace,repository_root),ensure_ascii=True))
        except (ValueError,OSError,RuntimeError,ImportError,sqlite3.Error) as exc:
            parser.exit(2,"Gate macro O1 falhou ("+type(exc).__name__+"). Preserve o diagnóstico local.\n")
        return 0
    if args.command == "probe-windows":
        try:
            _probe_windows(repository_root)
        except (ValueError, OSError, RuntimeError, sqlite3.Error):
            parser.exit(2, "Prova sintética Windows não passou; executar testes direcionados para diagnóstico local.\n")
        print("Prova sintética Windows PASS. Nenhum dado operacional real foi aberto.")
        return 0
    try:
        Settings.from_path(args.data_dir, repository_root=repository_root)
    except (ValueError, OSError, RuntimeError):
        parser.exit(2, "Configuração inválida. Selecione um diretório absoluto, externo ao repositório e sem conflito com arquivos existentes.\n")
    print("Configuração de caminho válida. Nenhum dado criado ou importado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
