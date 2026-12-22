"""Content checks for the shipped runbook trees and query metadata."""
from pathlib import Path

import yaml

from pipeline.contract import validate_tree
from pipeline.record import load_queries

ROOT = Path(__file__).resolve().parent.parent
TREE = ROOT / "runbook/unfamiliar-signin/tree.yml"
UNVERIFIED = "derived from documentation, not verified"
DOUBTS = ("MFA", "VPN", "same country", "48 hours", "mobile carrier")
REQUIRED_QUERIES = {"q01_user_signins_30d", "q02_replay_signals", "q03_inbox_rules", "q04_ip_pivot",
                    "q05_session_pivot", "q06_mfa_registration", "q07_oauth_consent", "q08_device_signals"}


def test_first_alert_is_valid_and_covers_doubts():
    queries = load_queries(ROOT / "queries")  # every shipped query yml still loads
    ids = {q.id for q in queries}
    assert REQUIRED_QUERIES <= ids

    assert validate_tree(TREE, ids) == []

    tree = yaml.safe_load(TREE.read_text(encoding="utf-8"))
    nodes = tree["nodes"]
    mislead = [n["may_mislead"] for n in nodes]
    for doubt in DOUBTS:
        assert any(doubt in m for m in mislead), f"no node's may_mislead mentions {doubt!r}"

    # every shipped query is used by the tree, and the audit follow-up has no invented query
    used = {n.get("query") for n in nodes}
    assert REQUIRED_QUERIES <= used
    assert any(n.get("query") is None for n in nodes)

    # the tree reaches both kinds of close
    closes = {o.get("close") for n in nodes for o in n["outcomes"]}
    assert {"benign", "escalate"} <= closes

    by_id = {q.id: q for q in queries}
    for qid in ("q02_replay_signals", "q03_inbox_rules", "q04_ip_pivot", "q05_session_pivot",
                "q06_mfa_registration", "q07_oauth_consent", "q08_device_signals"):
        q = by_id[qid]
        text = " ".join((q.why, q.how_to_read, q.may_mislead, q.adapt_note))
        assert UNVERIFIED in text, f"{qid} text lacks the unverified label"


def _tree():
    return yaml.safe_load(TREE.read_text(encoding="utf-8"))


def _nodes():
    return {n["id"]: n for n in _tree()["nodes"]}


def _walk(nodes, start, steps):
    """Follow (node id, outcome id) steps; return the final outcome."""
    cur, out = start, None
    for nid, oid in steps:
        assert nid == cur, f"expected to be at {cur}, step names {nid}"
        out = next(o for o in nodes[nid]["outcomes"] if o["id"] == oid)
        cur = out["next"]
    return out


# (node id, field) pairs that make Microsoft-behaviour claims: each must carry the unverified label
# or an inline "(source: <url>)" marker whose URL is listed in the README.
CLAIM_FIELDS = [
    ("triage", "may_mislead"),
    ("sign-in-context", "may_mislead"),
    ("device-agent", "may_mislead"),
    ("mfa-doubt", "how_to_read"),
    ("mfa-doubt", "may_mislead"),
    ("audit-mfa-method", "may_mislead"),
    ("scope-mfa-method", "may_mislead"),
    ("escalate-handover", "may_mislead"),
    ("triage", "how_to_read"),
    ("replay-signals", "how_to_read"),
    ("replay-signals", "may_mislead"),
    ("weigh-evidence", "may_mislead"),
    ("recheck-later", "may_mislead"),
    ("mailbox-persistence", "how_to_read"),
    ("alert-entities", "how_to_read"),
    ("alert-entities", "may_mislead"),
    ("ip-pivot", "how_to_read"),
    ("ip-pivot", "may_mislead"),
    ("session-chain", "how_to_read"),
    ("session-chain", "may_mislead"),
    ("scope-mfa-method", "how_to_read"),
    ("audit-mfa-method", "how_to_read"),
    ("scope-consent", "how_to_read"),
    ("scope-consent", "may_mislead"),
    ("audit-consent", "how_to_read"),
    ("audit-consent", "may_mislead"),
    ("device-check", "may_mislead"),
    ("device-agent", "may_mislead"),
]


def _cited_urls(text):
    import re
    return re.findall(r"source: (https://[^\s);,]+)", text)


