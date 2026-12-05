"""Abertura candidata Windows. Não exposta para uso real enquanto O1-L01 estiver em validação."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import sqlite3

from ..config import Settings
from ..operational import OperationalService
from ..timekeeping import utc_now, sao_paulo_zone
from ..windows import WindowsApi, WindowsControlError, local_path
from .schema import APPLICATION_ID, SCHEMA_VERSION, SchemaError, migrate


def _exists(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _private_file(api, path, actor) -> None:
    if _exists(path):
        with api.handle(path, directory=False, security=True) as handle:
            api.require_private(handle, actor)


def _check_database_header(path: Path, *, journal_present: bool) -> None:
    if not _exists(path):
        if journal_present:
            raise SchemaError("Journal sem banco associado.")
        return
    with path.open("rb") as stream:
        header = stream.read(100)
    if not header and not journal_present:
        return  # Base vazia em diretório privado; nenhuma identidade anterior.
    if (len(header) != 100 or header[:16] != b"SQLite format 3\0"
            or header[18:20] != b"\x01\x01"
            or int.from_bytes(header[68:72], "big") != APPLICATION_ID
            or not 1 <= int.from_bytes(header[60:64], "big") <= SCHEMA_VERSION):
        raise SchemaError("Arquivo de banco estranho, futuro ou com modo de journal não autorizado.")


def _technical_event(api, settings, actor, event: str) -> None:
    # Somente códigos internos fixos; não registrar nomes, caminhos, SQL, XML ou mensagens de exceção.
    if event not in {"SESSION_OPENING", "SESSION_READY", "SESSION_FAILED", "SESSION_CLOSED", "RECOVERY_COMPLETED"}:
        raise ValueError("Evento técnico desconhecido.")
    path = settings.data_dir / settings.LOG_NAME
    backup = path.with_name(path.name + ".1")
    for item in (path, backup):
        _private_file(api, item, actor)
    line = json.dumps({"utc": utc_now(), "event": event}, ensure_ascii=True) + "\n"
    if _exists(path) and path.stat().st_size + len(line) > settings.LOG_MAX_BYTES:
        os.replace(path, backup)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line)


@contextmanager
def _open_candidate(data_dir: Path, *, repository_root: Path, app_version: str, analysis_limits=False):
    """Interno: abertura e recuperação só para prova sintética até aceite do gate Windows.

    Um processo por diretório. DACL privada e pin de ancestrais reduzem risco de substituição
    por terceiros; não é isolamento contra processos do mesmo SID ou administradores.
    """
    if not isinstance(app_version, str) or not app_version.strip():
        raise ValueError("Versão de aplicação obrigatória.")
    raw = local_path(data_dir)
    api = WindowsApi()
    actor = api.actor()
    sao_paulo_zone()  # Falhar antes de tocar dados se o recurso offline estiver ausente.
    api.check_volume(raw.drive)
    path = Path(raw)
    with ExitStack() as stack:
        # Abrir a unidade e cada ancestral existente, sem compartilhar escrita ou exclusão dos diretórios.
        for parent in reversed(path.parents):
            stack.enter_context(api.handle(parent, directory=True))
        if not _exists(path):
            Settings.from_path(path, repository_root=repository_root)
            path.mkdir(mode=0o700)  # Python 3.13 Windows: DACL privada e protegida.
        root = stack.enter_context(api.handle(path, directory=True, security=True))
        api.require_private(root, actor, protected=True)
        settings = Settings.from_path(path, repository_root=repository_root)
        # O caminho resolvido deve ser o mesmo objeto pinado; recusar alias/redirecionamento.
        if settings.data_dir != path:
            raise WindowsControlError("Use o caminho canônico do diretório operacional.")
        allowed_names = {settings.DATABASE_NAME, settings.LOCK_NAME, settings.LOG_NAME, settings.LOG_NAME + ".1",
                         *(settings.DATABASE_NAME + suffix for suffix in ("-journal", "-wal", "-shm"))}
        if any(item.name not in allowed_names for item in path.iterdir()):
            raise WindowsControlError("Selecione um diretório dedicado e sem arquivos estranhos.")
        lock_path = path / settings.LOCK_NAME
        lock = stack.enter_context(api.handle(lock_path, directory=False, security=True, lock=True))
        api.require_private(lock, actor)
        db_path = path / settings.DATABASE_NAME
        journal = db_path.with_name(db_path.name + "-journal")
        for suffix in ("-wal", "-shm"):
            if _exists(db_path.with_name(db_path.name + suffix)):
                raise SchemaError("WAL ou SHM não autorizado; preservar arquivos para diagnóstico.")
        for item in (db_path, journal):
            _private_file(api, item, actor)
        _check_database_header(db_path, journal_present=_exists(journal))
        # Nenhum payload ou detalhe privado no log técnico.
        _technical_event(api, settings, actor, "SESSION_OPENING")
        db = None
        try:
            mode = "rw" if _exists(db_path) else "rwc"
            db = sqlite3.connect(db_path.as_uri() + "?mode=" + mode, uri=True,
                                 timeout=settings.BUSY_TIMEOUT_SECONDS, isolation_level=None)
            _private_file(api, db_path, actor)
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA recursive_triggers = ON")
            db.execute("PRAGMA temp_store = MEMORY")
            if db.execute("PRAGMA journal_mode").fetchone()[0].lower() != "delete":
                raise SchemaError("Modo de journal não autorizado.")
            db.execute("PRAGMA synchronous = FULL")
            if analysis_limits:
                from ..analysis_capacity import limit_database
                limit_database(db)
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
                raise SchemaError("Integridade SQLite não confirmada.")
            migrate(db)
            service = OperationalService(db, actor=actor.value, app_version=app_version)
            if service._recover_abandoned():
                _technical_event(api, settings, actor, "RECOVERY_COMPLETED")
            _technical_event(api, settings, actor, "SESSION_READY")
            yield service
        except BaseException:
            try:
                _technical_event(api, settings, actor, "SESSION_FAILED")
            except (OSError, WindowsControlError):
                pass  # Preservar a falha principal; pode não haver disco/permissão para registrar log.
            raise
        else:
            _technical_event(api, settings, actor, "SESSION_CLOSED")
        finally:
            if db is not None:
                db.close()
