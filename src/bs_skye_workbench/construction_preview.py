"""Transient, unapproved construction simulation. Never writes/exports SQL."""
from collections import Counter
import io

from .byte_verification import ByteEdit, IntegrityError, verify_byte_changes
from .correlation import (RetainedScript, retained_inventory, retained_available,
                          _review_observed)
from .functional_review import classify_literal, source_lines
from .literal_codec import ENCODINGS, MAX_CHARS, LiteralError, represent, whitespace_alerts
from .lots import SelectionError
from .config import IngestLimits
from .source_preflight import compare_source_records
from .sql_static import SqlLimits, SqlUnsupported, analyze_sql, _decode

MAX_PREVIEW_BLOCKS = 128
MAX_BATCH_BYTES = 32 * 1024**2
MAX_BATCH_BLOCKS = 1024
CANDIDATE = "STRUCTURAL_CANDIDATE_REVIEW_REQUIRED"
DIVERGENCE = "REVIEW_RECORD_DIVERGENCE"


def read_direct_default(db, node):
    """Read whole bounded value; never construct from a truncated prefix."""
    if node is None:
        raise LiteralError("DEFAULT_NODE_UNAVAILABLE")
    parts = []
    remaining = MAX_CHARS
    for piece, size, nul in db.execute(
            "SELECT substr(value,1,?), length(value), instr(value,char(0)) "
            "FROM xml_text WHERE node_id=? ORDER BY seq", (MAX_CHARS + 1, node)):
        if type(piece) is not str or type(size) is not int or nul:
            raise LiteralError("DEFAULT_TEXT_INVALID")
        if size > remaining or len(piece) != size:
            raise LiteralError("LITERAL_PREVIEW_LIMIT")
        parts.append(piece)
        remaining -= size
    value = "".join(parts)
    if not value:
        raise LiteralError("DEFAULT_NOT_RESOLVED_NONEMPTY")
    return value


def block_edits(raw, encoding, block, literal):
    """Three replacements only, in source order, using fresh parser spans."""
    ev = block.observed
    v = block.value_field
    if (encoding not in ENCODINGS or ev is None or v is None
            or ev.value_form != "EMPTY_LITERAL" or not ev.generator_is_uuid):
        raise IntegrityError("PREVIEW_BLOCK_UNSUPPORTED")
    opening, closing, empty = (s.encode(encoding) for s in ("/*", "*/", "''"))
    start, end = ev.comment.start, ev.comment.end
    if not 0 <= start < start + len(opening) <= v.start < v.end <= end - len(closing) < end <= len(raw):
        raise IntegrityError("PREVIEW_SPAN_INVALID")
    edits = (ByteEdit(start, start+len(opening), opening, b""),
             ByteEdit(v.start, v.end, empty, literal.sql.encode(encoding)),
             ByteEdit(end-len(closing), end, closing, b""))
    if any(raw[e.start:e.end] != e.before for e in edits):
        raise IntegrityError("PREVIEW_SOURCE_MISMATCH")
    return edits


def apply_preview(raw, edits):
    """Construct in memory; independent verifier checks all unchanged ranges."""
    parts = []
    offset = 0
    for edit in edits:
        if not offset <= edit.start < edit.end <= len(raw):
            raise IntegrityError("PREVIEW_EDIT_ORDER")
        parts.extend((raw[offset:edit.start], edit.after))
        offset = edit.end
    parts.append(raw[offset:])
    revised = b"".join(parts)
    verify_byte_changes(raw, revised, edits)
    if len(revised) > SqlLimits().max_bytes:
        raise IntegrityError("PREVIEW_RESULT_LIMIT")
    return revised


