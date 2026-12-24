from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from frontiereval import store


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                item = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON") from exc
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_no}: expected a JSON object")
            items.append(item)
    return items


def import_suite_jsonl(
    path: Path,
    *,
    name: str | None = None,
    description: str = "",
    db_path: str | None = None,
) -> dict[str, Any]:
    items = load_jsonl(path)
    if not items:
        raise ValueError(f"{path} contains no tasks")
    suite = store.create_suite(name or path.stem, description or f"Imported from {path.name}", db_path)
    for item in items:
        prompt = item.get("prompt")
        if not prompt:
            raise ValueError("each task must include a prompt")
        metadata = dict(item.get("metadata") or {})
        if item.get("id"):
            metadata.setdefault("source_id", item["id"])
        store.add_task(
            suite["id"],
            prompt,
            gold=item.get("gold"),
            grader=item.get("grader", "exact"),
            grader_config=item.get("grader_config") or {},
            rubric=item.get("rubric", ""),
            domain=item.get("domain", "general"),
            difficulty=item.get("difficulty", "medium"),
            metadata=metadata,
            path=db_path,
        )
    suite["task_count"] = len(items)
    return suite


def dump_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    count = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def export_run_jsonl(run_id: str, dest: Path, db_path: str | None = None) -> int:
    run = store.get_run(run_id, db_path)
    if run is None:
        raise KeyError(f"run not found: {run_id}")
    rows = []
    for result in store.list_results(run_id, db_path):
        rows.append(
            {
                "run_id": run_id,
                "suite_id": run["suite_id"],
                "model_name": run["model_name"],
                "provider": run["provider"],
                "provider_model_id": run["provider_model_id"],
                "task_id": result["task_id"],
                "prompt": result["prompt"],
                "gold": result["gold"],
                "response": result["response"],
                "score": result["score"],
                "passed": result["passed"],
                "grader": result["grader"],
                "grader_output": result["grader_output"],
                "error": result["error"],
                "latency_ms": result["latency_ms"],
                "prompt_tokens": result["prompt_tokens"],
                "completion_tokens": result["completion_tokens"],
            }
        )
    return dump_jsonl(dest, rows)


def export_expert_dataset(dest: Path, db_path: str | None = None) -> int:
    """Export accepted or corrected expert annotations as a production dataset.

    Only items an expert actually reviewed are included. Model scores are
    preserved as recorded; they are never rewritten.
    """
    rows = []
    for annotation in store.list_annotations(path=db_path):
        if annotation["verdict"] not in {"accept", "correct"}:
            continue
        result = store.get_result(annotation["result_id"], db_path)
        if result is None:
            continue
        answer = annotation.get("corrected_answer") or result.get("gold") or result.get("response")
        rows.append(
            {
                "task_id": result["task_id"],
                "prompt": result["prompt"],
                "answer": answer,
                "source_response": result.get("response"),
                "expert": annotation["expert"],
                "verdict": annotation["verdict"],
                "expert_score": annotation.get("score"),
                "notes": annotation.get("notes"),
                "domain": result.get("domain"),
                "original_gold": result.get("gold"),
                "model_score": result.get("score"),
            }
        )
    return dump_jsonl(dest, rows)
