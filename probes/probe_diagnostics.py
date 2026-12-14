"""Probe: runtime diagnostics expose the run posture without a model call."""

from __future__ import annotations

from probes.base import ProbeResult


def run(ctx: dict) -> ProbeResult:
    posture = ctx["runtime"].runtime_posture()
    if not isinstance(posture, dict) or not posture:
        return ProbeResult(
            surface="diagnostics",
            status="fail",
            reason="runtime_posture() returned no payload",
        )
    return ProbeResult(
        surface="diagnostics",
        status="pass",
        reason=f"runtime_posture() returned {len(posture)} keys",
        detail={"keys": sorted(posture)[:8]},
    )
