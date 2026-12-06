"""Replay retained source evidence, without SQL execution, edits or authorization."""
from collections import Counter
import io


def _bounds(span):
    return (span.start, span.end) if span is not None else (None, None)


def _block_record(block, ordinal):
    return (ordinal, *_bounds(block.marker), *_bounds(block.statement), block.state,
            block.code, block.root_observed, block.attribute_observed, block.value_state,
            *_bounds(block.value_field), *_bounds(block.guard))


def _observed_record(observed):
    if observed is None:
        return None
    return (observed.brick_uuid, observed.header_text_id, observed.header_brick,
            observed.sql_text_id, int(observed.generator_is_uuid), *_bounds(observed.generator),
            *_bounds(observed.comment), observed.value_form)


def _contained(inner, outer):
    return outer.start <= inner.start < inner.end <= outer.end


def _valid_spans(raw, encoding, block):
    if not 0 <= block.marker.start < block.marker.end <= block.statement.start < block.statement.end <= len(raw):
        return False
    spans = (*block.projections, block.value_field, block.guard)
    if any(s is not None and not _contained(s, block.statement) for s in spans):
        return False
    if len(block.columns) != len(block.projections):
        return False
    ev = block.observed
    if ev is None:
        return True
    if (encoding not in ("ascii", "utf-8", "utf-16-le", "utf-16-be")
            or ev.comment.start != block.marker.start or ev.comment.end > len(raw)
            or not _contained(block.statement, ev.comment) or not _contained(ev.generator, block.statement)
            or block.value_field is None or block.guard is None):
        return False
    start, end = "/*".encode(encoding), "*/".encode(encoding)
    if raw[ev.comment.start:ev.comment.start + len(start)] != start or raw[ev.comment.end-len(end):ev.comment.end] != end:
        return False
    if ev.value_form == "EMPTY_LITERAL":
        return raw[block.value_field.start:block.value_field.end] == "''".encode(encoding)
    return True


def compare_source_records(db, item_id, raw, analysis, *, check_cancel=lambda: None):
    """Compare complete recorded parser facts, excluding mutable semantic decisions."""
    expected_state = "UNSUPPORTED" if analysis.state == "UNSUPPORTED" or any(
        b.state == "UNSUPPORTED" for b in analysis.blocks) else "INDETERMINATE"
    expected_code = "SQL_BLOCK_UNSUPPORTED" if expected_state == "UNSUPPORTED" and analysis.state != "UNSUPPORTED" else analysis.code
    if db.execute("SELECT encoding,state,code FROM sql_items WHERE id=?", (item_id,)).fetchone() != (
            analysis.encoding, expected_state, expected_code):
        return "SCRIPT_RECORD_MISMATCH"
    rows = db.execute("""SELECT id,ordinal,marker_start,marker_end,statement_start,statement_end,state,code,
        root_observed,attribute_observed,value_state,value_start,value_end,guard_start,guard_end
        FROM sql_blocks WHERE item_id=? ORDER BY ordinal LIMIT ?""", (item_id, len(analysis.blocks)+1)).fetchall()
    if len(rows) != len(analysis.blocks):
        return "BLOCK_COUNT_MISMATCH"
    previous_end = 0
    for ordinal, (row, block) in enumerate(zip(rows, analysis.blocks), 1):
        check_cancel()
        if not _valid_spans(raw, analysis.encoding, block) or block.marker.start < previous_end:
            return "SOURCE_SPAN_INVALID"
        previous_end = block.observed.comment.end if block.observed else block.statement.end
        if row[1:] != _block_record(block, ordinal):
            return "BLOCK_RECORD_MISMATCH"
        projections = db.execute("""SELECT ordinal,column_name,start_byte,end_byte FROM sql_projections
            WHERE block_id=? ORDER BY ordinal LIMIT ?""", (row[0], len(block.projections)+1)).fetchall()
        if projections != [(i, name, *_bounds(span)) for i, (name, span) in enumerate(zip(block.columns, block.projections), 1)]:
            return "PROJECTION_RECORD_MISMATCH"
        observed = db.execute("""SELECT brick_uuid,header_text_id,header_brick,sql_text_id,generator_is_uuid,
            generator_start,generator_end,comment_start,comment_end,value_form
            FROM sql_observed_evidence WHERE block_id=?""", (row[0],)).fetchone()
        if observed != _observed_record(block.observed):
            return "ROLE_RECORD_MISMATCH"
    if expected_state == "UNSUPPORTED":
        return "REPLAY_MATCH_UNSUPPORTED"
    if not analysis.blocks or any(b.observed is None for b in analysis.blocks):
        return "REPLAY_MATCH_LIMITED"
    return "REPLAY_MATCH_OBSERVED"


def verify_review_sources(service, load, *, check_cancel=lambda: None, progress=lambda done, total: None):
    """Verify the whole ordered review from retained bytes, never original paths.

    Caller supplies the existing CorrelationService and holds the workspace lock.
    A read transaction is owned here only when the caller has none. Results are
    transient; matching parser records do not establish semantic coverage or codec.
    """
    from .correlation import RetainedScript, retained_inventory, retained_available
    from .config import IngestLimits
    from .sql_static import SqlUnsupported, analyze_sql
    db = service.db
    owns_transaction = not db.in_transaction
    if owns_transaction:
        db.execute("BEGIN")
    try:
        check_cancel()
        _, rows = retained_inventory(db, load)
        check_cancel()
        if not 1 <= len(rows) <= IngestLimits().max_files:
            return {"inventory": "INVALID", "scripts": [], "counts": {}, "all_records_match": False,
                    "all_observed_records_match": False, "coverage": "INDETERMINATE", "generation": "BLOCKED"}
        progress(0, len(rows))
        occurrences = Counter(r[3] for r in rows if r[3] is not None)
        results = []
        for ordinal, row in enumerate(rows, 1):
            check_cancel()
            item, name, _, artifact, digest, size = row[:6]
            if not retained_available(row):
                state = "SOURCE_UNAVAILABLE"
            elif occurrences[artifact] != 1:
                state = "DUPLICATE_OCCURRENCE"
            else:
                try:
                    raw = service._retained_bytes(RetainedScript(artifact, name, row[8], digest, size))
                    parsed = analyze_sql(io.BytesIO(raw), check_cancel=check_cancel)
                except SqlUnsupported:
                    state = "SOURCE_INTEGRITY_OR_PARSE_FAILED"
                else:
                    state = compare_source_records(db, item, raw, parsed, check_cancel=check_cancel)
            check_cancel()
            results.append((item, state))
            progress(ordinal, len(rows))
        check_cancel()
        return {"inventory": "OBSERVED", "scripts": results,
                "counts": dict(sorted(Counter(state for _, state in results).items())),
                "all_records_match": all(state.startswith("REPLAY_MATCH_") for _, state in results),
                "all_observed_records_match": all(state == "REPLAY_MATCH_OBSERVED" for _, state in results),
                "coverage": "INDETERMINATE", "generation": "BLOCKED"}
    finally:
        if owns_transaction:
            db.rollback()
