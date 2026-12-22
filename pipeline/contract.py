"""Runbook content contract: validate a decision-tree YAML file."""
from __future__ import annotations

from pathlib import Path

import yaml

_NODE_TEXT = ("question", "how_to_read", "may_mislead", "verify_with")
_CLOSES = ("benign", "escalate")


def _blank(v) -> bool:
    return not isinstance(v, str) or not v.strip()


def _load(path: Path) -> tuple[dict | None, list[str]]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        return None, [f"{path}: cannot read file ({e})"]
    except Exception as e:  # YAMLError, ValueError (bad scalars), RecursionError (deep nesting)
        return None, [f"{path}: cannot parse ({type(e).__name__}: {str(e)[:200]})"]
    if not isinstance(data, dict):
        return None, [f"{path}: top level must be a mapping"]
    return data, []


def validate_tree(path: Path, query_ids: set[str]) -> list[str]:
    """Return contract violations for the tree at `path`; an empty list means valid."""
    data, errors = _load(path)
    if data is None:
        return errors
    for field in ("alert", "title", "start"):
        if _blank(data.get(field)):
            errors.append(f"top level: '{field}' must be a non-blank string")
    nodes = data.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        errors.append("top level: 'nodes' must be a non-empty list")
        return errors

    ids: set[str] = set()
    edges: dict[str, list[str]] = {}   # node id -> next ids
    closers: set[str] = set()          # node ids with a valid close outcome
    pending_next: list[tuple[str, str, str]] = []
    for idx, n in enumerate(nodes):
        if not isinstance(n, dict):
            errors.append(f"nodes[{idx}]: node must be a mapping")
            continue
        nid = n.get("id")
        if _blank(nid):
            errors.append(f"nodes[{idx}]: 'id' must be a non-blank string")
            continue
        if nid in ids:
            errors.append(f"{nid}: duplicate node id")
            continue
        ids.add(nid)
        edges[nid] = []
        for f in _NODE_TEXT:
            if _blank(n.get(f)):
                errors.append(f"{nid}: '{f}' must be a non-blank string")
        q = n.get("query")
        if q is not None and (not isinstance(q, str) or q not in query_ids):
            errors.append(f"{nid}: unknown query {q!r}")
        outs = n.get("outcomes")
        if not isinstance(outs, list) or not outs:
            errors.append(f"{nid}: 'outcomes' must be a non-empty list")
            continue
        seen: set[str] = set()
        for oi, o in enumerate(outs):
            if not isinstance(o, dict):
                errors.append(f"{nid}: outcomes[{oi}] must be a mapping")
                continue
            oid = o.get("id")
            if _blank(oid):
                errors.append(f"{nid}: outcomes[{oi}] 'id' must be a non-blank string")
                continue
            if oid in seen:
                errors.append(f"{nid}/{oid}: duplicate outcome id")
                continue
            seen.add(oid)
            where = f"{nid}/{oid}"
            if _blank(o.get("label")):
                errors.append(f"{where}: 'label' must be a non-blank string")
            nxt, close = o.get("next"), o.get("close")
            if (nxt is None) == (close is None):
                errors.append(f"{where}: needs exactly one of 'next' or 'close'")
            if nxt is not None:
                if not isinstance(nxt, str):
                    errors.append(f"{where}: 'next' must be a node id string")
                else:
                    pending_next.append((nid, oid, nxt))
                    edges[nid].append(nxt)
            if close is not None:
                if close not in _CLOSES:
                    errors.append(f"{where}: 'close' must be 'benign' or 'escalate', got {close!r}")
                else:
                    closers.add(nid)
                    if close == "benign" and _blank(o.get("evidence")):
                        errors.append(f"{where}: close 'benign' requires non-blank 'evidence'")

    for nid, oid, nxt in pending_next:
        if nxt not in ids:
            errors.append(f"{nid}/{oid}: next {nxt!r} does not exist")

    start = data.get("start")
    if not _blank(start) and start not in ids:
        errors.append(f"start: node {start!r} does not exist")
    elif not _blank(start):
        reached, stack = set(), [start]
        while stack:
            cur = stack.pop()
            if cur in reached:
                continue
            reached.add(cur)
            stack.extend(t for t in edges.get(cur, []) if t in ids)
        for nid in sorted(ids - reached):
            errors.append(f"{nid}: unreachable from start")

    # every node must be able to reach a closing outcome (rules out closeless cycles)
    can_close = set(closers)
    changed = True
    while changed:
        changed = False
        for nid, targets in edges.items():
            if nid not in can_close and any(t in can_close for t in targets):
                can_close.add(nid)
                changed = True
    for nid in sorted(ids - can_close):
        errors.append(f"{nid}: no path to a closing outcome (cycle without close)")
    return errors
