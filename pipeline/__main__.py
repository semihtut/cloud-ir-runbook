"""Pipeline CLI: python -m pipeline <generate|guard|record|contract|export-queries> ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pipeline import guard
from pipeline.contract import validate_tree
from pipeline.generate import generate, write_csv
from pipeline.record import DEFAULT_ENDPOINT, RecordError, load_queries, record
from pipeline.scenario import ScenarioError, load_scenario


def _cmd_generate(args: argparse.Namespace) -> int:
    try:
        scenario = load_scenario(Path(args.scenario))
    except ScenarioError as e:
        print(f"scenario error: {e}", file=sys.stderr)
        return 2
    write_csv(generate(scenario), Path(args.out_dir))
    return guard.main([str(args.out_dir)])


def _cmd_guard(args: argparse.Namespace) -> int:
    return guard.main([args.path] if args.path else [])


def _cmd_record(args: argparse.Namespace) -> int:
    queries_dir = Path(__file__).resolve().parent.parent / "queries"
    try:
        record(queries_dir, Path(args.logs_dir), Path(args.out_dir), args.endpoint)
    except RecordError as e:
        print(f"record error: {e}", file=sys.stderr)
        return 1
    return 0


def _cmd_contract(args: argparse.Namespace) -> int:
    queries_dir = Path(__file__).resolve().parent.parent / "queries"
    try:
        query_ids = {q.id for q in load_queries(queries_dir)}
    except RecordError as e:
        print(f"query error: {e}", file=sys.stderr)
        return 2
    failed = False
    for tree in args.trees:
        errors = validate_tree(Path(tree), query_ids)
        for e in errors:
            print(f"{tree}: {e}")
        if errors:
            failed = True
        else:
            print(f"{tree}: ok")
    return 1 if failed else 0


def _cmd_export_queries(args: argparse.Namespace) -> int:
    queries_dir = Path(__file__).resolve().parent.parent / "queries"
    try:
        queries = load_queries(queries_dir)
    except RecordError as e:
        print(f"query error: {e}", file=sys.stderr)
        return 2
    data = [
        {
            "id": q.id, "title": q.title, "why": q.why, "pivot_why": q.pivot_why,
            "inputs": [dict(i) for i in q.inputs], "how_to_read": q.how_to_read,
            "may_mislead": q.may_mislead, "adapt_note": q.adapt_note,
            "expects": {"tag": q.tag, "min_rows": q.min_rows}, "display_kql": q.display_kql,
        }
        for q in queries
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="write the four log CSVs, then run the guard on them")
    g.add_argument("scenario")
    g.add_argument("out_dir")
    g.set_defaults(func=_cmd_generate)
    c = sub.add_parser("guard", help="scan the repo (or a path) for real-looking data")
    c.add_argument("path", nargs="?")
    c.set_defaults(func=_cmd_guard)
    r = sub.add_parser("record", help="load the CSVs into Kustainer, run the fixed queries, store JSON")
    r.add_argument("logs_dir")
    r.add_argument("out_dir")
    r.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    r.set_defaults(func=_cmd_record)
    k = sub.add_parser("contract", help="validate runbook decision-tree files")
    k.add_argument("trees", nargs="+")
    k.set_defaults(func=_cmd_contract)
    e = sub.add_parser("export-queries", help="write query metadata and display KQL as JSON for the site")
    e.add_argument("out")
    e.set_defaults(func=_cmd_export_queries)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
