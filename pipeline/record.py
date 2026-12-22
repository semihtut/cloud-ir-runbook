"""Run the fixed KQL queries against Kustainer and store the results as JSON.

Results shown to readers come from the real engine, never from hand-written data. The client sits
behind a small protocol so unit tests can use fakes; the real client (azure-kusto-data, no
authentication against Kustainer) is imported lazily.
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Protocol

import yaml

from pipeline.schemas import TABLE_COLUMNS

DB = "NetDefaultDB"
DEFAULT_ENDPOINT = "http://localhost:8080"
TAG_COLUMN = "_tag"
_META_FIELDS = ("id", "title", "why", "how_to_read", "may_mislead", "adapt_note")
_ANCHOR_RE = re.compile(r"^let anchor = datetime\([^)]*\);", re.MULTILINE)
_INGEST_BATCH = 200
WAIT_TIMEOUT_S = 120
_SYNTHETIC_RE = re.compile(r"^.*// @synthetic[ \t]*\n?", re.MULTILINE)


class RecordError(Exception):
    """A query result missed its expectations, or query metadata is invalid."""


class KustoClient(Protocol):
    def execute(self, db: str, kql: str) -> tuple[list[tuple[str, str]], list[list]]: ...


@dataclass(frozen=True)
class Query:
    id: str
    title: str
    why: str
    how_to_read: str
    may_mislead: str
    adapt_note: str
    tag: str | None
    min_rows: int
    kql: str
    display_kql: str


def _cell(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (timedelta, Decimal)):
        return str(value)
    return value


def to_result_json(columns: list[tuple[str, str]], rows: list[list]) -> dict:
    return {
        "columns": [{"name": n, "type": t} for n, t in columns],
        "rows": [[_cell(c) for c in row] for row in rows],
        "rowCount": len(rows),
    }


def load_queries(queries_dir: Path) -> list[Query]:
    queries = []
    for yml in sorted(Path(queries_dir).glob("*.yml")):
        meta = yaml.safe_load(yml.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise RecordError(f"{yml.name}: metadata must be a mapping")
        for field in (*_META_FIELDS, "expects"):
            if field not in meta or meta[field] in (None, ""):
                raise RecordError(f"{yml.name}: missing metadata field '{field}'")
        expects = meta["expects"]
        if not isinstance(expects, dict) or "min_rows" not in expects or "tag" not in expects:
            raise RecordError(f"{yml.name}: 'expects' needs 'tag' and 'min_rows'")
        kql_path = yml.with_suffix(".kql")
        if not kql_path.exists():
            raise RecordError(f"{yml.name}: missing {kql_path.name}")
        kql = kql_path.read_text(encoding="utf-8")
        queries.append(Query(
            **{f: str(meta[f]).strip() if f != "id" else str(meta[f]) for f in _META_FIELDS},
            tag=expects["tag"], min_rows=int(expects["min_rows"]), kql=kql,
            display_kql=_ANCHOR_RE.sub("let anchor = now();", _SYNTHETIC_RE.sub("", kql)),
        ))
    return queries


def _check(q: Query, columns: list[tuple[str, str]], rows: list[list]) -> tuple[list, list]:
    if len(rows) < q.min_rows:
        raise RecordError(f"{q.id}: expected at least {q.min_rows} rows, got {len(rows)}")
    names = [n for n, _ in columns]
    if q.tag is not None:
        if TAG_COLUMN not in names:
            raise RecordError(f"{q.id}: expects tag '{q.tag}' but the query has no {TAG_COLUMN} column")
        i = names.index(TAG_COLUMN)
        if not any(r[i] is not None and q.tag in str(r[i]) for r in rows):
            raise RecordError(f"{q.id}: no returned row traces back to tag '{q.tag}'")
    keep = [i for i, n in enumerate(names) if n != TAG_COLUMN]
    return [columns[i] for i in keep], [[r[i] for i in keep] for r in rows]


class RealClient:
    """azure-kusto-data client against an unauthenticated Kustainer endpoint."""

    def __init__(self, endpoint: str) -> None:
        from azure.kusto.data import KustoClient as _Client
        from azure.kusto.data import KustoConnectionStringBuilder

        self._client = _Client(KustoConnectionStringBuilder.with_no_authentication(endpoint))

    def execute(self, db: str, kql: str) -> tuple[list[tuple[str, str]], list[list]]:
        run = self._client.execute_mgmt if kql.lstrip().startswith(".") else self._client.execute
        table = run(db, kql).primary_results[0]
        columns = [(c.column_name, c.column_type) for c in table.columns]
        return columns, [list(r.to_list()) for r in table]


def wait_for_kustainer(endpoint: str, timeout_s: float = WAIT_TIMEOUT_S,
                       client: KustoClient | None = None, interval_s: float = 2.0) -> None:
    """Poll `.show version` until the engine answers; raise RecordError on timeout."""
    client = client or RealClient(endpoint)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            client.execute(DB, ".show version")
            return
        except Exception as e:  # any connection-level failure means "not ready yet"
            last = e
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RecordError(f"Kustainer at {endpoint} not ready after {timeout_s}s: {last}")
        time.sleep(min(interval_s, remaining))


def _create_command(table: str) -> str:
    cols = ", ".join(f"{c}:{'datetime' if c == 'TimeGenerated' else 'string'}"
                     for c in TABLE_COLUMNS[table])
    return f".create-merge table {table} ({cols})"


def load_logs(client: KustoClient, logs_dir: Path, db: str = DB) -> dict[str, int]:
    """Create the four tables (all string columns except TimeGenerated) and ingest the CSVs."""
    counts = {}
    for table in TABLE_COLUMNS:
        client.execute(db, _create_command(table))
        client.execute(db, f".clear table {table} data")
        with open(Path(logs_dir) / f"{table}.csv", newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader)
            if header != TABLE_COLUMNS[table]:
                raise RecordError(f"{table}.csv: header does not match the schema")
            rows = list(reader)
        for start in range(0, len(rows), _INGEST_BATCH):
            buf = io.StringIO()
            csv.writer(buf, lineterminator="\n").writerows(rows[start:start + _INGEST_BATCH])
            client.execute(db, f".ingest inline into table {table} <|\n{buf.getvalue()}")
        counts[table] = len(rows)
    return counts


def record(queries_dir: Path, logs_dir: Path, out_dir: Path, endpoint: str = DEFAULT_ENDPOINT,
           client: KustoClient | None = None) -> None:
    """Run every query and write <id>.json. Pass a client only to skip the real load (tests)."""
    queries = load_queries(queries_dir)
    if client is None:
        client = RealClient(endpoint)
        wait_for_kustainer(endpoint, WAIT_TIMEOUT_S, client)
        load_logs(client, logs_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for q in queries:
        columns, rows = client.execute(DB, q.kql)
        columns, rows = _check(q, columns, rows)
        (out_dir / f"{q.id}.json").write_text(
            json.dumps(to_result_json(columns, rows), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
