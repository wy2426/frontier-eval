from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    path = Path(os.environ.get("FRONTIEREVAL_DATA", "./data")).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "frontiereval.db"


def host() -> str:
    return os.environ.get("FRONTIEREVAL_HOST", "127.0.0.1")


def port() -> int:
    return int(os.environ.get("FRONTIEREVAL_PORT", "8000"))


def env_key(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None
