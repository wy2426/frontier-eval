from __future__ import annotations

import json
from typing import Any

from frontiereval.db import new_id, row_to_dict, rows_to_dicts, session, utcnow


def create_suite(name: str, description: str = "", path: str | None = None) -> dict[str, Any]:
    suite_id = new_id("suite")
    with session(path) as conn:
        conn.execute(
            "INSERT INTO suites (id, name, description, created_at) VALUES (?, ?, ?, ?)",
            (suite_id, name, description, utcnow()),
        )
        row = conn.execute("SELECT * FROM suites WHERE id = ?", (suite_id,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def list_suites(path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute(
            """
            SELECT s.*, COUNT(t.id) AS task_count
            FROM suites s
            LEFT JOIN tasks t ON t.suite_id = s.id
            GROUP BY s.id
            ORDER BY s.created_at DESC
            """
        ).fetchall()
    return rows_to_dicts(rows)


def get_suite(suite_id: str, path: str | None = None) -> dict[str, Any] | None:
    with session(path) as conn:
        row = conn.execute("SELECT * FROM suites WHERE id = ?", (suite_id,)).fetchone()
    return row_to_dict(row)


def add_task(
    suite_id: str,
    prompt: str,
    *,
    gold: str | None = None,
    grader: str = "exact",
    grader_config: dict[str, Any] | None = None,
    rubric: str = "",
    domain: str = "general",
    difficulty: str = "medium",
    metadata: dict[str, Any] | None = None,
    task_id: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    tid = task_id or new_id("task")
    with session(path) as conn:
        suite = conn.execute("SELECT id FROM suites WHERE id = ?", (suite_id,)).fetchone()
        if suite is None:
            raise KeyError(f"suite not found: {suite_id}")
        conn.execute(
            """
            INSERT INTO tasks (
                id, suite_id, prompt, gold, grader, grader_config, rubric,
                domain, difficulty, metadata, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tid,
                suite_id,
                prompt,
                gold,
                grader,
                json.dumps(grader_config or {}),
                rubric,
                domain,
                difficulty,
                json.dumps(metadata or {}),
                utcnow(),
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def list_tasks(suite_id: str, path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE suite_id = ? ORDER BY created_at ASC",
            (suite_id,),
        ).fetchall()
    return rows_to_dicts(rows)


def get_task(task_id: str, path: str | None = None) -> dict[str, Any] | None:
    with session(path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return row_to_dict(row)


def create_model(
    name: str,
    provider: str,
    model_id: str,
    *,
    base_url: str | None = None,
    api_key_env: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    mid = new_id("model")
    with session(path) as conn:
        conn.execute(
            """
            INSERT INTO models (id, name, provider, model_id, base_url, api_key_env, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (mid, name, provider, model_id, base_url, api_key_env, utcnow()),
        )
        row = conn.execute("SELECT * FROM models WHERE id = ?", (mid,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def list_models(path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute("SELECT * FROM models ORDER BY created_at DESC").fetchall()
    return rows_to_dicts(rows)


def get_model(model_pk: str, path: str | None = None) -> dict[str, Any] | None:
    with session(path) as conn:
        row = conn.execute("SELECT * FROM models WHERE id = ?", (model_pk,)).fetchone()
    return row_to_dict(row)


def create_run(
    suite_id: str,
    model_pk: str,
    *,
    judge_model_id: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    run_id = new_id("run")
    with session(path) as conn:
        if conn.execute("SELECT id FROM suites WHERE id = ?", (suite_id,)).fetchone() is None:
            raise KeyError(f"suite not found: {suite_id}")
        if conn.execute("SELECT id FROM models WHERE id = ?", (model_pk,)).fetchone() is None:
            raise KeyError(f"model not found: {model_pk}")
        conn.execute(
            """
            INSERT INTO runs (id, suite_id, model_id, status, judge_model_id, created_at)
            VALUES (?, ?, ?, 'queued', ?, ?)
            """,
            (run_id, suite_id, model_pk, judge_model_id, utcnow()),
        )
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def update_run(run_id: str, path: str | None = None, **fields: Any) -> dict[str, Any]:
    if not fields:
        run = get_run(run_id, path)
        if run is None:
            raise KeyError(run_id)
        return run
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [run_id]
    with session(path) as conn:
        conn.execute(f"UPDATE runs SET {assignments} WHERE id = ?", values)
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise KeyError(run_id)
    return row_to_dict(row)  # type: ignore[return-value]


def get_run(run_id: str, path: str | None = None) -> dict[str, Any] | None:
    with session(path) as conn:
        row = conn.execute(
            """
            SELECT r.*, s.name AS suite_name, m.name AS model_name, m.provider, m.model_id AS provider_model_id
            FROM runs r
            JOIN suites s ON s.id = r.suite_id
            JOIN models m ON m.id = r.model_id
            WHERE r.id = ?
            """,
            (run_id,),
        ).fetchone()
    return row_to_dict(row)


def list_runs(path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute(
            """
            SELECT r.*, s.name AS suite_name, m.name AS model_name, m.provider,
                   (SELECT COUNT(*) FROM results x WHERE x.run_id = r.id) AS result_count,
                   (SELECT AVG(score) FROM results x WHERE x.run_id = r.id AND x.score IS NOT NULL) AS mean_score
            FROM runs r
            JOIN suites s ON s.id = r.suite_id
            JOIN models m ON m.id = r.model_id
            ORDER BY r.created_at DESC
            """
        ).fetchall()
    return rows_to_dicts(rows)


def insert_result(
    run_id: str,
    task_id: str,
    *,
    response: str | None,
    score: float | None,
    passed: bool | None,
    grader_output: dict[str, Any],
    latency_ms: int | None,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    error: str | None,
    raw: dict[str, Any],
    path: str | None = None,
) -> dict[str, Any]:
    result_id = new_id("res")
    with session(path) as conn:
        conn.execute(
            """
            INSERT INTO results (
                id, run_id, task_id, response, score, passed, grader_output,
                latency_ms, prompt_tokens, completion_tokens, error, raw, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result_id,
                run_id,
                task_id,
                response,
                score,
                None if passed is None else int(passed),
                json.dumps(grader_output),
                latency_ms,
                prompt_tokens,
                completion_tokens,
                error,
                json.dumps(raw),
                utcnow(),
            ),
        )
        row = conn.execute("SELECT * FROM results WHERE id = ?", (result_id,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def list_results(run_id: str, path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute(
            """
            SELECT res.*, t.prompt, t.gold, t.grader, t.domain, t.difficulty, t.rubric
            FROM results res
            JOIN tasks t ON t.id = res.task_id
            WHERE res.run_id = ?
            ORDER BY res.created_at ASC
            """,
            (run_id,),
        ).fetchall()
    return rows_to_dicts(rows)


def get_result(result_id: str, path: str | None = None) -> dict[str, Any] | None:
    with session(path) as conn:
        row = conn.execute(
            """
            SELECT res.*, t.prompt, t.gold, t.grader, t.domain, t.difficulty, t.rubric, t.suite_id
            FROM results res
            JOIN tasks t ON t.id = res.task_id
            WHERE res.id = ?
            """,
            (result_id,),
        ).fetchone()
    return row_to_dict(row)


def add_annotation(
    result_id: str,
    expert: str,
    verdict: str,
    *,
    score: float | None = None,
    corrected_answer: str | None = None,
    notes: str = "",
    path: str | None = None,
) -> dict[str, Any]:
    allowed = {"accept", "reject", "correct", "needs_review"}
    if verdict not in allowed:
        raise ValueError(f"verdict must be one of {sorted(allowed)}")
    annotation_id = new_id("ann")
    with session(path) as conn:
        if conn.execute("SELECT id FROM results WHERE id = ?", (result_id,)).fetchone() is None:
            raise KeyError(f"result not found: {result_id}")
        conn.execute(
            """
            INSERT INTO annotations (
                id, result_id, expert, verdict, score, corrected_answer, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (annotation_id, result_id, expert, verdict, score, corrected_answer, notes, utcnow()),
        )
        row = conn.execute("SELECT * FROM annotations WHERE id = ?", (annotation_id,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def list_annotations(result_id: str | None = None, path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        if result_id:
            rows = conn.execute(
                "SELECT * FROM annotations WHERE result_id = ? ORDER BY created_at ASC",
                (result_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM annotations ORDER BY created_at DESC").fetchall()
    return rows_to_dicts(rows)


def review_queue(path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute(
            """
            SELECT res.*, t.prompt, t.gold, t.grader, t.rubric, t.domain, r.suite_id,
                   m.name AS model_name, m.provider
            FROM results res
            JOIN tasks t ON t.id = res.task_id
            JOIN runs r ON r.id = res.run_id
            JOIN models m ON m.id = r.model_id
            WHERE res.id NOT IN (SELECT result_id FROM annotations)
            ORDER BY res.created_at ASC
            """
        ).fetchall()
    return rows_to_dicts(rows)


def suite_leaderboard(suite_id: str, path: str | None = None) -> list[dict[str, Any]]:
    with session(path) as conn:
        rows = conn.execute(
            """
            SELECT m.id AS model_pk, m.name AS model_name, m.provider, m.model_id,
                   r.id AS run_id, r.status, r.finished_at,
                   COUNT(res.id) AS n,
                   AVG(res.score) AS mean_score,
                   SUM(CASE WHEN res.passed = 1 THEN 1 ELSE 0 END) AS passed,
                   SUM(CASE WHEN res.error IS NOT NULL THEN 1 ELSE 0 END) AS errors
            FROM runs r
            JOIN models m ON m.id = r.model_id
            LEFT JOIN results res ON res.run_id = r.id
            WHERE r.suite_id = ? AND r.status = 'completed'
            GROUP BY r.id
            ORDER BY mean_score DESC, r.finished_at DESC
            """,
            (suite_id,),
        ).fetchall()
    return rows_to_dicts(rows)