def test_claim_fields_are_cited_or_labelled():
    readme = (TREE.parent / "README.md").read_text(encoding="utf-8")
    nodes = _nodes()
    for nid, field in CLAIM_FIELDS:
        text = nodes[nid][field]
        urls = _cited_urls(text)
        assert UNVERIFIED in text or urls, f"{nid}.{field}: neither labelled nor cited"
    for n in nodes.values():  # every inline citation anywhere in the tree is listed in the README
        for field in ("question", "how_to_read", "may_mislead", "verify_with"):
            for url in _cited_urls(n[field]):
                assert url in readme, f"{n['id']}.{field}: {url} not listed in README"
    assert "may mean" in nodes["triage"]["may_mislead"]
    q01 = next(q for q in load_queries(ROOT / "queries") if q.id == "q01_user_signins_30d")
    assert UNVERIFIED in q01.may_mislead


def test_outcomes_route_differently():
    for n in _tree()["nodes"]:
        nexts = [o["next"] for o in n["outcomes"] if o["next"] is not None]
        assert len(nexts) == len(set(nexts)), f"{n['id']}: two outcomes share the same next"


def test_scenario_path_reaches_escalate():
    out = _walk(_nodes(), "alert-entities", [
        ("alert-entities", "entities-noted"),
        ("triage", "noted"),
        ("sign-in-context", "flagged-ip-new"),
        ("ip-pivot", "shared-infra"),
        ("session-chain", "session-reused"),
        ("scope-mailbox", "rule-recorded"),
        ("scope-mfa-method", "method-recorded"),
        ("scope-consent", "consent-recorded"),
        ("escalate-handover", "escalated"),
    ])
    assert out["close"] == "escalate"
    # the slower route through MFA doubt and the replay query still reaches the same scoping
    out = _walk(_nodes(), "sign-in-context", [
        ("sign-in-context", "flagged-ip-new"),
        ("ip-pivot", "only-this-user"),
        ("mfa-doubt", "mfa-not-conclusive"),
        ("session-chain", "session-stays"),
        ("replay-signals", "scripted-replay"),
        ("scope-mailbox", "rule-recorded"),
    ])
    assert out["next"] == "scope-mfa-method"


def test_vpn_travel_path_reaches_evidence_gated_benign_close():
    nodes = _nodes()
    out = _walk(nodes, "alert-entities", [
        ("alert-entities", "entities-noted"),
        ("triage", "noted"),
        ("sign-in-context", "flagged-ip-new"),
        ("ip-pivot", "only-this-user"),
        ("mfa-doubt", "mfa-not-conclusive"),
        ("session-chain", "session-stays"),
        ("replay-signals", "plausible-new-ip"),
        ("verify-explanation", "explanation-backed"),
        ("mailbox-persistence", "no-suspicious-rule"),
        ("audit-mfa-method", "no-unexplained-method"),
        ("audit-consent", "no-unexplained-consent"),
        ("device-check", "device-explained"),
        ("weigh-evidence", "sources-complete"),
        ("confirm-with-user", "confirmed-benign"),
    ])
    assert out["close"] == "benign"
    ev = out["evidence"]
    for needed in ("directory number", "did not open a link", "message trace", "VPN log", "q02", "q03",
                   "q04", "q05", "q06", "q07", "q08"):
        assert needed in ev, f"benign evidence lacks {needed!r}"
    # "yes, that was me" alone must not close: a lure outcome escalates
    lure = next(o for o in nodes["confirm-with-user"]["outcomes"] if o["id"] == "lure-not-ruled-out")
    assert lure["next"] == "escalate-handover"


def test_established_ip_branch_is_honest():
    n = _nodes()["device-agent"]
    assert n["query"] == "q08_device_signals"
    assert "future addition" not in n["how_to_read"]
    assert "q02" in n["how_to_read"] and "q01" in n["how_to_read"]
    assert "NAT" in n["may_mislead"]


def test_second_source_detections_named():
    nodes = _nodes()
    for nid in ("triage", "weigh-evidence"):
        text = nodes[nid]["verify_with"]
        for needed in ("Attacker in the Middle", "Anomalous token", "48 hours"):
            assert needed in text, f"{nid}.verify_with lacks {needed!r}"


