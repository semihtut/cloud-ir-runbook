"""Bounded Author-Skeptic review loop."""
import pytest

from pipeline.loop import LoopResult, run_review_loop


def test_accepts_on_first_clean_review():
    calls = []

    def author(findings):
        calls.append(list(findings))
        return "draft-1"

    res = run_review_loop(author, lambda artifact: [])
    assert isinstance(res, LoopResult)
    assert res.accepted is True
    assert res.rounds == 1
    assert res.artifact == "draft-1"
    assert res.open_findings == []
    assert calls == [[]]


def test_stops_at_three_rounds_with_open_findings():
    res = run_review_loop(lambda f: "draft", lambda a: ["Important: n1 claim unsourced"])
    assert res.accepted is False
    assert res.rounds == 3
    assert res.open_findings == ["Important: n1 claim unsourced"]


def test_author_receives_previous_findings():
    received = []
    reviews = iter([["a", "b"], ["c"], []])

    def author(findings):
        received.append(list(findings))
        return f"draft-{len(received)}"

    res = run_review_loop(author, lambda artifact: next(reviews))
    assert received == [[], ["a", "b"], ["c"]]
    assert res.accepted is True
    assert res.rounds == 3
    assert res.artifact == "draft-3"


def test_reviewer_sees_each_artifact():
    seen = []

    def reviewer(artifact):
        seen.append(artifact)
        return ["x"] if len(seen) < 2 else []

    n = iter(["v1", "v2"])
    run_review_loop(lambda f: next(n), reviewer)
    assert seen == ["v1", "v2"]


def test_custom_max_rounds():
    res = run_review_loop(lambda f: "d", lambda a: ["x"], max_rounds=1)
    assert (res.accepted, res.rounds) == (False, 1)


@pytest.mark.parametrize("bad", [0, -1])
def test_max_rounds_below_one_rejected(bad):
    called = []
    with pytest.raises(ValueError):
        run_review_loop(lambda f: called.append(1) or "d", lambda a: [], max_rounds=bad)
    assert called == []


def test_author_error_propagates():
    def author(findings):
        raise RuntimeError("author failed")

    with pytest.raises(RuntimeError, match="author failed"):
        run_review_loop(author, lambda a: [])


def test_reviewer_error_propagates():
    def reviewer(artifact):
        raise RuntimeError("reviewer failed")

    with pytest.raises(RuntimeError, match="reviewer failed"):
        run_review_loop(lambda f: "d", reviewer)


def test_findings_are_copied():
    mine = ["keep me"]
    res = run_review_loop(lambda f: "d", lambda a: mine, max_rounds=1)
    mine.append("added later")
    mine[0] = "changed"
    assert res.open_findings == ["keep me"]


def test_author_cannot_mutate_stored_findings():
    reviewer_out = [["a"], ["b"], []]
    reviews = iter(reviewer_out)
    received = []

    def author(findings):
        received.append(list(findings))
        findings.append("scribble")
        return "d"

    res = run_review_loop(author, lambda a: next(reviews))
    assert received == [[], ["a"], ["b"]]  # scribbles never reach the next call
    assert reviewer_out[0] == ["a"] and reviewer_out[1] == ["b"]
    assert res.open_findings == []


def test_author_mutation_does_not_change_open_findings():
    def author(findings):
        findings.append("scribble")
        return "d"

    res = run_review_loop(author, lambda a: ["x"], max_rounds=2)
    assert res.open_findings == ["x"]


def test_exhaustion_call_counts():
    author_calls, reviewer_calls = [], []

    def author(findings):
        author_calls.append(list(findings))
        return f"draft-{len(author_calls)}"

    def reviewer(artifact):
        reviewer_calls.append(artifact)
        return [f"finding-{len(reviewer_calls)}"]

    res = run_review_loop(author, reviewer, max_rounds=3)
    assert len(author_calls) == 3
    assert len(reviewer_calls) == 3
    assert res.artifact == "draft-3"
    assert res.open_findings == ["finding-3"]
    assert (res.accepted, res.rounds) == (False, 3)


def test_single_round_call_counts():
    a, r = [], []
    res = run_review_loop(lambda f: a.append(1) or "d", lambda x: r.append(1) or ["x"], max_rounds=1)
    assert len(a) == 1 and len(r) == 1
    assert res.rounds == 1


def test_author_mutation_does_not_reach_reviewer_list():
    shared = ["x"]
    received = []

    def author(findings):
        received.append(list(findings))
        findings.append("scribble")
        return "d"

    res = run_review_loop(author, lambda a: shared, max_rounds=2)
    assert shared == ["x"]
    assert received == [[], ["x"]]
    assert res.open_findings == ["x"]
