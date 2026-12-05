"""Conservative local capacity limits for the OP1 candidate; no auto-purge."""
import shutil

MAX_DB_BYTES=8*1024**3
MIN_FREE_BYTES=1024**3


def require_space(path):
    if shutil.disk_usage(path).free<MIN_FREE_BYTES:
        raise ValueError("Espaço livre insuficiente para nova importação.")


def limit_database(db):
    size=db.execute("PRAGMA page_size").fetchone()[0]
    count=db.execute("PRAGMA page_count").fetchone()[0]
    maximum=MAX_DB_BYTES//size
    if count>=maximum:
        raise ValueError("Limite de capacidade do catálogo atingido.")
    if db.execute(f"PRAGMA max_page_count={maximum}").fetchone()[0]!=maximum:
        raise ValueError("Limite de capacidade não aplicado.")
