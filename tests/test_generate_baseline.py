import csv
import dataclasses
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pytest

from pipeline.generate import generate, write_csv
from pipeline.identity import TENANT_DOMAIN, TENANT_ID, is_allowed_ip
from pipeline.scenario import load_scenario
from pipeline.schemas import TABLE_COLUMNS, UNVERIFIED_TABLES

ROOT = Path(__file__).resolve().parent.parent
SIGNIN = ("SigninLogs", "AADNonInteractiveUserSignInLogs")


@pytest.fixture(scope="module")
def scenario():
    return load_scenario(ROOT / "scenarios" / "aitm_unfamiliar_signin.yml")


@pytest.fixture(scope="module")
def tables(scenario):
    return generate(scenario)


def test_deterministic_bytes(scenario, tmp_path):
    write_csv(generate(scenario), tmp_path / "a")
    write_csv(generate(scenario), tmp_path / "b")
    files = sorted(p.name for p in (tmp_path / "a").iterdir())
    assert files == sorted(f"{t}.csv" for t in TABLE_COLUMNS)
    for name in files:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_row_volume(tables):
    inter, non = len(tables["SigninLogs"]), len(tables["AADNonInteractiveUserSignInLogs"])
    assert 2000 <= sum(len(r) for r in tables.values()) <= 8000
    assert 0.75 <= non / (inter + non) <= 0.92


def test_all_tables_have_declared_columns(tables):
    assert set(tables) == set(TABLE_COLUMNS)
    assert UNVERIFIED_TABLES == {"OfficeActivity"}
    for name, rows in tables.items():
        assert rows, name
        for row in rows:
            assert list(row) == TABLE_COLUMNS[name]


def test_only_allowed_ips_and_domain(tables):
    for name, rows in tables.items():
        for row in rows:
            assert row["TenantId"] == TENANT_ID
            assert row["TestScenario"] != ""
            ip = row.get("IPAddress") or row.get("ClientIP")
            if ip:
                assert is_allowed_ip(ip), (name, ip)
            upn = row.get("UserPrincipalName") or row.get("UserId")
            if upn and "@" in upn:
                assert upn.endswith("@" + TENANT_DOMAIN)


def test_benign_error_codes_present_in_baseline(tables):
    seen = {r["ResultType"] for n in SIGNIN for r in tables[n]}
    assert {"70043", "70044", "50173", "700082"} <= seen
    errors = sum(r["ResultType"] != "0" for n in SIGNIN for r in tables[n])
    assert errors / sum(len(tables[n]) for n in SIGNIN) < 0.10


def test_decoy_city_jump_in_baseline(tables):
    by_user = defaultdict(list)
    for r in (r for r in tables["SigninLogs"] if r["TestScenario"] == "baseline"):
        t = datetime.strptime(r["TimeGenerated"], "%Y-%m-%dT%H:%M:%S.0000000Z")
        by_user[r["UserPrincipalName"]].append((t, json.loads(r["LocationDetails"])["city"], r["IPAddress"]))
    pool_ips = {u: {ip for _, _, ip in rows if not ip.startswith("203.0.113.25")} for u, rows in by_user.items()}
    found = False
    for rows in by_user.values():
        rows.sort()
        for (t1, c1, _), (t2, c2, ip2) in zip(rows, rows[1:]):
            if (t2 - t1).total_seconds() <= 60 and c1 != c2 and ip2 in ("203.0.113.250", "203.0.113.251"):
                found = True
    assert found
    assert all(len(p) <= 3 for p in pool_ips.values())


def _read_back(out_dir):
    result = {}
    for name in TABLE_COLUMNS:
        with open(out_dir / f"{name}.csv", newline="", encoding="utf-8") as fh:
            result[name] = list(csv.DictReader(fh))
    return result


def test_csv_round_trip(tables, tmp_path):
    write_csv(tables, tmp_path)
    assert _read_back(tmp_path) == tables
    assert any("," in r["UserAgent"] for r in tables["SigninLogs"])
    assert any(isinstance(json.loads(r["DeviceDetail"]), dict) and '"' in r["DeviceDetail"]
               for r in tables["SigninLogs"])


def test_csv_round_trip_awkward_cells(tmp_path):
    row = {c: "" for c in TABLE_COLUMNS["AuditLogs"]}
    row.update({"OperationName": 'a,b "quoted"', "ResultReason": "line1\nline2\r\nline3",
                "AdditionalDetails": "x" * 600, "Category": ""})
    write_csv({"AuditLogs": [row]}, tmp_path)
    with open(tmp_path / "AuditLogs.csv", newline="", encoding="utf-8") as fh:
        assert list(csv.DictReader(fh)) == [row]


def test_different_seed_changes_output(scenario, tmp_path):
    write_csv(generate(scenario), tmp_path / "a")
    write_csv(generate(dataclasses.replace(scenario, seed=scenario.seed + 1)), tmp_path / "b")
    assert (tmp_path / "a" / "SigninLogs.csv").read_bytes() != (tmp_path / "b" / "SigninLogs.csv").read_bytes()


def test_output_independent_of_hash_seed(tmp_path):
    code = (
        "import sys, hashlib, pathlib;"
        "from pipeline.generate import generate, write_csv;"
        "from pipeline.scenario import load_scenario;"
        "out = pathlib.Path(sys.argv[1]);"
        "write_csv(generate(load_scenario(pathlib.Path('scenarios/aitm_unfamiliar_signin.yml'))), out);"
        "h = hashlib.sha256();"
        "[h.update(p.read_bytes()) for p in sorted(out.iterdir())];"
        "print(h.hexdigest())"
    )
    digests = []
    for i, hash_seed in enumerate(("0", "1")):
        env = {"PYTHONHASHSEED": hash_seed, "PATH": "/usr/bin:/bin"}
        r = subprocess.run([sys.executable, "-c", code, str(tmp_path / str(i))], cwd=ROOT, env=env,
                           capture_output=True, text=True, check=True)
        digests.append(r.stdout.strip())
    assert len(digests[0]) == 64 and digests[0] == digests[1]
