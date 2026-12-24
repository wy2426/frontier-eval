from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from frontiereval import store
from frontiereval.io import export_expert_dataset, export_run_jsonl, import_suite_jsonl
from frontiereval.runner import execute_run


SUITE = Path(__file__).resolve().parents[1] / "src" / "frontiereval" / "suites" / "smoke.jsonl"


def _openai_transport(answers: dict[str, str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        prompt = body["messages"][-1]["content"]
        text = answers.get(prompt)
        if text is None:
            return httpx.Response(500, json={"error": f"no fixture for prompt: {prompt}"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": text}}],
                "usage": {"prompt_tokens": 4, "completion_tokens": 2},
            },
        )

    return httpx.MockTransport(handler)


def test_import_and_run_records_provider_responses(db: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    suite = import_suite_jsonl(SUITE, name="smoke", db_path=db)
    tasks = store.list_tasks(suite["id"], db)
    answers = {
        tasks[0]["prompt"]: "323",
        tasks[1]["prompt"]: "0.875",
        tasks[2]["prompt"]: "B",
        tasks[3]["prompt"]: "photosynthesis",
        tasks[4]["prompt"]: '{"city": "Paris", "country": "France"}',
        tasks[5]["prompt"]: "ada@example.com",
    }
    model = store.create_model(
        "fixture-openai",
        "openai",
        "demo-model",
        base_url="https://example.test/v1",
        api_key_env="OPENAI_API_KEY",
        path=db,
    )
    run = store.create_run(suite["id"], model["id"], path=db)
    summary = execute_run(run["id"], db_path=db, transport=_openai_transport(answers))
    assert summary["run"]["status"] == "completed"
    assert summary["n_tasks"] == 6
    assert summary["n_errors"] == 0
    assert summary["n_passed"] == 6
    assert summary["mean_score"] == 1.0
    for result in summary["results"]:
        assert result["response"]
        assert result["raw"]["provider"] == "openai"
        assert result["passed"] is True
    board = store.suite_leaderboard(suite["id"], db)
    assert board[0]["passed"] == 6
    assert board[0]["n"] == 6


def test_wrong_answers_are_scored_as_failures(db: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    suite = import_suite_jsonl(SUITE, name="smoke", db_path=db)
    tasks = store.list_tasks(suite["id"], db)
    answers = {task["prompt"]: "wrong" for task in tasks}
    model = store.create_model(
        "fixture-openai",
        "openai",
        "demo-model",
        base_url="https://example.test/v1",
        api_key_env="OPENAI_API_KEY",
        path=db,
    )
    run = store.create_run(suite["id"], model["id"], path=db)
    summary = execute_run(run["id"], db_path=db, transport=_openai_transport(answers))
    assert summary["run"]["status"] == "completed"
    assert summary["n_passed"] == 0
    assert summary["mean_score"] == 0.0


def test_missing_key_fails_without_fabricating_scores(db: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    suite = import_suite_jsonl(SUITE, name="smoke", db_path=db)
    model = store.create_model(
        "fixture-openai",
        "openai",
        "demo-model",
        base_url="https://example.test/v1",
        api_key_env="OPENAI_API_KEY",
        path=db,
    )
    run = store.create_run(suite["id"], model["id"], path=db)
    summary = execute_run(run["id"], db_path=db)
    assert summary["run"]["status"] == "failed"
    assert summary["n_errors"] == 6
    assert summary["mean_score"] is None
    assert all(item["score"] is None for item in summary["results"])
    assert all(item["response"] is None for item in summary["results"])


def test_expert_export_only_includes_reviewed_accepts(db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    suite = store.create_suite("tiny", path=db)
    task = store.add_task(suite["id"], "Say yes", gold="yes", grader="exact", path=db)
    model = store.create_model(
        "fixture-openai",
        "openai",
        "demo-model",
        base_url="https://example.test/v1",
        api_key_env="OPENAI_API_KEY",
        path=db,
    )
    run = store.create_run(suite["id"], model["id"], path=db)
    execute_run(run["id"], db_path=db, transport=_openai_transport({"Say yes": "yes"}))
    result = store.list_results(run["id"], db)[0]
    store.add_annotation(result["id"], "ada", "correct", score=1.0, corrected_answer="yes", path=db)
    dest = tmp_path / "dataset.jsonl"
    count = export_expert_dataset(dest, db)
    assert count == 1
    row = json.loads(dest.read_text().splitlines()[0])
    assert row["answer"] == "yes"
    assert row["expert"] == "ada"
    export_path = tmp_path / "run.jsonl"
    assert export_run_jsonl(run["id"], export_path, db) == 1
    exported = json.loads(export_path.read_text().splitlines()[0])
    assert exported["response"] == "yes"
    assert exported["task_id"] == task["id"]


def test_suite_can_be_imported_twice(db: str):
    first = import_suite_jsonl(SUITE, name="smoke-a", db_path=db)
    second = import_suite_jsonl(SUITE, name="smoke-b", db_path=db)
    assert first["id"] != second["id"]
    assert len(store.list_tasks(first["id"], db)) == 6
    assert len(store.list_tasks(second["id"], db)) == 6
