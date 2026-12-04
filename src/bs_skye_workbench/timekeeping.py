"""Tempo operacional em UTC; apresentação offline com TZif IANA incorporado."""
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@lru_cache(maxsize=1)
def sao_paulo_zone() -> ZoneInfo:
    path = Path(__file__).with_name("tzdata") / "sao_paulo.tzif"
    with path.open("rb") as stream:
        return ZoneInfo.from_file(stream, key="America/Sao_Paulo")


def format_utc(value: str) -> str:
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() != timedelta(0):
        raise ValueError("Informe uma data com fuso UTC explícito.")
    return instant.astimezone(sao_paulo_zone()).strftime("%d/%m/%Y %H:%M:%S")
