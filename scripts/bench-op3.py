"""OP3 synthetic comparison. Run each measurement in a fresh Windows process."""
import argparse
import base64
from collections import Counter
from contextlib import nullcontext
import cProfile
import hashlib
import json
from pathlib import Path
import platform
import random
import sqlite3
from time import perf_counter
from unittest.mock import patch
from uuid import UUID
import zipfile

from bs_skye_workbench import ingestion
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import PRODUCT, ROOT, ATTRIBUTE, _peak_working_set, require
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.persistence.storage import _open_candidate
from bs_skye_workbench.sources import Source


def edge_cases():
    # Include all six states in a separate differential case, plus cross-kind
    # collisions, fragmented references and namespace/section exclusions.
    parts = []
    for i, value in enumerate(("", "<Value/>", "<Value>0</Value>", "<Value><x/></Value>",
                               "<Value/><Value/>", None, "<Value> </Value>")):
        uid = str(UUID(int=2000000+i))
        ref = uid[:12]+"<![CDATA["+uid[12:]+"]]>"
        parts.append(f"<ProductPolicyAttribute><DefinitionValueRelation><DefinitionValueUUID>{ref}"
                     "</DefinitionValueUUID></DefinitionValueRelation></ProductPolicyAttribute>")
        if value is not None:
            parts.append(f"<ProductValue><UUID>{uid.upper()}</UUID><p:UUID/>{value}</ProductValue>")
        if i == 6:
            parts.append(f"<Other><UUID>{uid}</UUID></Other>")
        parts.append(f"<History><UUID>{uid}</UUID></History><Comments><UUID>{uid}</UUID></Comments>")
    return "".join(parts).encode()


