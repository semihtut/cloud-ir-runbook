from pathlib import Path

import yaml

from pipeline.contract import validate_tree

QIDS = {"q01"}


def node(id="n1", **over):
    n = {
        "id": id, "question": "Is it expected?", "query": None,
        "how_to_read": "Read it.", "may_mislead": "Can mislead.", "verify_with": "Ask owner.",
        "outcomes": [{"id": "o1", "label": "yes", "next": None, "close": "escalate", "evidence": None}],
    }
    n.update(over)
    return n


def tree(*nodes, **over):
    t = {"alert": "a", "title": "t", "start": "n1", "nodes": list(nodes) or [node()]}
    t.update(over)
    return t


def check(tmp_path, data, qids=QIDS):
    p = tmp_path / "tree.yml"
    p.write_text(data if isinstance(data, str) else yaml.safe_dump(data), encoding="utf-8")
    return validate_tree(p, set(qids))


def has(errors, *needles):
    return any(all(n in e for n in needles) for e in errors)


def test_valid_minimal_tree_passes(tmp_path):
    assert check(tmp_path, tree()) == []


def test_valid_tree_with_query_and_benign(tmp_path):
    n1 = node(query="q01", outcomes=[
        {"id": "a", "label": "go", "next": "n2", "close": None, "evidence": None},
        {"id": "b", "label": "ok", "next": None, "close": "benign", "evidence": "Owner confirmed."}])
    n2 = node("n2")
    assert check(tmp_path, tree(n1, n2)) == []


def test_missing_may_mislead_rejected(tmp_path):
    n = node(); del n["may_mislead"]
    assert has(check(tmp_path, tree(n)), "n1", "may_mislead")


def test_blank_text_fields_rejected(tmp_path):
    errs = check(tmp_path, tree(node(question="  ", how_to_read="", verify_with=5)))
    assert has(errs, "n1", "question") and has(errs, "n1", "how_to_read") and has(errs, "n1", "verify_with")


def test_unknown_query_rejected(tmp_path):
    assert has(check(tmp_path, tree(node(query="q99"))), "n1", "q99")


def test_dangling_next_rejected(tmp_path):
    n = node(outcomes=[{"id": "o1", "label": "x", "next": "ghost", "close": None, "evidence": None}])
    assert has(check(tmp_path, tree(n)), "n1", "o1", "ghost")


def test_benign_close_requires_evidence(tmp_path):
    for ev in (None, "", "   \n"):
        n = node(outcomes=[{"id": "o1", "label": "x", "next": None, "close": "benign", "evidence": ev}])
        assert has(check(tmp_path, tree(n)), "n1", "o1", "evidence"), repr(ev)


def test_escalate_evidence_optional_and_allowed(tmp_path):
    n = node(outcomes=[{"id": "o1", "label": "x", "next": None, "close": "escalate", "evidence": "seen"}])
    assert check(tmp_path, tree(n)) == []


def test_missing_start_rejected(tmp_path):
    assert has(check(tmp_path, tree(start="nope")), "start", "nope")


def test_unreachable_node_rejected(tmp_path):
    assert has(check(tmp_path, tree(node(), node("orphan"))), "orphan", "unreachable")


def test_cycle_without_close_rejected(tmp_path):
    a = node("n1", outcomes=[{"id": "o1", "label": "x", "next": "n2", "close": None, "evidence": None}])
    b = node("n2", outcomes=[{"id": "o2", "label": "x", "next": "n1", "close": None, "evidence": None}])
    errs = check(tmp_path, tree(a, b))
    assert has(errs, "n1", "close") and has(errs, "n2", "close")


def test_cycle_with_exit_passes(tmp_path):
    a = node("n1", outcomes=[
        {"id": "o1", "label": "x", "next": "n2", "close": None, "evidence": None},
        {"id": "o3", "label": "y", "next": None, "close": "escalate", "evidence": None}])
    b = node("n2", outcomes=[{"id": "o2", "label": "x", "next": "n1", "close": None, "evidence": None}])
    assert check(tmp_path, tree(a, b)) == []


def test_duplicate_node_id_rejected(tmp_path):
    assert has(check(tmp_path, tree(node(), node())), "n1", "duplicate")


