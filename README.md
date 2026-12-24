# FrontierEval

AI-native infrastructure for expert data production and frontier model evaluation.

FrontierEval is a working MVP that lets you:

1. Author or import evaluation suites with gold answers and graders.
2. Register real model endpoints (OpenAI, Anthropic, xAI, or any OpenAI-compatible server).
3. Run an evaluation that stores the actual provider response, latency, and token usage.
4. Grade responses with deterministic graders. Provider failures stay ungraded.
5. Send results to expert review, then export accepted or corrected items as a dataset.

API keys are read from the environment at evaluation time. They are never written to the database or committed to git.

## Requirements

- Python 3.11+
- Optional live-eval keys: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `XAI_API_KEY`, or a local OpenAI-compatible server

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Copy `.env.example` to `.env` only if you want a local reminder of variable names. The app itself reads process environment variables.

## Run

```bash
export FRONTIEREVAL_DATA=./data
frontiereval seed
frontiereval serve --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

CLI workflow:

```bash
frontiereval suite list
frontiereval model list
frontiereval eval --suite <suite_id> --model <model_pk>
frontiereval results <run_id>
frontiereval review
frontiereval annotate <result_id> --expert ada --verdict accept --score 1
frontiereval export-dataset --out data/exports/expert_dataset.jsonl
```

A live `eval` call fails clearly if the required API key is missing. It does not invent scores.

To exercise the OpenAI-compatible client without a paid key, start the local protocol fixture and point a `local` model at it. That fixture is for pipeline verification only. It is not a frontier model:

```bash
python3 scripts/mock_openai_server.py
frontiereval model add "Local protocol fixture" local fixture-model --base-url http://127.0.0.1:8765/v1 --api-key-env LOCAL_API_KEY
frontiereval eval --suite <suite_id> --model <fixture_model_pk>
```

## Tests

```bash
pytest
```

Tests cover graders, storage, import/export, the HTTP API, and the evaluation runner. Provider tests use an in-process mock transport that returns recorded protocol payloads. Those fixtures verify request/response handling. They are not frontier-model results.

## Graders

| Grader | Behavior |
|---|---|
| `exact` | Normalized string match against gold |
| `contains` | Gold substring appears in the response |
| `numeric` | Extract a number and compare with tolerance |
| `multiple_choice` | Extract A–D and compare |
| `regex` | Match `grader_config.pattern` or gold |
| `json_fields` | Parse a JSON object and compare required fields |
| `ungraded` | Leave the item for expert review |

## What this MVP does not do

- It does not claim a model score unless a provider actually returned a response.
- It does not ship API keys.
- Bundled suites are small, original smoke and reasoning items for exercising the pipeline.
