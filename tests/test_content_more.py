"""Every shipped tree satisfies the runbook contract and the review lessons that apply to all alerts."""
import json
import re
from pathlib import Path

import yaml

from pipeline.contract import validate_tree
from pipeline.record import load_queries

ROOT = Path(__file__).resolve().parent.parent
TREES = sorted(ROOT.glob("runbook/*/tree.yml"))
FIXTURES = ROOT / "site" / "tests" / "fixtures" / "results"
_TEXT = ("question", "how_to_read", "may_mislead", "verify_with")


def _cited(text: str) -> list[str]:
    return re.findall(r"source: (https://[^\s);,]+)", text)


def test_every_tree_is_valid():
    ids = {q.id for q in load_queries(ROOT / "queries")}
    assert len(TREES) >= 4
    for tree in TREES:
        assert validate_tree(tree, ids) == [], tree


def test_outcomes_route_differently_in_every_tree():
    for tree in TREES:
        for n in yaml.safe_load(tree.read_text(encoding="utf-8"))["nodes"]:
            nexts = [o["next"] for o in n["outcomes"] if o["next"] is not None]
            assert len(nexts) == len(set(nexts)), f"{tree.parent.name}/{n['id']}: two outcomes share a next"


def test_every_inline_citation_is_listed_in_the_readme():
    for tree in TREES:
        readme = (tree.parent / "README.md").read_text(encoding="utf-8")
        for n in yaml.safe_load(tree.read_text(encoding="utf-8"))["nodes"]:
            for field in _TEXT:
                for url in _cited(n[field]):
                    assert url in readme, f"{tree.parent.name}/{n['id']}.{field}: {url} not in README"


def test_fixture_results_meet_query_expectations():
    # A fixture with fewer rows than min_rows means the CI recording would fail on that query.
    for q in load_queries(ROOT / "queries"):
        f = FIXTURES / f"{q.id}.json"
        assert f.exists(), q.id
        assert json.loads(f.read_text(encoding="utf-8"))["rowCount"] >= q.min_rows, q.id
