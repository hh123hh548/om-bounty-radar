"""The approval gate: a write tool is registered but cannot run unapproved."""

from __future__ import annotations

from pathlib import Path

from bounty_radar.agent import DRAFT_TOOL, BountyAgent


def test_draft_tool_is_gated_and_not_executed(tmp_path: Path):
    agent = BountyAgent(tmp_path / "state", provider="echo", offline=True)
    try:
        gate = agent.policy_gate()
        assert gate["read"]["decision"] == "ALLOW"
        assert gate["write"]["decision"] == "REQUIRE_CONFIRM"
        assert gate["write"]["reason_code"] == "CONFIG_RULE_ASK"
        assert gate["write"]["executed"] is False
        # The handler was never reached, so no draft exists on disk.
        assert not (agent.draft_dir).exists()
        assert not list(tmp_path.rglob("*.md"))
        assert agent.runtime.tools.get(DRAFT_TOOL).min_scope == "WRITE_SAFE"
    finally:
        agent.close()


def test_gate_is_recorded_as_a_passing_block(tmp_path: Path):
    agent = BountyAgent(tmp_path / "state", provider="echo", offline=True)
    try:
        agent.policy_gate()
        block = agent.report.blocks["permission-policy"]
        assert block["status"] == "pass"
        assert "write_submission_draft=REQUIRE_CONFIRM" in block["detail"]
    finally:
        agent.close()
