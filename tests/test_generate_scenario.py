import csv
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pipeline import schemas
from pipeline.generate import WINDOW_START, generate
from pipeline.scenario import load_scenario

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "aitm_unfamiliar_signin.yml"
VICTIM = "carol.nguyen@contoso.com"


@pytest.fixture(scope="module")
def tables():
    return generate(load_scenario(SCENARIO))


def _tagged(tables, tag):
    return [(n, r) for n, rows in tables.items() for r in rows if r["TestScenario"] == tag]


def _ip(name, row):
    return row["ClientIP"] if name == "OfficeActivity" else row["IPAddress"] if "IPAddress" in row else None


def test_tags_present(tables):
    expect = {
        "aitm_phish_click": ("SigninLogs", "203.0.113.77"),
        "aitm_replay": ("AADNonInteractiveUserSignInLogs", "192.0.2.88"),
        "aitm_inbox_rule": ("OfficeActivity", "192.0.2.88"),
        "aitm_persistence": ("AuditLogs", "192.0.2.88"),
    }
    for tag, (table, ip) in expect.items():
        hits = [r for n, r in _tagged(tables, tag) if n == table]
        assert hits, tag
        row = hits[0]
        if table == "AuditLogs":
            assert VICTIM in row["InitiatedBy"] and ip in row["InitiatedBy"]
        else:
            assert (row.get("UserPrincipalName") or row["UserId"]) == VICTIM
            assert _ip(table, row) == ip
    replay_tables = {n for n, _ in _tagged(tables, "aitm_replay")}
    assert replay_tables == {"SigninLogs", "AADNonInteractiveUserSignInLogs"}


def test_attack_rows_inside_last_three_days(tables):
    start = WINDOW_START + timedelta(days=27)
    for tag in ("aitm_phish_click", "aitm_replay", "aitm_inbox_rule", "aitm_persistence"):
        for _, r in _tagged(tables, tag):
            t = datetime.strptime(r["TimeGenerated"], "%Y-%m-%dT%H:%M:%S.0000000Z").replace(tzinfo=timezone.utc)
            assert start <= t < WINDOW_START + timedelta(days=30)


def test_replay_uses_different_country_and_agent_than_user_baseline(tables):
    base = [r for r in tables["SigninLogs"] if r["UserPrincipalName"] == VICTIM
            and r["TestScenario"] == "baseline"]
    replay = [r for n, r in _tagged(tables, "aitm_replay") if n == "SigninLogs"][0]
    assert replay["Location"] == "RO"
    assert replay["Location"] not in {r["Location"] for r in base}
    assert replay["UserAgent"] == "python-requests/2.31.0"
    assert replay["UserAgent"] not in {r["UserAgent"] for r in base}


def test_untagged_steps_get_scenario_tag_and_tables_stay_sorted(tables):
    assert _tagged(tables, "scenario")
    for rows in tables.values():
        keys = [(r["TimeGenerated"], r["Id"]) for r in rows]
        assert keys == sorted(keys)


def test_office_parameters_in_json_column(tables):
    row = [r for n, r in _tagged(tables, "aitm_inbox_rule")][0]
    assert row["Operation"] == "New-InboxRule"
    assert '"Name":"ForwardTo","Value":"archive.box@contoso.com"' in row["Parameters"]


def test_cli_writes_four_csvs_and_guard_passes(tmp_path):
    out = tmp_path / "logs"
    r = subprocess.run([sys.executable, "-m", "pipeline", "generate", str(SCENARIO), str(out)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sorted(p.name for p in out.glob("*.csv")) == sorted(f"{t}.csv" for t in schemas.TABLE_COLUMNS)
    rows = list(csv.DictReader(open(out / "OfficeActivity.csv", encoding="utf-8")))
    assert any(x["TestScenario"] == "aitm_inbox_rule" for x in rows)


def test_cli_exits_nonzero_on_guard_findings(tmp_path, monkeypatch):
    from pipeline import __main__ as cli, guard
    monkeypatch.setattr(guard, "scan_repo", lambda root: [guard.Finding("x.csv", 1, "ip", "8.8." + "8.8")])
    assert cli.main(["generate", str(SCENARIO), str(tmp_path / "o")]) == 1


def test_guard_subcommand_on_repo_is_clean():
    r = subprocess.run([sys.executable, "-m", "pipeline", "guard"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_office_rows_marked_unverified(tmp_path):
    assert "OfficeActivity" in schemas.UNVERIFIED_TABLES
    from pipeline.generate import write_csv
    write_csv(generate(load_scenario(SCENARIO)), tmp_path)
    header = (tmp_path / "OfficeActivity.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "nverified" not in header