def test_duplicate_outcome_id_rejected(tmp_path):
    o = {"id": "o1", "label": "x", "next": None, "close": "escalate", "evidence": None}
    assert has(check(tmp_path, tree(node(outcomes=[o, dict(o)]))), "n1", "o1", "duplicate")


def test_outcome_with_both_next_and_close_rejected(tmp_path):
    n = node(outcomes=[{"id": "o1", "label": "x", "next": "n1", "close": "escalate", "evidence": None}])
    assert has(check(tmp_path, tree(n)), "n1", "o1", "exactly one")


def test_outcome_with_neither_rejected(tmp_path):
    n = node(outcomes=[{"id": "o1", "label": "x", "next": None, "close": None, "evidence": None}])
    assert has(check(tmp_path, tree(n)), "n1", "o1", "exactly one")


def test_invalid_close_value_rejected(tmp_path):
    n = node(outcomes=[{"id": "o1", "label": "x", "next": None, "close": "maybe", "evidence": None}])
    assert has(check(tmp_path, tree(n)), "n1", "o1", "close")


def test_missing_top_level_fields_rejected(tmp_path):
    errs = check(tmp_path, {"nodes": [node()]})
    assert has(errs, "alert") and has(errs, "title") and has(errs, "start")


def test_missing_file_returns_error(tmp_path):
    errs = validate_tree(tmp_path / "nope.yml", QIDS)
    assert errs and has(errs, "nope.yml")


def test_malformed_yaml_returns_error(tmp_path):
    assert check(tmp_path, "a: [unclosed") != []


def test_non_mapping_top_level_rejected(tmp_path):
    assert has(check(tmp_path, "- a\n- b\n"), "mapping")


def test_wrong_types_give_errors_not_exceptions(tmp_path):
    assert has(check(tmp_path, tree(nodes="x")), "nodes")
    assert has(check(tmp_path, tree(["notamap"])), "mapping")
    assert has(check(tmp_path, tree(node(outcomes="x"))), "n1", "outcomes")
    assert check(tmp_path, tree(node(outcomes=["x"]))) != []
    assert check(tmp_path, tree(node(id=["list"]))) != []
    assert check(tmp_path, tree(node(outcomes=[{"id": ["l"], "label": "x", "next": ["n1"]}]))) != []
    assert check(tmp_path, tree(start=["n1"])) != []
    assert check(tmp_path, tree(node(query=["q01"]))) != []


def test_shipped_tree_is_valid():
    from pipeline.record import load_queries
    root = Path(__file__).resolve().parent.parent
    ids = {q.id for q in load_queries(root / "queries")}
    assert validate_tree(root / "runbook/unfamiliar-signin/tree.yml", ids) == []


def test_cli_contract(tmp_path, capsys):
    from pipeline.__main__ import main
    good = tmp_path / "good.yml"; good.write_text(yaml.safe_dump(tree()))
    bad = tmp_path / "bad.yml"; bad.write_text(yaml.safe_dump(tree(node(query="zzz"))))
    assert main(["contract", str(good)]) == 0
    out = capsys.readouterr().out
    assert "ok" in out and str(good) in out
    assert main(["contract", str(good), str(bad)]) == 1
    assert f"{bad}:" in capsys.readouterr().out


def test_deeply_nested_yaml_gives_error(tmp_path):
    errs = check(tmp_path, "a: " + "[" * 5000)
    assert errs and has(errs, "tree.yml")


def test_bad_scalar_gives_error(tmp_path):
    errs = check(tmp_path, "alert: 2020-13-45\n")
    assert errs and has(errs, "tree.yml")


def test_long_chain_validates(tmp_path):
    n = 5000
    nodes = [node(f"n{i}", outcomes=[{"id": "o", "label": "x", "next": f"n{i+1}", "close": None,
                                       "evidence": None}]) for i in range(n - 1)]
    nodes.append(node(f"n{n-1}"))
    assert check(tmp_path, tree(*nodes, start="n0")) == []


def test_cli_hostile_file(tmp_path, capsys):
    from pipeline.__main__ import main
    bad = tmp_path / "hostile.yml"
    bad.write_text("a: " + "[" * 5000)
    assert main(["contract", str(bad)]) == 1
    assert f"{bad}:" in capsys.readouterr().out