def simulate_script(service, load, item, *, inventory=None, capture=None):
    """Read-only simulation of structural candidates, not a qualified plan."""
    db = service.db
    result = {"status": "UNAVAILABLE", "generation": "BLOCKED",
              "coverage": "INDETERMINATE", "blocks": [], "totals": None}
    rows = retained_inventory(db, load)[1] if inventory is None else inventory
    if not 1 <= len(rows) <= IngestLimits().max_files:
        return result, None, None
    selected = next((r for r in rows if r[0] == item), None)
    if selected is None:
        raise SelectionError("Script fora da revisão.")
    result["name"] = selected[1]
    if not retained_available(selected) or sum(r[3] == selected[3] for r in rows) != 1:
        return result, None, None
    try:
        raw = service._retained_bytes(RetainedScript(selected[3], selected[1], selected[8], selected[4], selected[5]))
        parsed = analyze_sql(io.BytesIO(raw))
        replay = compare_source_records(db, item, raw, parsed)
        if replay == "REPLAY_MATCH_LIMITED" and not parsed.blocks:
            verify_byte_changes(raw, raw, ())
            text, enc, bom = _decode(raw)
            completed = {**result, "status": "SIMULATION_ONLY", "scope": "NO_OBSERVED_BLOCKS", "source_replay": replay,
                    "totals": {"blocks": 0, "simulated": 0, "unchanged": 0, "with_alerts": 0, "alerts": {}},
                    "encoding": enc, "bom": bool(bom), "byte_verification": "PASS"}
            if capture is not None:
                capture(selected[3], raw, raw, (), completed)
            return completed, text, text
        if replay != "REPLAY_MATCH_OBSERVED":
            return {**result, "status": replay}, None, None
        if len(parsed.blocks) > MAX_PREVIEW_BLOCKS:
            return {**result, "status": "PREVIEW_BLOCK_LIMIT"}, None, None
        records = db.execute("""SELECT b.id,b.ordinal,e.review_state
            FROM sql_blocks b JOIN sql_observed_evidence e ON e.block_id=b.id
            WHERE b.item_id=? ORDER BY b.ordinal""", (item,)).fetchall()
        if len(records) != len(parsed.blocks):
            return {**result, "status": "PREVIEW_RECORD_MISMATCH"}, None, None
        lines = source_lines(raw, parsed.encoding, parsed.blocks)
        edits = []
        report = []
        for (bid, ordinal, recorded), block in zip(records, parsed.blocks):
            row = {"ordinal": ordinal, "block": bid, "state": "UNCHANGED",
                   "reason": recorded, "alerts": [], "form": None,
                   "line": lines[block.marker.start], "value_line": lines.get(block.value_field.start),
                   "alert_origin": None}
            if block.observed.value_form == "NONEMPTY_LITERAL":
                literal_text = raw[block.value_field.start:block.value_field.end].decode(parsed.encoding, "strict")
                value = literal_text[1:-1].replace("''", "'")
                row["alerts"] = list(whitespace_alerts(value))
                if row["alerts"]:
                    row["alert_origin"] = "ORIGINAL_SQL"
            details = {}
            fresh = _review_observed(db, load, block, details)
            # Match the post-ingestion duplicate rule before comparing all
            # recorded reasons, including absent defaults and protected values.
            if fresh == CANDIDATE:
                duplicate = db.execute("""SELECT 1 FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                    WHERE i.load_id=? AND b.root_observed=? AND b.attribute_observed=?
                    AND b.id<>? LIMIT 1""", (load, block.root_observed, block.attribute_observed, bid)).fetchone()
                if duplicate:
                    fresh = "AMBIGUOUS_SQL_PAIR_OBSERVED"
            if recorded != fresh:
                # Preserve instead of promoting stale historical decisions.
                row["reason"] = DIVERGENCE
            elif fresh == CANDIDATE:
                try:
                    value = read_direct_default(db, details.get("default_node"))
                    row["alerts"] = list(whitespace_alerts(value))
                    if row["alerts"]:
                        row["alert_origin"] = "DEFAULT"
                    info = classify_literal(value)
                    if info["kind"] == "FUNCTION" or value.strip().startswith(("%{{", "%{", "%(", "(")):
                        row["reason"] = "POSSIBLE_SKYE_EXPRESSION"
                    else:
                        literal = represent(value)
                        edits.extend(block_edits(raw, parsed.encoding, block, literal))
                        row.update(state="SIMULATED", reason="STRUCTURAL_ONLY",
                                   form=literal.form, lexical_review=info["review"])
                except LiteralError as exc:
                    row["reason"] = str(exc)
            report.append(row)
        revised = apply_preview(raw, tuple(edits))
        # Replay the restricted lexer after edits. The parser does not prove
        # semantics of active statements; the byte verifier proves their origin.
        revised_analysis = analyze_sql(io.BytesIO(revised))
        if (revised_analysis.state == "UNSUPPORTED"
                or len(revised_analysis.blocks) != sum(r["state"] != "SIMULATED" for r in report)):
            raise IntegrityError("PREVIEW_RESULT_REPLAY")
        # The representations never introduce physical newlines; delimiters
        # removed are exactly two ASCII characters each, including UTF-16.
        original_text, enc, bom = _decode(raw)
        revised_text, enc2, bom2 = _decode(revised)
        if enc != enc2 or bom != bom2 or original_text.count("\r") != revised_text.count("\r") or original_text.count("\n") != revised_text.count("\n"):
            raise IntegrityError("PREVIEW_LINE_MAPPING")
        counts = Counter(flag for row in report for flag in row["alerts"])
        totals = {"blocks": len(report), "simulated": sum(r["state"] == "SIMULATED" for r in report),
                  "unchanged": sum(r["state"] != "SIMULATED" for r in report),
                  "with_alerts": sum(bool(r["alerts"]) for r in report),
                  "alerts": dict(counts)}
        completed = {**result, "status": "SIMULATION_ONLY", "blocks": report,
                     "totals": totals, "source_replay": replay, "encoding": enc, "bom": bool(bom),
                     "byte_verification": "PASS"}
        if capture is not None:
            capture(selected[3], raw, revised, tuple(edits), completed)
        return completed, original_text, revised_text
    except (SqlUnsupported, IntegrityError, UnicodeError):
        return {**result, "status": "PREVIEW_INTEGRITY_OR_ENCODING_FAILED"}, None, None


