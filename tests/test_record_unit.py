import json
import re
from pathlib import Path

import pytest
import yaml

from pipeline import schemas
from pipeline.record import RecordError, load_queries, record, to_result_json, wait_for_kustainer

ROOT = Path(__file__).resolve().parent.parent
QUERIES = ROOT / "queries"
META = ["id", "title", "why", "how_to_read", "may_mislead", "adapt_note"]


class FakeClient:
    def __init__(self, columns, rows):
        self.columns, self.rows, self.calls = columns, rows, []

    def execute(self, db, kql):
        self.calls.append((db, kql))
        return self.columns, self.rows


def _write_query(d: Path, qid="q99", tag=None, min_rows=1, kql="let anchor = datetime(2026-12-03);\nSigninLogs\n| take 1"):
    (d / f"{qid}.kql").write_text(kql, encoding="utf-8")
    meta = {k: f"text for {k}" for k in META}
    meta["id"] = qid
    meta["expects"] = {"tag": tag, "min_rows": min_rows}
    (d / f"{qid}.yml").write_text(yaml.safe_dump(meta), encoding="utf-8")


def test_to_result_json_handles_null_long_and_special_cells():
    long = "x" * 600
    out = to_result_json([("a", "string"), ("b", "string"), ("c", "string")],
                         [[None, long, "a,b\nc"], ["1", "2", "3"]])
    back = json.loads(json.dumps(out))
    assert back["rowCount"] == 2
    assert back["columns"] == [{"name": "a", "type": "string"}, {"name": "b", "type": "string"},
                               {"name": "c", "type": "string"}]
    assert back["rows"][0] == [None, long, "a,b\nc"]


def test_load_queries_requires_all_metadata_fields(tmp_path):
    _write_query(tmp_path)
    assert load_queries(tmp_path)[0].id == "q99"
    for field in META + ["expects"]:
        d = tmp_path / field
        d.mkdir()
        _write_query(d)
        meta = yaml.safe_load((d / "q99.yml").read_text())
        del meta[field]
        (d / "q99.yml").write_text(yaml.safe_dump(meta))
        with pytest.raises(RecordError, match=field):
            load_queries(d)


def test_display_kql_replaces_anchor_with_now(tmp_path):
    _write_query(tmp_path)
    q = load_queries(tmp_path)[0]
    assert "let anchor = now();" in q.display_kql
    assert "datetime(2026-12-03)" not in q.display_kql
    assert "datetime(2026-12-03)" in q.kql


def test_record_error_when_min_rows_not_met(tmp_path):
    qd, out = tmp_path / "q", tmp_path / "out"
    qd.mkdir()
    _write_query(qd, min_rows=1)
    with pytest.raises(RecordError, match="q99"):
        record(qd, tmp_path, out, client=FakeClient([("a", "string")], []))


def test_zero_rows_allowed_when_min_rows_zero(tmp_path):
    qd, out = tmp_path / "q", tmp_path / "out"
    qd.mkdir()
    _write_query(qd, min_rows=0)
    record(qd, tmp_path, out, client=FakeClient([("a", "string")], []))
    assert json.loads((out / "q99.json").read_text()) == {
        "columns": [{"name": "a", "type": "string"}], "rows": [], "rowCount": 0}


def test_tag_trace_required(tmp_path):
    qd, out = tmp_path / "q", tmp_path / "out"
    qd.mkdir()
    _write_query(qd, tag="aitm_replay")
    cols = [("a", "string"), ("_tag", "string")]
    with pytest.raises(RecordError, match="aitm_replay"):
        record(qd, tmp_path, out, client=FakeClient(cols, [["x", "baseline"]]))
    record(qd, tmp_path, out, client=FakeClient(cols, [["x", "baseline"], ["y", '["aitm_replay"]']]))
    stored = json.loads((out / "q99.json").read_text())
    assert [c["name"] for c in stored["columns"]] == ["a"]
    assert stored["rows"] == [["x"], ["y"]]


def test_tag_set_but_no_tag_column_fails(tmp_path):
    qd = tmp_path / "q"
    qd.mkdir()
    _write_query(qd, tag="aitm_replay")
    with pytest.raises(RecordError, match="_tag"):
        record(qd, tmp_path, tmp_path / "out", client=FakeClient([("a", "string")], [["x"]]))


# ---- structural checks on the shipped queries ----

SHIPPED = load_queries(QUERIES)


def test_shipped_queries_exist():
    assert {q.id for q in SHIPPED} >= {"q01_user_signins_30d", "q02_replay_signals", "q03_inbox_rules"}


