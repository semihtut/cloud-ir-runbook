"""CI-only: needs Kustainer running on localhost:8080 (docker run -p 8080:8080
mcr.microsoft.com/azuredataexplorer/kustainer-linux:latest). Skipped when it is unreachable."""
import csv
import json
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

import pytest

from pipeline.generate import generate, write_csv
from pipeline.record import DB, DEFAULT_ENDPOINT, RealClient, load_logs, load_queries, record, wait_for_kustainer
from pipeline.scenario import load_scenario

pytestmark = pytest.mark.kustainer
ROOT = Path(__file__).resolve().parent.parent.parent


def _reachable(endpoint: str) -> bool:
    u = urlparse(endpoint)
    try:
        with socket.create_connection((u.hostname, u.port or 80), timeout=1):
            return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def logs(tmp_path_factory):
    if os.environ.get("REQUIRE_KUSTAINER"):
        wait_for_kustainer(DEFAULT_ENDPOINT)  # raises RecordError -> test error, never a silent skip
    elif not _reachable(DEFAULT_ENDPOINT):
        pytest.skip(f"no Kustainer endpoint reachable at {DEFAULT_ENDPOINT} (set REQUIRE_KUSTAINER to fail)")
    d = tmp_path_factory.mktemp("logs")
    write_csv(generate(load_scenario(ROOT / "scenarios" / "aitm_unfamiliar_signin.yml")), d)
    return d


def test_loaded_row_counts_equal_csv_row_counts(logs):
    client = RealClient(DEFAULT_ENDPOINT)
    counts = load_logs(client, logs)
    for table, expected in counts.items():
        with open(logs / f"{table}.csv", newline="", encoding="utf-8") as fh:
            assert expected == sum(1 for _ in csv.DictReader(fh))
        _, rows = client.execute(DB, f"{table} | count")
        assert rows[0][0] == expected


def test_all_queries_pass_expectations(logs, tmp_path):
    record(ROOT / "queries", logs, tmp_path, DEFAULT_ENDPOINT)
    for q in load_queries(ROOT / "queries"):
        stored = json.loads((tmp_path / f"{q.id}.json").read_text(encoding="utf-8"))
        assert stored["rowCount"] >= q.min_rows
        assert "_tag" not in [c["name"] for c in stored["columns"]]
