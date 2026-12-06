"""Run every task × model × trial in a fresh copy of the fixture, score it, and aggregate."""

from __future__ import annotations

import datetime as dt
import shutil
import statistics
import tempfile
import time
import traceback
from pathlib import Path

from .checks import as_dicts, evaluate, tool_scores
from .suite import Suite


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None


def run_one(adapter, task, fixture: Path | None) -> dict:
    with tempfile.TemporaryDirectory(prefix="agent-evals-") as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(fixture, work) if fixture else work.mkdir()
        t0 = time.perf_counter()
        try:
            run = adapter.run(task.prompt, work)
        except Exception as exc:  # a crashing agent is a failed trial, not a crashed eval
            run = {"answer": f"(adapter crashed: {type(exc).__name__}: {exc})", "tool_calls": [], "stop_reason": "crash",
                   "error": traceback.format_exc(limit=3)}
        run.setdefault("seconds", time.perf_counter() - t0)
    checks = evaluate(task.checks, run)
    # tool precision/recall only make sense when the task says which tools it needs
    precision, recall = (tool_scores(task.checks["tools_required"], run.get("tool_calls", []))
                         if "tools_required" in task.checks else (None, None))
    return {"passed": all(c.passed for c in checks), "checks": as_dicts(checks), "tool_precision": precision,
            "tool_recall": recall, "run": run}


def summarize(tasks: list[dict], prices: dict | None) -> dict:
    trials = [tr for t in tasks for tr in t["trials"]]
    usage = [tr["run"].get("usage") or {} for tr in trials]
    pin, pout = [u.get("prompt_tokens", 0) for u in usage], [u.get("completion_tokens", 0) for u in usage]
    cost = None
    if prices:
        cost = _mean([(i * prices["input_per_mtok"] + o * prices["output_per_mtok"]) / 1e6 for i, o in zip(pin, pout)])
    by_tag: dict[str, list[bool]] = {}
    for t in tasks:
        for tag in t["tags"] or ["untagged"]:
            by_tag.setdefault(tag, []).extend(tr["passed"] for tr in t["trials"])
    return {
        "pass_rate": _mean([tr["passed"] for tr in trials]),                 # share of all trials that passed
        "pass_at_k": _mean([any(tr["passed"] for tr in t["trials"]) for t in tasks]),   # task solved at least once
        "pass_all_k": _mean([all(tr["passed"] for tr in t["trials"]) for t in tasks]),  # task solved every time (consistency)
        "tool_precision": _mean([tr["tool_precision"] for tr in trials]),
        "tool_recall": _mean([tr["tool_recall"] for tr in trials]),
        "avg_tool_calls": _mean([len(tr["run"].get("tool_calls", [])) for tr in trials]),
        "avg_tokens": _mean([i + o for i, o in zip(pin, pout)]),
        "avg_seconds": _mean([tr["run"].get("seconds", 0) for tr in trials]),
        "avg_cost_usd": cost,
        "by_tag": {k: _mean(v) for k, v in sorted(by_tag.items())},
        "errors": sum(tr["run"].get("stop_reason") in ("crash", "model_error") for tr in trials),
    }


def run_suite(suite: Suite, adapters: list, trials: int = 1, prices: dict | None = None, progress=None) -> dict:
    progress = progress or (lambda *a: None)
    models = {}
    for ad in adapters:
        tasks = []
        for task in suite.tasks:
            res = [run_one(ad, task, suite.fixture) for _ in range(trials)]
            progress(ad.name, task.id, res)
            tasks.append({"id": task.id, "prompt": task.prompt, "tags": task.tags, "note": task.note, "trials": res})
        models[ad.name] = {"summary": summarize(tasks, (prices or {}).get(ad.name)), "tasks": tasks}
    return {"suite": suite.name, "description": suite.description, "trials": trials,
            "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "models": models}
