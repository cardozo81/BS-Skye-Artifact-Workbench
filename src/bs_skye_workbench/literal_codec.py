"""Restricted MySQL 8.x text representation; NOT a target storage guarantee."""
from dataclasses import dataclass
import unicodedata

MAX_CHARS = 4096
ENCODINGS = frozenset(("ascii", "utf-8", "utf-16-le", "utf-16-be"))


class LiteralError(ValueError):
    """Sanitized reason only."""


@dataclass(frozen=True, slots=True)
class Literal:
    sql: str
    form: str
    alerts: tuple[str, ...]


def whitespace_alerts(value):
    if not value:
        return ()
    flags = []
    if value.isspace():
        flags.append("WHITESPACE_ONLY")
    if value[0].isspace():
        flags.append("LEADING_WHITESPACE")
    if value[-1].isspace():
        flags.append("TRAILING_WHITESPACE")
    if any(unicodedata.category(c) in ("Cc", "Cf") for c in value):
        flags.append("CONTROL_OR_FORMAT")
    return tuple(flags)


def represent(value):
    """Preserve Unicode code points. Use ASCII SQL spelling in both modes.

    Hex with explicit utf8mb4 introducer is a candidate SQL expression,
    not a guarantee about a vendor importer, connection or physical column.
    No coercion, normalization, trimming or execution.
    """
    if type(value) is not str or not value:
        raise LiteralError("LITERAL_EMPTY_OR_INVALID")
    if len(value) > MAX_CHARS:
        raise LiteralError("LITERAL_PREVIEW_LIMIT")
    if "\x00" in value:
        raise LiteralError("LITERAL_NUL")
    try:
        encoded = value.encode("utf-8", "strict")
    except UnicodeError:
        raise LiteralError("LITERAL_UNICODE_INVALID") from None
    if (all(" " <= c <= "~" for c in value) and "\\" not in value
            and "/*" not in value and "*/" not in value):
        sql = "'" + value.replace("'", "''") + "'"
        form = "QUOTED_ASCII"
    else:
        sql = "_utf8mb4 X'" + encoded.hex().upper() + "'"
        form = "UTF8MB4_HEX"
    literal = Literal(sql, form, whitespace_alerts(value))
    if decode_representation(literal) != value:
        raise LiteralError("LITERAL_ROUNDTRIP")
    return literal


def decode_representation(literal):
    """Inverse of precisely our two emitted forms, not a general SQL parser."""
    import re
    if literal.form == "QUOTED_ASCII" and re.fullmatch(r"'(?:[^'\\\r\n]|'')*'", literal.sql):
        return literal.sql[1:-1].replace("''", "'")
    if literal.form == "UTF8MB4_HEX" and re.fullmatch(r"_utf8mb4 X'(?:[0-9A-F]{2})+'", literal.sql):
        return bytes.fromhex(literal.sql[11:-1]).decode("utf-8", "strict")
    raise LiteralError("LITERAL_FORM_INVALID")
