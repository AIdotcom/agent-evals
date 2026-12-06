"""Eval suites are plain JSON: a fixture folder plus a list of tasks with checks."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

KNOWN_CHECKS = {"contains", "contains_any", "not_contains", "regex", "tools_required", "tools_forbidden", "max_tool_calls", "stop_reason"}


@dataclass
class Task:
    id: str
    prompt: str
    checks: dict
    tags: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class Suite:
    name: str
    fixture: Path | None
    tasks: list[Task]
    description: str = ""


def load_suite(path: str | Path) -> Suite:
    path = Path(path)
    data = json.loads(path.read_text("utf-8"))
    fixture = (path.parent / data["fixture"]).resolve() if data.get("fixture") else None
    if fixture is not None and not fixture.is_dir():
        raise ValueError(f"fixture folder not found: {fixture}")
    tasks, ids = [], set()
    for t in data["tasks"]:
        if t["id"] in ids:
            raise ValueError(f"duplicate task id: {t['id']}")
        unknown = set(t.get("checks", {})) - KNOWN_CHECKS
        if unknown:
            raise ValueError(f"task {t['id']}: unknown checks {sorted(unknown)}")
        if not t.get("checks"):
            raise ValueError(f"task {t['id']}: needs at least one check")
        ids.add(t["id"])
        tasks.append(Task(t["id"], t["prompt"], t["checks"], t.get("tags", []), t.get("note", "")))
    return Suite(data.get("name", path.stem), fixture, tasks, data.get("description", ""))
