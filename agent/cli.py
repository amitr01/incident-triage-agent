"""Run the graph over sample logs from the command line.

    python -m agent.cli samples/                 # all *.log in a folder
    python -m agent.cli samples/02_npe_discount.log --verbose
    python -m agent.cli samples/ --offline       # no API key needed (rules + templates)
    python -m agent.cli samples/ --json > out.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from agent.graph import build_graph


def load_logs(target: Path) -> list[Path]:
    if target.is_dir():
        return sorted(target.glob("*.log"))
    return [target]


def load_labels(paths: list[Path]) -> dict:
    labels_file = paths[0].parent / "labels.json" if paths else None
    if labels_file and labels_file.exists():
        return json.loads(labels_file.read_text())
    return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Triage error logs with the LangGraph agent")
    ap.add_argument("target", type=Path, help="a .log file or a folder of them")
    ap.add_argument("--offline", action="store_true", help="skip the LLM (rule-based classify, template analyze)")
    ap.add_argument("--verbose", "-v", action="store_true", help="print root cause and fix for each log")
    ap.add_argument("--json", action="store_true", help="print full final states as JSON")
    args = ap.parse_args(argv)

    paths = load_logs(args.target)
    if not paths:
        print(f"no .log files found at {args.target}", file=sys.stderr)
        return 1

    graph = build_graph(llm=None) if args.offline else build_graph()
    labels = load_labels(paths)
    results, correct, labelled = [], 0, 0

    if not args.json:
        print(f"{'file':32} {'parse':7} {'service':22} {'category':9} {'sev':4} {'expected':12} {'secs':>5}")
        print("-" * 98)

    for path in paths:
        t0 = time.perf_counter()
        state = graph.invoke({"raw_event": path.read_text(), "errors": []})
        secs = time.perf_counter() - t0
        results.append({"file": path.name, **state})

        exp = labels.get(path.name)
        mark = ""
        if exp:
            labelled += 1
            ok = state.get("category") == exp["category"] and state.get("severity") == exp["severity"]
            correct += ok
            mark = f"{'OK ' if ok else 'XX '}{exp['category']}/{exp['severity']}"

        if args.json:
            continue
        print(f"{path.name[:32]:32} {state.get('parse_method', '-'):7} {state.get('service', '-')[:22]:22} "
              f"{state.get('category', '-'):9} {state.get('severity', '-'):4} {mark:12} {secs:5.1f}")
        if args.verbose:
            print(f"    exception : {state.get('exception')}")
            print(f"    why       : {state.get('classification_reason')}")
            print(f"    root cause: {state.get('root_cause')}")
            for i, step in enumerate(state.get("proposed_fix") or [], 1):
                print(f"    fix {i}     : {step}")
            print()
        for err in state.get("errors") or []:
            print(f"    ! {err}")

    if args.json:
        print(json.dumps(results, indent=2, default=str))
    elif labelled:
        print("-" * 98)
        print(f"category+severity accuracy: {correct}/{labelled}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
