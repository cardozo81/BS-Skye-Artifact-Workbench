import argparse
from pathlib import Path

from .config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BS Skye Artifact Workbench")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Verificar configuração inicial")
    check.add_argument("--data-dir", type=Path, required=True, help="Diretório absoluto de dados, fora do repositório")
    args = parser.parse_args(argv)
    try:
        Settings.from_path(args.data_dir, repository_root=Path(__file__).resolve().parents[2])
    except (ValueError, OSError, RuntimeError):
        parser.exit(2, "Configuração inválida. Selecione um diretório absoluto, externo ao repositório e sem conflito com arquivos existentes.\n")
    print("Configuração de caminho válida. Nenhum dado criado ou importado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
