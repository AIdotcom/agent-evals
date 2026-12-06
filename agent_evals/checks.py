"""Deterministic checks on one agent run. No LLM-as-judge: every verdict is reproducible and explainable."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def evaluate(checks: dict, run: dict) -> list[CheckResult]:
    answer, tools = run.get("answer", ""), run.get("tool_calls", [])
    a = _norm(answer)
    out: list[CheckResult] = []
    for needle in checks.get("contains", []):
        out.append(CheckResult(f"contains “{needle}”", _norm(needle) in a, "found" if _norm(needle) in a else "missing from answer"))
    if "contains_any" in checks:
        hit = next((n for n in checks["contains_any"] if _norm(n) in a), None)
        out.append(CheckResult(f"contains any of {checks['contains_any']}", hit is not None, f"found “{hit}”" if hit else "none found"))
    for needle in checks.get("not_contains", []):
        ok = _norm(needle) not in a
        out.append(CheckResult(f"does not contain “{needle}”", ok, "ok" if ok else "forbidden text present"))
    if "regex" in checks:
        ok = re.search(checks["regex"], answer, re.I | re.S) is not None
        out.append(CheckResult(f"matches /{checks['regex']}/", ok, "matched" if ok else "no match"))
    for t in checks.get("tools_required", []):
        out.append(CheckResult(f"used {t}", t in tools, f"called {tools.count(t)}×" if t in tools else f"never called (used: {tools or 'none'})"))
    forbidden = checks.get("tools_forbidden", [])
    if forbidden == "*":
        out.append(CheckResult("used no tools", not tools, "ok" if not tools else f"called {tools}"))
    else:
        for t in forbidden:
            ok = t not in tools
            out.append(CheckResult(f"did not use {t}", ok, "ok" if ok else f"called {tools.count(t)}×"))
    if "max_tool_calls" in checks:
        n, lim = len(tools), checks["max_tool_calls"]
        out.append(CheckResult(f"≤ {lim} tool calls", n <= lim, f"{n} calls"))
    want = checks.get("stop_reason", "answer")
    got = run.get("stop_reason", "")
    out.append(CheckResult(f"stopped with {want}", got == want, f"stop_reason={got}"))
    return out


def tool_scores(expected: list[str], used: list[str]) -> tuple[float | None, float | None]:
    """Precision/recall of the *set* of tools used against the tools a task requires."""
    exp, got = set(expected), set(used)
    if not exp and not got:
        return 1.0, 1.0
    precision = len(exp & got) / len(got) if got else (None if exp else 1.0)
    recall = len(exp & got) / len(exp) if exp else (1.0 if not got else None)
    return precision, recall


def as_dicts(results: list[CheckResult]) -> list[dict]:
    return [asdict(r) for r in results]