def test_benign_close_waits_48_hours():
    nodes = _nodes()
    weigh = {o["id"]: o for o in nodes["weigh-evidence"]["outcomes"]}
    assert weigh["too-early-or-unlicensed"]["next"] == "recheck-later"
    assert "48 hours" in weigh["sources-complete"]["label"]
    recheck = {o["id"]: o["next"] for o in nodes["recheck-later"]["outcomes"]}
    assert recheck == {"still-clean": "confirm-with-user", "new-detection-or-activity": "escalate-handover"}
    out = _walk(nodes, "weigh-evidence", [
        ("weigh-evidence", "too-early-or-unlicensed"),
        ("recheck-later", "still-clean"),
        ("confirm-with-user", "confirmed-benign"),
    ])
    ev = out["evidence"]
    assert "48 hours have elapsed" in ev and "licensed risk detections" in ev
    assert "proves nothing" in ev
    assert "no shortcut" in ev
    assert "reason for closing sooner" not in ev
    assert "listed by name as a gap" in ev
    recheck_text = nodes["recheck-later"]["how_to_read"]
    assert "contain" in recheck_text and "revoke sessions" in recheck_text


def test_benign_evidence_covers_lure_channels():
    out = next(o for o in _nodes()["confirm-with-user"]["outcomes"] if o["id"] == "confirmed-benign")
    ev = out["evidence"]
    for needed in ("Teams", "SMS", "QR code", "shared-document", "message trace", "not checked"):
        assert needed in ev, f"benign evidence lacks {needed!r}"


def test_handover_marks_skipped_checks():
    text = _nodes()["escalate-handover"]["how_to_read"]
    for needed in ("q03", "MFA-method audit", '"not checked"', '"checked"', "q04", "q05", "q06", "q07", "q08",
                   "SessionId"):
        assert needed in text, f"escalate-handover lacks {needed!r}"


def test_containment_is_not_deferred_behind_scoping():
    nodes = {n["id"]: n for n in _tree()["nodes"]}
    text = " ".join(str(v) for v in nodes["scope-mailbox"].values()) + str(nodes["replay-signals"])
    assert "Start containment now" in text
    assert "Export its details now" in text
    assert "do not delete it yet" not in text


def test_readme_does_not_claim_pages_were_opened():
    readme = (ROOT / "runbook" / "unfamiliar-signin" / "README.md").read_text(encoding="utf-8")
    assert "were opened on" not in readme
    assert "Human verification of every page" in readme
    n_urls = readme.count("\n- https://learn.microsoft.com/")
    assert n_urls >= 1 and readme.count("Verified by a human: [ ]") == n_urls


def test_tree_starts_with_the_three_alert_entities():
    tree = _tree()
    assert tree["start"] == "alert-entities"
    n = _nodes()["alert-entities"]
    assert n["query"] is None
    text = n["how_to_read"]
    for needed in ("user", "IP address", "SessionId", "CorrelationId", "pivot",
                   "carol.nguyen@contoso.com", "203.0.113.77", "b92b9844-8948-5938-a48d-2e9a9b71c41c"):
        assert needed in text, f"alert-entities lacks {needed!r}"
    assert [o["next"] for o in n["outcomes"]] == ["triage"]


def test_no_node_still_promises_a_future_query():
    for n in _tree()["nodes"]:
        assert "future addition" not in n["how_to_read"], n["id"]


def test_reused_queries_say_what_they_do_not_show():
    nodes = _nodes()
    # q07 and q08 are used on both tracks; the clear-track node states its narrower purpose
    assert nodes["device-check"]["query"] == nodes["device-agent"]["query"] == "q08_device_signals"
    assert "does not re-test the" in nodes["device-check"]["how_to_read"]
    assert nodes["scope-consent"]["query"] == nodes["audit-consent"]["query"] == "q07_oauth_consent"


def test_every_query_explains_its_pivot_and_inputs():
    by_id = {q.id: q for q in load_queries(ROOT / "queries")}
    for qid in REQUIRED_QUERIES:
        q = by_id[qid]
        assert q.pivot_why.startswith("We pivot on"), qid
        assert "does not prove" in q.pivot_why, qid
        assert q.inputs and all(i["from_alert"] for i in q.inputs), qid
