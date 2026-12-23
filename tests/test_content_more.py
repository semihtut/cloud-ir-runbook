"""Every shipped tree satisfies the runbook contract."""
from pathlib import Path

from pipeline.contract import validate_tree
from pipeline.record import load_queries

ROOT = Path(__file__).resolve().parent.parent


def test_every_tree_is_valid():
    ids = {q.id for q in load_queries(ROOT / "queries")}
    trees = sorted(ROOT.glob("runbook/*/tree.yml"))
    assert len(trees) >= 4
    for tree in trees:
        assert validate_tree(tree, ids) == [], tree