@pytest.mark.parametrize("q", SHIPPED, ids=lambda q: q.id)
def test_shipped_query_is_structurally_valid(q):
    kql = q.kql
    assert kql.strip()
    assert kql.count("(") == kql.count(")")
    assert kql.count("[") == kql.count("]")
    assert kql.count('"') % 2 == 0
    if "anchor" in kql:
        assert kql.lstrip().startswith("let anchor = datetime(2026-12-03);")
    tables = set(re.findall(r"\b(SigninLogs|AADNonInteractiveUserSignInLogs|AuditLogs|OfficeActivity)\b", kql))
    assert tables and tables <= set(schemas.TABLE_COLUMNS)
    assert ("_tag" in kql) == (q.tag is not None)
    assert "$table" not in kql
    assert "carol.nguyen@contoso.com" in kql
    for text in (q.why, q.how_to_read, q.may_mislead, q.adapt_note):
        assert len(text.split()) >= 8
    assert "let anchor = now();" in q.display_kql


def test_inbox_query_flags_unverified_office_values():
    q = next(q for q in SHIPPED if q.id == "q03_inbox_rules")
    assert "derived from documentation, not verified" in q.why
    assert "derived from documentation, not verified" in q.adapt_note


@pytest.mark.parametrize("q", SHIPPED, ids=lambda q: q.id)
def test_display_kql_has_no_synthetic_columns_and_stays_well_formed(q):
    d = q.display_kql
    assert "TestScenario" not in d and "_tag" not in d and "@synthetic" not in d
    assert d.count("(") == d.count(")")
    flat = " ".join(ln.strip() for ln in d.splitlines() if ln.strip())
    assert not re.search(r",\s*(\||;|$)", flat), "dangling comma"
    assert not re.search(r"\|\s*(\||;|$)", flat), "empty pipe stage"
    assert not re.search(r"(\(|\bproject|\bby|\bsummarize)\s*,", flat), "leading comma"
    assert not re.search(r"\b(project|summarize|extend)\s*(\n|$)", d)
    assert "let anchor = now();" in d
    assert d != q.kql


def test_q01_display_query_is_well_formed_and_normalises_location_details():
    q = next(q for q in SHIPPED if q.id == "q01_user_signins_30d")
    d = q.display_kql
    assert "TestScenario" not in d and "_tag" not in d
    assert d.lstrip().startswith("let anchor = now();")
    stmts = [ln for ln in d.splitlines() if re.match(r"let \w+ = ", ln)]
    assert len(stmts) == 3
    # every let statement ends with a semicolon before the next statement starts
    body = re.split(r"(?m)^(?=let |union )", d)
    for chunk in body:
        if chunk.startswith("let "):
            assert chunk.rstrip().endswith(";"), chunk
    assert d.count("tostring(LocationDetails)") == 2  # both legs normalise before the union
    assert "withsource" not in d
    assert d.index("tostring(LocationDetails)") < d.index("union ") < d.index("parse_json")


def test_cell_maps_timedelta_and_decimal_to_str():
    from datetime import timedelta
    from decimal import Decimal
    out = to_result_json([("a", "timespan"), ("b", "decimal")], [[timedelta(minutes=5), Decimal("1.50")]])
    assert out["rows"] == [["0:05:00", "1.50"]]


def test_synthetic_lines_are_stripped_only_from_display(tmp_path):
    kql = ("let anchor = datetime(2026-12-03);\nSigninLogs\n| project A, B\n"
           "    , _tag = TestScenario // @synthetic\n")
    _write_query(tmp_path, kql=kql, tag="x")
    q = load_queries(tmp_path)[0]
    assert "_tag" in q.kql and "_tag" not in q.display_kql
    assert q.display_kql.rstrip().endswith("| project A, B")


class FlakyClient:
    def __init__(self, failures):
        self.failures, self.calls = failures, 0

    def execute(self, db, kql):
        self.calls += 1
        assert kql.strip() == ".show version"
        if self.calls <= self.failures:
            raise ConnectionError("not yet")
        return [("v", "string")], [["1"]]


def test_wait_for_kustainer_succeeds_after_failures():
    c = FlakyClient(3)
    wait_for_kustainer("test-endpoint", timeout_s=5, client=c, interval_s=0)
    assert c.calls == 4


def test_wait_for_kustainer_times_out():
    with pytest.raises(RecordError, match="not ready"):
        wait_for_kustainer("test-endpoint", timeout_s=0.05, client=FlakyClient(10**9), interval_s=0.01)


def test_record_unreachable_endpoint_is_record_error(tmp_path, monkeypatch):
    import pipeline.record as rec
    monkeypatch.setattr(rec, "RealClient", lambda endpoint: FlakyClient(10**9))
    monkeypatch.setattr(rec, "WAIT_TIMEOUT_S", 0.05)
    qd = tmp_path / "q"
    qd.mkdir()
    _write_query(qd)
    with pytest.raises(RecordError, match="not ready"):
        record(qd, tmp_path, tmp_path / "out")