def generate(folder, units, edges):
    folder.mkdir(mode=0o700)
    rng = random.Random(20261206)
    for i, weight in enumerate((66, 19, 10, 5)):
        n = units * weight // 100
        root = str(UUID(int=100+i))
        with zipfile.ZipFile(folder/f"{i}.zip", "x", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            def member(name):
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.compress_level = 1
                return z.open(info, "w")
            with member("Product.xml") as out:
                out.write(PRODUCT.replace(ROOT.encode(), root.encode()).removesuffix(b"</Product>"))
                out.write(b'<Extra xmlns:p="urn:synthetic">')
                if edges:
                    out.write(edge_cases())
                for j in range(n):
                    uid = str(UUID(int=1000+j*2))
                    target = str(UUID(int=1001+j*2))
                    out.write((f'<ProductPolicyAttribute name="a{j}"><UUID>{uid}</UUID>'
                               f'<DefinitionValueRelation><DefinitionValueUUID>{target}</DefinitionValueUUID>'
                               f'</DefinitionValueRelation></ProductPolicyAttribute><ProductValue><UUID>{target}</UUID>'
                               f'<Value> 0 &amp; false </Value><p:Value>extra</p:Value></ProductValue>').encode())
                out.write(b'</Extra><ProductValue><UUID>bad</UUID></ProductValue>'
                          b'<ProductText><UUID/><UUID/></ProductText><ProductBrick/>'
                          b'<ProductPolicyAttribute/><ProductPolicyAttribute><DefinitionValueRelation>'
                          b'<DefinitionValueUUID/></DefinitionValueRelation></ProductPolicyAttribute>'
                          b'</Product>')
            with member("Editor/History.log") as out:
                out.write(b"<History>")
                for j in range(n*2):
                    out.write(b'<Entry op="x"><Description>'+base64.b64encode(rng.randbytes(146))+
                              b'</Description></Entry>')
                out.write(b"</History>")
            with member("Editor/Comments.xml") as out:
                out.write(b"<Comments>"+b'<Comment Uuid="x"><Content>note</Content></Comment>'*(1+n//50)+b"</Comments>")
        (folder/f"{i}.sql").write_bytes((observed_statement(root, ATTRIBUTE)*5).encode())


def fingerprint(db):
    # Preserve rowid, storage types, nullability, IDs, source bytes and all non-clock columns.
    volatile = {"loads": {"created_utc"}, "executions": {"started_utc", "finished_utc", "duration_ms"},
                "audit_events": {"occurred_utc"}}
    hashes, counts = {}, {}
    for name, in db.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name"):
        fields = [f'"{col}" IS NULL' if col in volatile.get(name, ()) else f'"{col}"'
                  for _, col, *_ in db.execute(f'PRAGMA table_info("{name}")')]
        h = hashlib.sha256()
        count = 0
        for row in db.execute(f'SELECT rowid,{",".join(fields)} FROM "{name}" ORDER BY rowid'):
            h.update(repr(row).encode("utf-8")+b"\n")
            count += 1
        hashes[name], counts[name] = h.hexdigest(), count
    return hashes, counts


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(inputs, workspace, diagnostic):
    require(not workspace.exists(), "NEW_DATABASE_REQUIRED")
    paths = [inputs/f"{i}.{suffix}" for suffix in ("zip", "sql") for i in range(4)]
    sources = [Source(p, p.name, digest(p), p.stat().st_size) for p in paths]
    metrics, trace, plans = [], Counter(), {}
    journal = workspace/"workbench.sqlite3-journal"
    journal_peak = 0
    options = dict(repository_root=Path(__file__).resolve().parents[1], app_version="OP3-benchmark", analysis_limits=True)
    with _open_candidate(workspace, **options) as ops:
        db = ops._db
        service = CorrelationService(ops)
        service.catalog.report_metric = metrics.append
        context = LoadContext(LoadMode.CORRELATION, Environment.DEV, Environment.UAT)
        if diagnostic:
            # Section costs include chunk delivery, CRC, parser and inline flushes.
            # The final document_end flush and semantic pass occur after the generator.
            sections_ms = Counter()
            original = ingestion._member_chunks
            def chunks(stream, archive, info, *args):
                started = perf_counter()
                yield from original(stream, archive, info, *args)
                section = {"Product.xml":"CURRENT", "Editor/History.log":"HISTORY",
                           "Editor/Comments.xml":"COMMENTS"}[info.filename]
                sections_ms[section] += round((perf_counter()-started)*1000, 3)

            def observe(sql):
                nonlocal journal_peak
                key = sql.split(None, 1)[0].upper()
                trace[key] += 1
                if key == "INSERT" and trace[key] % 100 == 0 and journal.exists():
                    journal_peak = max(journal_peak, journal.stat().st_size)
                if key in ("SELECT", "WITH") and "xml_nodes" in sql:
                    plans.setdefault(" ".join(sql.split()[:3]), sql)
            db.set_trace_callback(observe)
            profile = cProfile.Profile()
        changes = db.total_changes
        instrumentation = patch.object(ingestion, "_member_chunks", chunks) if diagnostic else nullcontext()
        with instrumentation, (profile if diagnostic else nullcontext()):
            start = perf_counter()
            result = service.ingest(context, sources[:4], sources[4:])
            total = (perf_counter()-start)*1000
        peak = _peak_working_set()
        changes = db.total_changes-changes
        if diagnostic:
            db.set_trace_callback(None)
            print(json.dumps({"trace": trace, "sections_ms": sections_ms, "journal_sample_bytes": journal_peak,
                "plans": {k: [r[-1] for r in db.execute("EXPLAIN QUERY PLAN "+v)] for k,v in plans.items()},
                "self_ms": [[getattr(s.code, "co_name", str(s.code)), round(s.inlinetime*1000, 3)]
                            for s in profile.getstats() if s.inlinetime > .002 or
                            any(k in str(s.code) for k in ("crc32", "decompress", "HASH", "BufferedReader"))]}))
        require((result.succeeded, result.failed, result.cancelled)==(8, 0, 0), "IMPORT_FAILED")
        require(len(metrics)==4 and db.execute("SELECT count(*) FROM sql_blocks").fetchone()==(20,), "MISSING_RESULTS")
        summary = service.summary(result.load_id)
    path = workspace/"workbench.sqlite3"
    before = digest(path)
    with _open_candidate(workspace, **options) as ops:
        db = ops._db
        require(db.execute("PRAGMA user_version").fetchone()==(7,), "SCHEMA")
        require(not db.execute("SELECT 1 FROM xml_nodes WHERE end_seq IS NULL LIMIT 1").fetchone(), "OPEN_NODE")
        require(CorrelationService(ops).summary(result.load_id)==summary, "REOPEN_SUMMARY")
        sections = dict(db.execute("SELECT section,count(*) FROM xml_nodes GROUP BY section"))
        defaults = dict(db.execute("SELECT state,count(*) FROM attribute_defaults GROUP BY state"))
        hashes, counts = fingerprint(db)
    require(before==digest(path) and all(digest(s.path)==s.expected_sha256 for s in sources), "BYTES_CHANGED")
    require(counts["snapshots"]==12 and set(sections)=={"CURRENT","HISTORY","COMMENTS"}
            and summary["generation"]=="BLOCKED" and summary["confirmed_candidates"]==0, "DOMAIN")
    del summary["created_utc"]  # Same volatile load timestamp as in the table fingerprint.
    def stage(key):
        return sum(m[key] for m in metrics)
    archive, flush, resolution = map(stage, ("archive_ms", "sqlite_flush_ms", "resolution_ms"))
    print(json.dumps(dict(platform=platform.platform(), python=platform.python_version(), sqlite=sqlite3.sqlite_version,
        files=8, defaults=defaults, sections=sections, counts=counts, zip_bytes=sum(s.expected_size for s in sources[:4]),
        sql_bytes=sum(s.expected_size for s in sources[4:]), expanded_bytes=stage("expanded_bytes"),
        database_bytes=path.stat().st_size, peak_bytes=peak, changes=changes, total_ms=round(total, 2),
        archive_ms=archive, flush_ms=flush, resolution_ms=resolution, residual_ms=archive-flush-resolution,
        other_ms=round(total-archive, 2), diagnostic=diagnostic, equivalence=hashlib.sha256(
            repr((hashes, summary)).encode()).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--generate", type=int, metavar="UNITS")
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--edges", action="store_true", help="Add negative fixtures during generation")
    parser.add_argument("--diagnostic", action="store_true")
    args = parser.parse_args()
    if args.generate:
        require(100 <= args.generate <= 150000, "UNITS")
        generate(args.inputs.resolve(), args.generate, args.edges)
    else:
        run(args.inputs.resolve(), args.workspace.resolve(), args.diagnostic)
