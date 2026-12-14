"""Shared fixtures: all tests run offline against a temporary state directory."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path

import pytest

from bounty_radar.cli import main

FIXED_NOW = "2026-12-14T00:00:00Z"


@contextmanager
def patched_env(**values: str):
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@pytest.fixture
def run_offline(tmp_path: Path):
    def _run(*args: str, state: str = "state", runs: str = "runs") -> int:
        with patched_env(
            BOUNTY_RADAR_STATE=str(tmp_path / state),
            BOUNTY_RADAR_RUNS=str(tmp_path / runs),
        ):
            return main(["run", "--offline", "--now", FIXED_NOW, *args])

    return _run


def latest_run(runs_dir: Path) -> tuple[Path, dict]:
    records = sorted(runs_dir.glob("*/run-record.json"))
    assert records, f"no run record under {runs_dir}"
    record_path = records[-1]
    return record_path.parent, json.loads(record_path.read_text(encoding="utf-8"))
