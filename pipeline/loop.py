"""Bounded Author-Skeptic review loop (build-time harness primitive, max 3 rounds by default)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass
class LoopResult:
    accepted: bool
    rounds: int
    artifact: str
    open_findings: list[str]


def run_review_loop(
    author: Callable[[list[str]], str],
    reviewer: Callable[[str], list[str]],
    max_rounds: int = 3,
) -> LoopResult:
    """Alternate author and reviewer until a review has no findings or max_rounds is used up.

    The first author call gets []; later calls get a copy of the previous round's findings.
    Exceptions from author or reviewer propagate. Returned findings are copies.
    """
    if max_rounds < 1:
        raise ValueError(f"max_rounds must be at least 1, got {max_rounds}")
    findings: list[str] = []
    artifact = ""
    for round_no in range(1, max_rounds + 1):
        artifact = author(list(findings))
        findings = list(reviewer(artifact))
        if not findings:
            return LoopResult(True, round_no, artifact, [])
    return LoopResult(False, max_rounds, artifact, list(findings))
