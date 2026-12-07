"""Bounded, read-only evidence census. Never qualifies a generation."""
from collections import Counter

from .correlation import retained_inventory, retained_available
from .review_plan import review_scope
from .config import IngestLimits

MAX_OBSERVATIONS = 2000
SQL_STATES = ("INDETERMINATE", "AMBIGUOUS_ROOT_OBSERVED", "ROOT_NOT_OBSERVED",
              "AMBIGUOUS_ATTRIBUTE_OBSERVED", "AMBIGUOUS_SQL_PAIR_OBSERVED",
              "PAIR_OBSERVED_UNCONFIRMED", "ATTRIBUTE_NOT_OBSERVED")
DEFINITION_STATES = ("INDETERMINATE", "AMBIGUOUS_ROOT_OBSERVED",
                     "AMBIGUOUS_SQL_PAIR_OBSERVED", "PAIR_OBSERVED_UNCONFIRMED",
                     "NO_PAIR_OBSERVED_INCOMPLETE_SCOPE")


def bounded_census(fetch, states, expected, *, cap=MAX_OBSERVATIONS):
    """Reuse the existing keyset queries; never return private row fields.

    QUERY_EXHAUSTED means the bounded query reached its end and agrees
    with the recorded population, not completeness of functional coverage.
    """
    counts = Counter()
    after = 0
    seen = 0
    status = "ROW_COUNT_MISMATCH"
    while seen <= cap:
        limit = min(500, cap-seen+1)
        rows = fetch(after=after, limit=limit)
        if len(rows) > limit:
            return {"status": "QUERY_INCONSISTENT", "recorded": expected,
                    "observed": None, "counts": None}
        for row in rows:
            key = row[0]
            if type(key) is not int or key <= after:
                return {"status": "QUERY_INCONSISTENT", "recorded": expected,
                        "observed": None, "counts": None}
            if seen == cap:
                status = "LIMIT_REACHED"
                break
            after = key
            state = row[4]
            counts[state if state in states else "OTHER_OBSERVED_STATE"] += 1
            seen += 1
        else:
            if len(rows) < limit:
                status = "QUERY_EXHAUSTED" if seen == expected else "ROW_COUNT_MISMATCH"
                break
            continue
        break
    return {"status": status, "recorded": expected, "observed": seen,
            "counts": {code: counts[code] for code in (*states, "OTHER_OBSERVED_STATE")}}


def qualification_observations(service, load):
    """Independent of retained SQL replay, plan limits, and browser inputs."""
    db = service.db
    owns = not db.in_transaction
    if owns:
        db.execute("BEGIN")
    try:
        observed = service.summary(load)
        scope = review_scope(db, load)
        _, inventory = retained_inventory(db, load)
        valid_inventory = 1 <= len(inventory) <= IngestLimits().max_files
        source_ids = Counter(row[3] for row in inventory) if valid_inventory else {}
        available = (sum(retained_available(row) and source_ids[row[3]] == 1
                         for row in inventory) if valid_inventory else None)
        expected_definitions = db.execute("""SELECT count(*)
            FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id
            JOIN effective_catalog_items c ON c.id=s.item_id
            WHERE c.load_id=? AND c.state='SUCCEEDED'
              AND e.kind='ProductPolicyAttribute'""", (load,)).fetchone()[0]
        sql = bounded_census(lambda **kw: service.sql_coverage(load, **kw),
                             SQL_STATES, observed["blocks"])
        definitions = bounded_census(lambda **kw: service.definition_coverage(load, **kw),
                                     DEFINITION_STATES, expected_definitions)
        return {"scope": "LOCAL_RECORDED_OBSERVATIONS_ONLY",
                "generation": "BLOCKED", "qualification": "NOT_PROVEN",
                "E07": {"status": "NOT_PROVEN",
                        "recorded_structural_candidates": observed["observed_shape_reviews"].get(
                            "STRUCTURAL_CANDIDATE_REVIEW_REQUIRED", 0),
                        "recorded_pair_observations": observed["observed_pairs"],
                        "confirmed_candidates": 0,
                        "authorized_case": "NOT_PROVEN"},
                "E08": {"status": "INDETERMINATE",
                        "scope_inventory": "OBSERVED" if scope["inventory"] == "OBSERVED" else "INVALID",
                        "definition_attempts": sum(observed["definitions"].values()),
                        "definitions_succeeded": observed["definitions"].get("SUCCEEDED", 0),
                        "sql_attempts": sum(observed["sql"].values()),
                        "retained_inventory": "OBSERVED" if valid_inventory else "INVALID",
                        "retained_metadata_available": available,
                        "retained_bytes_verified": "NOT_CHECKED",
                        "approved_scope": "NOT_PROVEN",
                        "observation_limit_per_direction": MAX_OBSERVATIONS,
                        "sql_to_definition": sql,
                        "definition_to_sql": definitions}}
    finally:
        if owns:
            db.rollback()