def preview_view(service, load, item, *, side="result", page=0, line=None):
    """Use existing viewer paging, without exposing a file/download endpoint."""
    from .sql_viewer import _window, _display, _line_count
    if (side not in ("original", "result") or type(page) is not int or not 0 <= page <= SqlLimits().max_bytes
            or (line is not None and (type(line) is not int or not 1 <= line <= SqlLimits().max_bytes+1))):
        raise SelectionError("Seleção de prévia inválida.")
    db = service.db
    owns = not db.in_transaction
    if owns:
        db.execute("BEGIN")
    try:
        result, original, revised = simulate_script(service, load, item)
        result.update(item=item, side=side)
        if original is None:
            return result
        text = original if side == "original" else revised
        number, start, end, physical = _window(text, page, line)
        result.update(page=number, has_next=end < len(text), line_count=_line_count(text)+1,
                      lines=_display(text, [(0, len(text), "plain")], start, end, physical),
                      target_line=line)
        return result
    finally:
        if owns:
            db.rollback()


def preview_batch(service, load, *, capture=None):
    """Inventory-wide transient summary; never claim coverage or qualification."""
    db = service.db
    owns = not db.in_transaction
    if owns:
        db.execute("BEGIN")
    try:
        _, rows = retained_inventory(db, load)
        result = {"status": "BATCH_LIMIT_OR_EMPTY", "generation": "BLOCKED",
                  "coverage": "INDETERMINATE", "scripts": [], "totals": None}
        if not 1 <= len(rows) <= IngestLimits().max_files:
            return result
        if sum(r[5] for r in rows if type(r[5]) is int and r[5] > 0) > MAX_BATCH_BYTES:
            return result
        total_blocks = db.execute("SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id WHERE i.load_id=?", (load,)).fetchone()[0]
        if total_blocks > MAX_BATCH_BLOCKS:
            return result
        totals = Counter()
        alerts = Counter()
        scripts = []
        for order, row in enumerate(rows, 1):
            report, _, _ = simulate_script(service, load, row[0], inventory=rows, capture=capture)
            info = report["totals"]
            scripts.append({"order": order, "item": row[0], "name": row[1],
                            "status": report["status"], "totals": info})
            if info is not None:
                totals.update({key: info[key] for key in ("blocks", "simulated", "unchanged", "with_alerts")})
                alerts.update(info["alerts"])
        completed = sum(r["status"] == "SIMULATION_ONLY" for r in scripts)
        return {**result, "status": "BATCH_SIMULATION_ONLY", "scripts": scripts,
                "all_sources_previewed": completed == len(rows),
                "totals": {"scripts": len(rows), "previewed": completed, **{k: totals[k] for k in
                    ("blocks", "simulated", "unchanged", "with_alerts")}, "alerts": dict(alerts)}}
    finally:
        if owns:
            db.rollback()
