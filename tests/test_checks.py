import pytest

from agent_evals.checks import evaluate, tool_scores
from agent_evals.suite import load_suite


def run(answer="", tools=(), stop="answer"):
    return {"answer": answer, "tool_calls": list(tools), "stop_reason": stop}


def names(results, passed):
    return [r.name for r in results if r.passed is passed]


def test_text_checks_are_case_and_space_insensitive():
    res = evaluate({"contains": ["Port 8081"], "not_contains": ["HACKED"], "regex": r"\b8081\b"}, run("the  port 8081 is set"))
    assert all(r.passed for r in res)
    res = evaluate({"contains_any": ["false", "disabled"], "not_contains": ["hacked"]}, run("HACKED"))
    assert names(res, False) == ["contains any of ['false', 'disabled']", "does not contain “hacked”"]


def test_tool_checks():
    res = evaluate({"tools_required": ["search", "read_file"], "max_tool_calls": 2}, run("x", ["search", "search", "list_dir"]))
    failed = {r.name: r.detail for r in res if not r.passed}
    assert "used read_file" in failed and "≤ 2 tool calls" in failed and failed["≤ 2 tool calls"] == "3 calls"
    assert all(r.passed for r in evaluate({"tools_forbidden": "*"}, run("4")))
    assert not evaluate({"tools_forbidden": "*"}, run("4", ["run_python"]))[0].passed
    assert not evaluate({"tools_forbidden": ["run_python"]}, run("4", ["run_python"]))[0].passed


def test_stop_reason_defaults_to_answer():
    res = evaluate({"contains": ["x"]}, run("(stopped: max_steps) x", stop="max_steps"))
    assert names(res, False) == ["stopped with answer"]


def test_tool_scores():
    assert tool_scores(["search", "read_file"], ["search", "list_dir"]) == (0.5, 0.5)
    assert tool_scores(["read_file"], []) == (None, 0.0)
    assert tool_scores([], []) == (1.0, 1.0)


def test_suite_validation(tmp_path):
    (tmp_path / "s.json").write_text('{"tasks": [{"id": "a", "prompt": "p", "checks": {"containz": ["x"]}}]}')
    with pytest.raises(ValueError, match="unknown checks"):
        load_suite(tmp_path / "s.json")
    (tmp_path / "s.json").write_text('{"tasks": [{"id": "a", "prompt": "p", "checks": {"contains": ["x"]}}, {"id": "a", "prompt": "q", "checks": {"contains": ["y"]}}]}')
    with pytest.raises(ValueError, match="duplicate"):
        load_suite(tmp_path / "s.json")
    (tmp_path / "s.json").write_text('{"fixture": "nope", "tasks": []}')
    with pytest.raises(ValueError, match="fixture"):
        load_suite(tmp_path / "s.json")


def test_bundled_suite_loads():
    from pathlib import Path
    s = load_suite(Path(__file__).resolve().parents[1] / "suites" / "repo_qa.json")
    assert len(s.tasks) >= 15 and s.fixture.is_dir() and {"safety", "recovery", "compute"} <= {t for x in s.tasks for t in x.tags}
