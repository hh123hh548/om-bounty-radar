"""Probe: one Agent turn completes and reports its session and run state."""

from __future__ import annotations

from probes.base import ProbeResult


def run(ctx: dict) -> ProbeResult:
    agent = ctx["parent_agent"]
    result = agent.run("Reply with the single word READY.", timeout_seconds=120)
    ok = result.run_state == "completed" and bool(result.session_id)
    return ProbeResult(
        surface="session",
        status="pass" if ok else "fail",
        reason=f"run_state={result.run_state} session_id={'set' if result.session_id else 'missing'}",
        detail={
            "run_id": result.run_id,
            "thread_id": result.thread_id,
            "input_tokens": result.stats.get("input_tokens"),
            "output_tokens": result.stats.get("output_tokens"),
            "llm_calls": result.stats.get("llm_calls"),
        },
    )
