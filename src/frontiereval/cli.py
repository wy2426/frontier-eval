from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from frontiereval.config import data_dir, host, port
from frontiereval.db import init_db
from frontiereval.io import export_expert_dataset, export_run_jsonl, import_suite_jsonl
from frontiereval.runner import execute_run, summarize_run
from frontiereval import store


def _print(data: object) -> None:
    print(json.dumps(data, indent=2, default=str))


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    init_db()
    uvicorn.run(
        "frontiereval.api:app",
        host=args.host,
        port=args.port,
        reload=False,
    )
    return 0


def cmd_suite_import(args: argparse.Namespace) -> int:
    init_db()
    suite = import_suite_jsonl(Path(args.path), name=args.name, description=args.description or "")
    _print(suite)
    return 0


def cmd_suite_list(_: argparse.Namespace) -> int:
    init_db()
    _print(store.list_suites())
    return 0


def cmd_suite_create(args: argparse.Namespace) -> int:
    init_db()
    _print(store.create_suite(args.name, args.description or ""))
    return 0


def cmd_task_add(args: argparse.Namespace) -> int:
    init_db()
    config = json.loads(args.grader_config) if args.grader_config else {}
    _print(
        store.add_task(
            args.suite_id,
            args.prompt,
            gold=args.gold,
            grader=args.grader,
            grader_config=config,
            rubric=args.rubric or "",
            domain=args.domain,
            difficulty=args.difficulty,
        )
    )
    return 0


def cmd_model_add(args: argparse.Namespace) -> int:
    init_db()
    _print(
        store.create_model(
            args.name,
            args.provider,
            args.model_id,
            base_url=args.base_url,
            api_key_env=args.api_key_env,
        )
    )
    return 0


def cmd_model_list(_: argparse.Namespace) -> int:
    init_db()
    _print(store.list_models())
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    init_db()
    run = store.create_run(args.suite_id, args.model)
    try:
        summary = execute_run(run["id"])
    except Exception as exc:
        print(f"evaluation failed: {exc}", file=sys.stderr)
        failed = store.get_run(run["id"])
        if failed:
            _print(failed)
        return 1
    _print(
        {
            "run_id": summary["run"]["id"],
            "status": summary["run"]["status"],
            "provider": summary["run"]["provider"],
            "model": summary["run"]["model_name"],
            "n_tasks": summary["n_tasks"],
            "n_scored": summary["n_scored"],
            "n_passed": summary["n_passed"],
            "n_errors": summary["n_errors"],
            "mean_score": summary["mean_score"],
            "error": summary["run"].get("error"),
        }
    )
    return 0 if summary["run"]["status"] == "completed" else 1


def cmd_results(args: argparse.Namespace) -> int:
    init_db()
    _print(summarize_run(args.run_id))
    return 0


def cmd_export_run(args: argparse.Namespace) -> int:
    init_db()
    dest = Path(args.out)
    count = export_run_jsonl(args.run_id, dest)
    print(f"wrote {count} rows to {dest}")
    return 0


def cmd_annotate(args: argparse.Namespace) -> int:
    init_db()
    _print(
        store.add_annotation(
            args.result_id,
            args.expert,
            args.verdict,
            score=args.score,
            corrected_answer=args.corrected_answer,
            notes=args.notes or "",
        )
    )
    return 0


def cmd_review(_: argparse.Namespace) -> int:
    init_db()
    _print(store.review_queue())
    return 0


def cmd_export_dataset(args: argparse.Namespace) -> int:
    init_db()
    dest = Path(args.out)
    count = export_expert_dataset(dest)
    print(f"wrote {count} expert records to {dest}")
    return 0


