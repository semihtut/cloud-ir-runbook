import json

from pipeline.__main__ import main


def test_export_queries_writes_metadata_and_display_kql(tmp_path):
    out = tmp_path / "sub" / "queries.json"
    assert main(["export-queries", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    ids = {q["id"] for q in data}
    assert {"q01_user_signins_30d", "q02_replay_signals", "q03_inbox_rules", "q04_ip_pivot", "q05_session_pivot",
            "q06_mfa_registration", "q07_oauth_consent", "q08_device_signals"} <= ids
    for q in data:
        assert set(q) == {"id", "title", "why", "pivot_why", "inputs", "how_to_read", "may_mislead", "adapt_note",
                          "expects", "display_kql"}
        assert q["pivot_why"] and q["inputs"]
        assert all(set(i) == {"name", "from_alert"} and i["from_alert"] for i in q["inputs"])
        assert q["expects"]["min_rows"] >= 0 and "tag" in q["expects"]
        assert "@synthetic" not in q["display_kql"]
        assert "let anchor = now();" in q["display_kql"]
