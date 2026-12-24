from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from frontiereval.api import create_app


def test_health_and_suite_workflow(db: str):
    client = TestClient(create_app(db))
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/").status_code == 200

    suite = client.post("/api/suites", json={"name": "demo", "description": "api"}).json()
    task = client.post(
        f"/api/suites/{suite['id']}/tasks",
        json={"prompt": "2+2?", "gold": "4", "grader": "numeric"},
    ).json()
    assert task["gold"] == "4"

    imported = client.post("/api/suites/import", json={"bundled": "smoke.jsonl", "name": "bundled smoke"}).json()
    assert imported["task_count"] == 6

    model = client.post(
        "/api/models",
        json={"name": "local", "provider": "openai", "model_id": "demo", "api_key_env": "OPENAI_API_KEY"},
    ).json()
    listed = client.get("/api/suites").json()
    assert len(listed) >= 2
    detail = client.get(f"/api/suites/{suite['id']}").json()
    assert len(detail["tasks"]) == 1
    assert model["provider"] == "openai"


def test_live_run_without_key_returns_error_and_ungraded_results(db: str, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = TestClient(create_app(db))
    suite = client.post("/api/suites/import", json={"bundled": "smoke.jsonl"}).json()
    model = client.post(
        "/api/models",
        json={"name": "openai", "provider": "openai", "model_id": "gpt-4.1-mini", "api_key_env": "OPENAI_API_KEY"},
    ).json()
    response = client.post("/api/runs", json={"suite_id": suite["id"], "model_id": model["id"]})
    # The runner records provider failures instead of inventing scores. The API
    # still returns the completed summary when execute_run finishes.
    assert response.status_code == 200
    body = response.json()
    assert body["run"]["status"] == "failed"
    assert body["mean_score"] is None
    assert body["n_errors"] == 6
    run_id = body["run"]["id"]
    exported = client.get(f"/api/runs/{run_id}/export")
    assert exported.status_code == 200
    assert "API key is missing" in exported.text


def test_review_and_dataset_export(db: str, tmp_path: Path):
    client = TestClient(create_app(db))
    suite = client.post("/api/suites", json={"name": "review"}).json()
    client.post(
        f"/api/suites/{suite['id']}/tasks",
        json={"prompt": "Capital of France?", "gold": "Paris", "grader": "exact"},
    )
    # Insert a result through a failed live run so review has a real stored row.
    model = client.post(
        "/api/models",
        json={"name": "openai", "provider": "openai", "model_id": "gpt", "api_key_env": "MISSING_KEY_FOR_TEST"},
    ).json()
    run = client.post("/api/runs", json={"suite_id": suite["id"], "model_id": model["id"]}).json()
    result_id = run["results"][0]["id"]
    queue = client.get("/api/review").json()
    assert any(item["id"] == result_id for item in queue)
    annotation = client.post(
        f"/api/results/{result_id}/annotations",
        json={"expert": "ada", "verdict": "reject", "notes": "no model response"},
    ).json()
    assert annotation["verdict"] == "reject"
    exported = client.get("/api/export/dataset")
    assert exported.status_code == 200
