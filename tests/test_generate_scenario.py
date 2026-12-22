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


ALERT_IP = "203.0.113.77"
SESSION = "b92b9844-8948-5938-a48d-2e9a9b71c41c"
CORRELATION = "03885c57-87e0-5f16-ac55-cac496df0f2e"
SIGNIN = ("SigninLogs", "AADNonInteractiveUserSignInLogs")


def _signins(tables):
    return [(n, r) for n in SIGNIN for r in tables[n]]


def test_session_chain_links_phish_and_replay(tables):
    chain = sorted((r["TimeGenerated"], n, r) for n, r in _signins(tables) if r["SessionId"] == SESSION)
    assert [r["TestScenario"] for _, _, r in chain] == ["aitm_phish_click"] + ["aitm_replay"] * 3
    assert chain[0][2]["IPAddress"] == ALERT_IP and chain[0][2]["CorrelationId"] == CORRELATION
    assert {r["IPAddress"] for _, _, r in chain[1:]} == {"192.0.2.88"}
    assert {r["ResourceDisplayName"] for _, _, r in chain} >= {"Office 365 Exchange Online", "SharePoint Online"}
    # the alert correlation ID covers the flagged sign-in and its first token use, nothing else
    corr = [r for _, r in _signins(tables) if r["CorrelationId"] == CORRELATION]
    assert len(corr) == 2 and all(r["SessionId"] == SESSION for r in corr)
    # every other row of the victim has its own session
    others = [r for _, r in _signins(tables) if r["UserPrincipalName"] == VICTIM and r["SessionId"] != SESSION]
    assert others and not any(r["TestScenario"].startswith("aitm") for r in others)


def test_alert_ip_is_shared_with_other_users(tables):
    rows = [r for _, r in _signins(tables) if r["IPAddress"] == ALERT_IP]
    users = {r["UserPrincipalName"] for r in rows}
    assert VICTIM in users and len(users) >= 3
    other = [r for r in rows if r["UserPrincipalName"] != VICTIM]
    assert {r["TestScenario"] for r in other} == {"aitm_shared_infra"}
    assert any(r["ResultType"] == "0" for r in other) and any(r["ResultType"] != "0" for r in other)


def _audit(tables, tag):
    return [r for r in tables["AuditLogs"] if r["TestScenario"] == tag]


def test_mfa_registration_attack_and_old_benign_one(tables):
    import json
    attack, benign = _audit(tables, "aitm_persistence"), _audit(tables, "benign_mfa_registration")
    assert len(attack) == 1 and len(benign) == 1
    assert json.loads(attack[0]["InitiatedBy"])["user"]["ipAddress"] == "192.0.2.88"
    assert json.loads(benign[0]["InitiatedBy"])["user"]["ipAddress"] == "198.51.100.23"
    assert benign[0]["TimeGenerated"] < "2026-11-10" < attack[0]["TimeGenerated"]
    assert {r["LoggedByService"] for r in attack + benign} == {"Authentication Methods"}


def test_consent_attack_and_benign_consents(tables):
    import json
    attack, benign = _audit(tables, "aitm_consent"), _audit(tables, "benign_consent")
    assert {r["OperationName"] for r in attack} == {"Consent to application", "Add delegated permission grant"}
    assert {json.loads(r["TargetResources"])[0]["displayName"] for r in attack} == {"Mail Archive Sync"}
    initiators = {json.loads(r["InitiatedBy"])["user"]["userPrincipalName"] for r in benign}
    assert initiators == {VICTIM, "grace.liu@contoso.com"}
    assert all(r["Category"] == "ApplicationManagement" for r in attack + benign)


def test_device_ids_separate_managed_devices_from_attack(tables):
    import json
    victim = [(n, r) for n, r in _signins(tables) if r["UserPrincipalName"] == VICTIM and r["ResultType"] == "0"]
    dev = lambda r: json.loads(r["DeviceDetail"])["deviceId"]
    assert any(dev(r) for _, r in victim), "the victim's managed devices carry a device ID"
    assert all(dev(r) for _, r in victim if r["IPAddress"] == "198.51.100.23" and r["TestScenario"] == "scenario")
    assert all(not dev(r) for _, r in victim if r["TestScenario"] in ("aitm_phish_click", "aitm_replay"))
    code = [r for _, r in victim if r["AuthenticationProtocol"] == "deviceCode"]
    assert [r["TestScenario"] for r in code] == ["benign_device_code"]
    assert {r["AuthenticationProtocol"] for _, r in _signins(tables)} == {"none", "deviceCode"}


def test_new_attack_rows_inside_last_three_days(tables):
    start = WINDOW_START + timedelta(days=27)
    for tag in ("aitm_shared_infra", "aitm_consent"):
        rows = _tagged(tables, tag)
        assert rows, tag
        for _, r in rows:
            t = datetime.strptime(r["TimeGenerated"], "%Y-%m-%dT%H:%M:%S.0000000Z").replace(tzinfo=timezone.utc)
            assert start <= t < WINDOW_START + timedelta(days=30)
