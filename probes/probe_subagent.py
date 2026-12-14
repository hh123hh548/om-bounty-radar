"""Probe: subagent() builds a bounded child context that can run one turn."""

from __future__ import annotations

from openminion.api import subagent

from probes.base import ProbeResult


def run(ctx: dict) -> ProbeResult:
    parent = ctx["parent_agent"]
    try:
        child = subagent(parent, instructions="Reply OK.", name="probe-child")
    except Exception as exc:  # noqa: BLE001 - report, do not crash the suite
        return ProbeResult(
            surface="subagent",
            status="fail",
            reason=f"subagent() raised {type(exc).__name__}: {exc}",
        )
    context = child.subagent_context
    result = child.run("Reply with the single word READY.", timeout_seconds=120)
    ok = bool(context and context.context_id) and result.run_state == "completed"
    return ProbeResult(
        surface="subagent",
        status="pass" if ok else "fail",
        reason=(
            f"child context {getattr(context, 'context_id', '?')} ran one isolated turn"
        ),
        detail={
            "parent_agent_id": getattr(context, "parent_agent_id", ""),
            "child_agent_id": getattr(context, "child_agent_id", ""),
            "memory_posture": getattr(context, "memory_posture", ""),
            "typed_result_handback": getattr(context, "typed_result_handback", None),
        },
    )
