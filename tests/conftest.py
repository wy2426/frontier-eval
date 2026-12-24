from __future__ import annotations

from pathlib import Path

import pytest

from frontiereval.db import init_db


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("FRONTIEREVAL_DATA", str(data))
    path = str(tmp_path / "test.db")
    init_db(path)
    return path
