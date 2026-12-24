from __future__ import annotations

from pathlib import Path

from frontiereval.cli import main


def test_cli_seed_and_list(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("FRONTIEREVAL_DATA", str(tmp_path / "data"))
    assert main(["seed"]) == 0
    out = capsys.readouterr().out
    assert "smoke" in out
    assert main(["suite", "list"]) == 0
    listed = capsys.readouterr().out
    assert "task_count" in listed
    assert main(["model", "list"]) == 0
