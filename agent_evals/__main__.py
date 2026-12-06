"""CLI.

    agent-evals run suites/repo_qa.json -m grok-4 -m offline --trials 3 -o results.json --html report.html --fail-under 0.8
    agent-evals report results.json -o report.html
"""

from __future__ import annotations

import argparse
import json
import sys

from .adapters import GrokToolLoopAdapter
from .report import render, render_file
from .runner import run_suite
from .suite import load_suite


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="agent-evals")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a suite against one or more models")
    r.add_argument("suite")
    r.add_argument("-m", "--model", action="append", required=True,
                   help="xAI model id (needs XAI_API_KEY) or offline / offline-hasty / no-tools; repeat to compare")
    r.add_argument("--trials", type=int, default=1, help="runs per task, for pass@k and consistency")
    r.add_argument("--max-steps", type=int, default=8)
    r.add_argument("--prices", help='JSON: {"model": {"input_per_mtok": 0.0, "output_per_mtok": 0.0}} to estimate cost')
    r.add_argument("-o", "--out", default="results.json")
    r.add_argument("--html", help="also write the HTML report here")
    r.add_argument("--note", default="", help="HTML note shown at the top of the report")
    r.add_argument("--compact", action="store_true", help="list individual checks only for failing trials")
    r.add_argument("--fail-under", type=float, help="exit 1 if any model's pass rate is below this (for CI)")
    p = sub.add_parser("report", help="render an existing results file")
    p.add_argument("results")
    p.add_argument("-o", "--out", default="report.html")
    p.add_argument("--note", default="")
    p.add_argument("--compact", action="store_true", help="list individual checks only for failing trials")
    a = ap.parse_args(argv)

    if a.cmd == "report":
        render_file(a.results, a.out, a.note, a.compact)
        print(f"wrote {a.out}")
        return 0

    suite = load_suite(a.suite)
    adapters = [GrokToolLoopAdapter(m, max_steps=a.max_steps) for m in a.model]
    prices = json.load(open(a.prices)) if a.prices else None

    def progress(model, task_id, trials):
        marks = "".join("✓" if t["passed"] else "✗" for t in trials)
        print(f"  {model:<22} {task_id:<22} {marks}", file=sys.stderr)

    results = run_suite(suite, adapters, trials=a.trials, prices=prices, progress=progress)
    json.dump(results, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
    if a.html:
        open(a.html, "w", encoding="utf-8").write(render(results, a.note, a.compact))
    print(f"\n{'model':<22} {'pass':>6} {'tools':>6} {'tokens':>8}")
    worst = 1.0
    for name, m in results["models"].items():
        s = m["summary"]
        worst = min(worst, s["pass_rate"] or 0)
        print(f"{name:<22} {s['pass_rate'] * 100:>5.0f}% {s['avg_tool_calls']:>6.1f} {s['avg_tokens']:>8.0f}")
    print(f"\nwrote {a.out}" + (f" and {a.html}" if a.html else ""))
    if a.fail_under is not None and worst < a.fail_under:
        print(f"FAIL: pass rate {worst:.0%} is below --fail-under {a.fail_under:.0%}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
