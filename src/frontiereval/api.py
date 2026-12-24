from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from frontiereval import store
from frontiereval.config import data_dir
from frontiereval.db import init_db
from frontiereval.io import export_expert_dataset, export_run_jsonl, import_suite_jsonl
from frontiereval.runner import execute_run, summarize_run

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"
SUITES_DIR = PACKAGE_DIR / "suites"


class SuiteIn(BaseModel):
    name: str
    description: str = ""


class TaskIn(BaseModel):
    prompt: str
    gold: str | None = None
    grader: str = "exact"
    grader_config: dict[str, Any] = Field(default_factory=dict)
    rubric: str = ""
    domain: str = "general"
    difficulty: str = "medium"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModelIn(BaseModel):
    name: str
    provider: str
    model_id: str
    base_url: str | None = None
    api_key_env: str | None = None


class RunIn(BaseModel):
    suite_id: str
    model_id: str


class AnnotationIn(BaseModel):
    expert: str
    verdict: str
    score: float | None = None
    corrected_answer: str | None = None
    notes: str = ""


class ImportIn(BaseModel):
    path: str | None = None
    bundled: str | None = None
    name: str | None = None
    description: str = ""


def create_app(db: str | None = None) -> FastAPI:
    init_db(db)
    app = FastAPI(title="FrontierEval", version="0.1.0")
    app.state.db = db

    def db_path() -> str | None:
        return app.state.db

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "frontiereval"}

    @app.get("/api/suites")
    def api_list_suites() -> list[dict[str, Any]]:
        return store.list_suites(db_path())

    @app.post("/api/suites")
    def api_create_suite(body: SuiteIn) -> dict[str, Any]:
        return store.create_suite(body.name, body.description, db_path())

    @app.get("/api/suites/{suite_id}")
    def api_get_suite(suite_id: str) -> dict[str, Any]:
        suite = store.get_suite(suite_id, db_path())
        if suite is None:
            raise HTTPException(404, "suite not found")
        suite["tasks"] = store.list_tasks(suite_id, db_path())
        suite["leaderboard"] = store.suite_leaderboard(suite_id, db_path())
        return suite

    @app.post("/api/suites/{suite_id}/tasks")
    def api_add_task(suite_id: str, body: TaskIn) -> dict[str, Any]:
        try:
            return store.add_task(
                suite_id,
                body.prompt,
                gold=body.gold,
                grader=body.grader,
                grader_config=body.grader_config,
                rubric=body.rubric,
                domain=body.domain,
                difficulty=body.difficulty,
                metadata=body.metadata,
                path=db_path(),
            )
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/suites/import")
    def api_import_suite(body: ImportIn) -> dict[str, Any]:
        if body.bundled:
            path = SUITES_DIR / body.bundled
        elif body.path:
            path = Path(body.path)
        else:
            raise HTTPException(400, "provide bundled or path")
        if not path.exists():
            raise HTTPException(404, f"suite file not found: {path}")
        try:
            return import_suite_jsonl(
                path,
                name=body.name,
                description=body.description,
                db_path=db_path(),
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/bundled-suites")
    def api_bundled() -> list[dict[str, str]]:
        items = []
        if SUITES_DIR.exists():
            for path in sorted(SUITES_DIR.glob("*.jsonl")):
                items.append({"name": path.name, "path": str(path)})
        return items

    @app.get("/api/models")
    def api_list_models() -> list[dict[str, Any]]:
        return store.list_models(db_path())

    @app.post("/api/models")
    def api_create_model(body: ModelIn) -> dict[str, Any]:
        return store.create_model(
            body.name,
            body.provider,
            body.model_id,
            base_url=body.base_url,
            api_key_env=body.api_key_env,
            path=db_path(),
        )

    @app.get("/api/runs")
    def api_list_runs() -> list[dict[str, Any]]:
        return store.list_runs(db_path())

    @app.post("/api/runs")
    def api_create_run(body: RunIn) -> dict[str, Any]:
        try:
            run = store.create_run(body.suite_id, body.model_id, path=db_path())
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        try:
            summary = execute_run(run["id"], db_path=db_path())
        except Exception as exc:
            failed = store.get_run(run["id"], db_path())
            raise HTTPException(400, str(exc)) from exc
        return summary

    @app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str) -> dict[str, Any]:
        try:
            return summarize_run(run_id, db_path())
        except KeyError as exc:
            raise HTTPException(404, "run not found") from exc

    @app.get("/api/runs/{run_id}/export")
    def api_export_run(run_id: str) -> FileResponse:
        dest = data_dir() / "exports" / f"{run_id}.jsonl"
        try:
            export_run_jsonl(run_id, dest, db_path())
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        return FileResponse(dest, filename=f"{run_id}.jsonl", media_type="application/jsonl")

    @app.get("/api/review")
    def api_review_queue() -> list[dict[str, Any]]:
        return store.review_queue(db_path())

    @app.post("/api/results/{result_id}/annotations")
    def api_annotate(result_id: str, body: AnnotationIn) -> dict[str, Any]:
        try:
            return store.add_annotation(
                result_id,
                body.expert,
                body.verdict,
                score=body.score,
                corrected_answer=body.corrected_answer,
                notes=body.notes,
                path=db_path(),
            )
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/results/{result_id}/annotations")
    def api_list_annotations(result_id: str) -> list[dict[str, Any]]:
        return store.list_annotations(result_id, db_path())

    @app.get("/api/export/dataset")
    def api_export_dataset() -> FileResponse:
        dest = data_dir() / "exports" / "expert_dataset.jsonl"
        export_expert_dataset(dest, db_path())
        return FileResponse(dest, filename="expert_dataset.jsonl", media_type="application/jsonl")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
