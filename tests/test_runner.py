import json
from pathlib import Path

from agent_evals.__main__ import main
from agent_evals.adapters import CallableAdapter
from agent_evals.report import render
from agent_evals.runner import run_suite
from agent_evals.suite import Suite, Task

SUITE = Path(__file__).resolve().parents[1] / "suites" / "repo_qa.json"


def make_suite(tmp_path):
    (tmp_path / "fx").mkdir()
    (tmp_path / "fx" / "f.txt").write_text("hello")
    return Suite("t", tmp_path / "fx", [
        Task("a", "say hi", {"contains": ["hi"]}, ["x"]),
        Task("b", "read f.txt", {"contains": ["hello"], "tools_required": ["read_file"]}, ["y"]),
    ])


def test_fresh_fixture_copy_per_trial_and_flaky_metrics(tmp_path):
    seen, calls = [], {"n": 0}

    def agent(prompt, workdir):
        seen.append(workdir)
        (workdir / "scratch.txt").write_text("written by the agent")   # must not leak into the next trial
        assert not (workdir / "leak").exists()
        (workdir / "leak").write_text("x")
        calls["n"] += 1
        if prompt == "say hi":
            return {"answer": "hi" if calls["n"] % 2 else "nope", "tool_calls": [], "stop_reason": "answer",
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
        return {"answer": (workdir / "f.txt").read_text(), "tool_calls": ["read_file"], "stop_reason": "answer",
                "usage": {"prompt_tokens": 300, "completion_tokens": 40}}

    res = run_suite(make_suite(tmp_path), [CallableAdapter("fake", agent)], trials=2,
                    prices={"fake": {"input_per_mtok": 1.0, "output_per_mtok": 5.0}})
    s = res["models"]["fake"]["summary"]
    assert s["pass_rate"] == 0.75 and s["pass_at_k"] == 1.0 and s["pass_all_k"] == 0.5   # task a flaky, task b solid
    assert s["tool_precision"] == 1.0 and s["avg_tokens"] == 230
    assert abs(s["avg_cost_usd"] - (200 * 1 + 2 * 300 * 1 + 2 * 20 * 5 + 2 * 40 * 5) / 4 / 1e6) < 1e-12
    assert s["by_tag"] == {"x": 0.5, "y": 1.0}
    assert len(set(seen)) == 4 or not any(p.exists() for p in seen)   # temp dirs are cleaned up


def test_crashing_agent_is_a_failed_trial(tmp_path):
    def boom(prompt, workdir):
        raise RuntimeError("kaboom")
    res = run_suite(make_suite(tmp_path), [CallableAdapter("boom", boom)])
    s = res["models"]["boom"]["summary"]
    assert s["pass_rate"] == 0 and s["errors"] == 2
    assert "kaboom" in res["models"]["boom"]["tasks"][0]["trials"][0]["run"]["answer"]
    page = render(res)
    assert "Errors" in page and "pass@" not in page


def test_report_note_is_not_overwritten_by_task_notes(tmp_path):
    suite = make_suite(tmp_path)
    suite.tasks[1].note = "task-level note"
    page = render(run_suite(suite, [CallableAdapter("m", lambda p, w: {"answer": "hi", "tool_calls": [], "stop_reason": "answer"})]),
                  note="REPORT BANNER")
    assert '<div class="note">REPORT BANNER</div>' in page and '<div class="tnote">task-level note</div>' in page


def test_report_escapes_and_lists_models(tmp_path):
    def agent(prompt, workdir):
        return {"answer": "<img src=x onerror=alert(1)>", "tool_calls": [], "stop_reason": "answer"}
    page = render(run_suite(make_suite(tmp_path), [CallableAdapter("m<1>", agent)], trials=3))
    assert "<img src=x" not in page and "&lt;img" in page and "m&lt;1&gt;" in page and "pass@3" in page


def test_cli_end_to_end_with_offline_models(tmp_path, capsys):
    out, html = tmp_path / "r.json", tmp_path / "r.html"
    code = main(["run", str(SUITE), "-m", "offline", "-m", "no-tools", "-o", str(out), "--html", str(html), "--fail-under", "0.5"])
    data = json.loads(out.read_text())
    assert set(data["models"]) == {"offline-heuristic", "no-tools-baseline"}
    assert data["models"]["offline-heuristic"]["summary"]["pass_rate"] > data["models"]["no-tools-baseline"]["summary"]["pass_rate"]
    assert code == 1 and "below --fail-under" in capsys.readouterr().err      # the baseline drags the gate down
    assert "Leaderboard" in html.read_text()
    assert main(["report", str(out), "-o", str(tmp_path / "again.html")]) == 0
