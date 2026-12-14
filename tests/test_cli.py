"""End-to-end offline runs: artefacts, memory de-duplication, determinism."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import FIXED_NOW, latest_run, patched_env

from bounty_radar.cli import main


def test_offline_run_writes_brief_and_record(run_offline, tmp_path: Path):
    assert run_offline() == 0
    run_dir, record = latest_run(tmp_path / "runs")
    brief = (run_dir / "brief.md").read_text(encoding="utf-8")
    assert "Bounty Radar" in brief and "Approval gate" in brief
    assert record["offline"] is True
    assert record["sdk"]["version"]
    assert record["counts"] == {
        "fetched": 10,
        "ranked": 8,
        "new": 10,
        "seen_before": 0,
    }
    blocks = record["building_blocks"]
    assert blocks["memory"]["status"] == "pass"
    assert blocks["session"]["status"] == "pass"
    assert blocks["subagent"]["status"] == "pass"
    assert blocks["artifact"]["status"] == "pass"


def test_memory_deduplicates_seen_items_across_two_runs(run_offline, tmp_path: Path):
    assert run_offline() == 0
    first_dir, first = latest_run(tmp_path / "runs")
    assert run_offline() == 0
    second_dir, second = latest_run(tmp_path / "runs")
    assert first["counts"]["new"] == 10
    assert second["counts"]["new"] == 0
    assert second["counts"]["seen_before"] == 10
    brief = (second_dir / "brief.md").read_text(encoding="utf-8")
    assert "none (every item in this run was already in memory)" in brief
    assert first_dir != second_dir


def test_brief_is_deterministic_across_fresh_state(tmp_path: Path):
    briefs = []
    for name in ("one", "two"):
        with patched_env(
            BOUNTY_RADAR_STATE=str(tmp_path / f"state-{name}"),
            BOUNTY_RADAR_RUNS=str(tmp_path / f"runs-{name}"),
        ):
            assert main(["run", "--offline", "--now", FIXED_NOW]) == 0
        run_dir, _ = latest_run(tmp_path / f"runs-{name}")
        briefs.append((run_dir / "brief.md").read_text(encoding="utf-8"))
    assert briefs[0] == briefs[1]


def test_data_file_limits_the_work_set(run_offline, tmp_path: Path):
    data = tmp_path / "two.json"
    data.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "id": "one",
                        "title": "One",
                        "url": "/bounty/one",
                        "potUsd": "10",
                        "paidPlaces": 1,
                        "submissionCount": 1,
                        "deadline_hours": 10,
                    },
                    {
                        "id": "two",
                        "title": "Two",
                        "url": "/bounty/two",
                        "potUsd": "20",
                        "paidPlaces": 1,
                        "submissionCount": 1,
                        "deadline_hours": 10,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    assert run_offline("--data", str(data), "--limit", "1") == 0
    _, record = latest_run(tmp_path / "runs")
    assert record["source"]["kind"] == "data-file"
    assert record["counts"]["fetched"] == 2
    assert record["counts"]["ranked"] == 1