def cmd_seed(_: argparse.Namespace) -> int:
    init_db()
    package_suites = Path(__file__).resolve().parent / "suites"
    imported = []
    for path in sorted(package_suites.glob("*.jsonl")):
        imported.append(import_suite_jsonl(path, name=path.stem.replace("_", " ")))
    if not store.list_models():
        store.create_model("GPT-4.1 mini", "openai", "gpt-4.1-mini", api_key_env="OPENAI_API_KEY")
        store.create_model("Claude Sonnet", "anthropic", "claude-sonnet-4-5", api_key_env="ANTHROPIC_API_KEY")
        store.create_model("Grok", "xai", "grok-4", api_key_env="XAI_API_KEY")
        store.create_model(
            "Local OpenAI-compatible",
            "local",
            "llama3.2",
            base_url="http://127.0.0.1:11434/v1",
            api_key_env="LOCAL_API_KEY",
        )
    _print({"suites": imported, "models": store.list_models(), "data_dir": str(data_dir())})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="frontiereval", description="FrontierEval CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Run the web app and API")
    serve.add_argument("--host", default=host())
    serve.add_argument("--port", type=int, default=port())
    serve.set_defaults(func=cmd_serve)

    seed = sub.add_parser("seed", help="Import bundled suites and register default model slots")
    seed.set_defaults(func=cmd_seed)

    suite = sub.add_parser("suite", help="Manage evaluation suites")
    suite_sub = suite.add_subparsers(dest="suite_command", required=True)
    suite_list = suite_sub.add_parser("list")
    suite_list.set_defaults(func=cmd_suite_list)
    suite_create = suite_sub.add_parser("create")
    suite_create.add_argument("name")
    suite_create.add_argument("--description", default="")
    suite_create.set_defaults(func=cmd_suite_create)
    suite_import = suite_sub.add_parser("import")
    suite_import.add_argument("path")
    suite_import.add_argument("--name")
    suite_import.add_argument("--description", default="")
    suite_import.set_defaults(func=cmd_suite_import)

    task = sub.add_parser("task", help="Add tasks")
    task_sub = task.add_subparsers(dest="task_command", required=True)
    task_add = task_sub.add_parser("add")
    task_add.add_argument("suite_id")
    task_add.add_argument("prompt")
    task_add.add_argument("--gold")
    task_add.add_argument("--grader", default="exact")
    task_add.add_argument("--grader-config")
    task_add.add_argument("--rubric")
    task_add.add_argument("--domain", default="general")
    task_add.add_argument("--difficulty", default="medium")
    task_add.set_defaults(func=cmd_task_add)

    model = sub.add_parser("model", help="Register model endpoints")
    model_sub = model.add_subparsers(dest="model_command", required=True)
    model_list = model_sub.add_parser("list")
    model_list.set_defaults(func=cmd_model_list)
    model_add = model_sub.add_parser("add")
    model_add.add_argument("name")
    model_add.add_argument("provider", choices=["openai", "anthropic", "xai", "local", "openai_compatible", "scripted"])
    model_add.add_argument("model_id")
    model_add.add_argument("--base-url")
    model_add.add_argument("--api-key-env")
    model_add.set_defaults(func=cmd_model_add)

    ev = sub.add_parser("eval", help="Run a live evaluation")
    ev.add_argument("--suite", dest="suite_id", required=True)
    ev.add_argument("--model", required=True, help="Registered model primary key")
    ev.set_defaults(func=cmd_eval)

    results = sub.add_parser("results", help="Show a run")
    results.add_argument("run_id")
    results.set_defaults(func=cmd_results)

    export_run = sub.add_parser("export-run", help="Export run results as JSONL")
    export_run.add_argument("run_id")
    export_run.add_argument("--out", required=True)
    export_run.set_defaults(func=cmd_export_run)

    review = sub.add_parser("review", help="List results awaiting expert review")
    review.set_defaults(func=cmd_review)

    annotate = sub.add_parser("annotate", help="Record an expert annotation")
    annotate.add_argument("result_id")
    annotate.add_argument("--expert", required=True)
    annotate.add_argument("--verdict", required=True, choices=["accept", "reject", "correct", "needs_review"])
    annotate.add_argument("--score", type=float)
    annotate.add_argument("--corrected-answer")
    annotate.add_argument("--notes")
    annotate.set_defaults(func=cmd_annotate)

    export_ds = sub.add_parser("export-dataset", help="Export accepted/corrected expert data")
    export_ds.add_argument("--out", required=True)
    export_ds.set_defaults(func=cmd_export_dataset)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
