from __future__ import annotations

from typing import Any, Callable

import httpx

from frontiereval import store
from frontiereval.db import utcnow
from frontiereval.graders import GradeError, grade
from frontiereval.providers import CompletionRequest, Provider, ProviderError, build_provider

SYSTEM_PROMPT = (
    "You are being evaluated. Follow the task instructions exactly. "
    "If the task asks for a specific format, use that format and nothing else."
)


def execute_run(
    run_id: str,
    *,
    db_path: str | None = None,
    transport: httpx.BaseTransport | None = None,
    provider_factory: Callable[..., Provider] | None = None,
    scripted_answers: dict[str, str] | None = None,
) -> dict[str, Any]:
    run = store.get_run(run_id, db_path)
    if run is None:
        raise KeyError(f"run not found: {run_id}")
    model = store.get_model(run["model_id"], db_path)
    if model is None:
        raise KeyError(f"model not found: {run['model_id']}")
    tasks = store.list_tasks(run["suite_id"], db_path)
    if not tasks:
        store.update_run(run_id, db_path, status="failed", error="suite has no tasks", finished_at=utcnow())
        raise ValueError("suite has no tasks")

    store.update_run(run_id, db_path, status="running", started_at=utcnow(), error=None)
    factory = provider_factory or build_provider
    try:
        provider = factory(
            model["provider"],
            base_url=model.get("base_url"),
            api_key_env=model.get("api_key_env"),
            transport=transport,
            scripted_answers=scripted_answers,
        )
    except TypeError:
        provider = factory(
            model["provider"],
            base_url=model.get("base_url"),
            api_key_env=model.get("api_key_env"),
            transport=transport,
        )
    except ProviderError as exc:
        store.update_run(run_id, db_path, status="failed", error=str(exc), finished_at=utcnow())
        raise

    failures = 0
    for task in tasks:
        try:
            completion = provider.complete(
                CompletionRequest(
                    prompt=task["prompt"],
                    model_id=model["model_id"],
                    system=SYSTEM_PROMPT,
                )
            )
            try:
                graded = grade(
                    task["grader"],
                    completion.text,
                    task.get("gold"),
                    task.get("grader_config") or {},
                )
            except GradeError as exc:
                graded = {
                    "score": None,
                    "passed": None,
                    "grader": task["grader"],
                    "detail": str(exc),
                }
            store.insert_result(
                run_id,
                task["id"],
                response=completion.text,
                score=graded.get("score"),
                passed=graded.get("passed"),
                grader_output=graded,
                latency_ms=completion.latency_ms,
                prompt_tokens=completion.prompt_tokens,
                completion_tokens=completion.completion_tokens,
                error=None,
                raw={
                    "provider": completion.provider,
                    "model_id": completion.model_id,
                    "response": completion.raw,
                },
                path=db_path,
            )
        except ProviderError as exc:
            failures += 1
            store.insert_result(
                run_id,
                task["id"],
                response=None,
                score=None,
                passed=None,
                grader_output={"detail": "provider error; not graded"},
                latency_ms=None,
                prompt_tokens=None,
                completion_tokens=None,
                error=str(exc),
                raw={"status_code": exc.status_code, "body": exc.body},
                path=db_path,
            )

    status = "failed" if failures == len(tasks) else "completed"
    error = None if failures == 0 else f"{failures} of {len(tasks)} tasks failed at the provider"
    store.update_run(run_id, db_path, status=status, error=error, finished_at=utcnow())
    return summarize_run(run_id, db_path)


def summarize_run(run_id: str, db_path: str | None = None) -> dict[str, Any]:
    run = store.get_run(run_id, db_path)
    if run is None:
        raise KeyError(run_id)
    results = store.list_results(run_id, db_path)
    scored = [item for item in results if item.get("score") is not None]
    passed = [item for item in results if item.get("passed") is True]
    errors = [item for item in results if item.get("error")]
    mean = sum(item["score"] for item in scored) / len(scored) if scored else None
    return {
        "run": run,
        "n_tasks": len(results),
        "n_scored": len(scored),
        "n_passed": len(passed),
        "n_errors": len(errors),
        "mean_score": mean,
        "results": results,
    }
