"""Adapters connect the harness to an agent. Anything with `.name` and `.run(prompt, workdir) -> dict` works."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class Adapter(Protocol):
    name: str

    def run(self, prompt: str, workdir: Path) -> dict:
        """Return at least: answer, tool_calls (list of names), stop_reason, usage {prompt_tokens, completion_tokens}, seconds."""


class GrokToolLoopAdapter:
    """Runs grok-tool-loop. `model` is an xAI model id, or `offline` / `offline-hasty` / `no-tools` for the offline stand-ins."""

    def __init__(self, model: str, max_steps: int = 8):
        from grok_tool_loop.__main__ import make_client  # imported lazily so the harness itself has no hard dependency
        self.model, self.max_steps, self._make = model, max_steps, make_client
        self.name = self._make(model).name

    def run(self, prompt: str, workdir: Path) -> dict:
        from grok_tool_loop import Agent
        from grok_tool_loop.tools import Workspace
        result = Agent(self._make(self.model), Workspace(workdir).registry(), max_steps=self.max_steps).run(prompt)
        return result.to_dict()


class CallableAdapter:
    """Wrap any function `fn(prompt, workdir) -> dict` (handy for tests and for other agent frameworks)."""

    def __init__(self, name: str, fn):
        self.name, self._fn = name, fn

    def run(self, prompt: str, workdir: Path) -> dict:
        return self._fn(prompt, workdir)
