"""Probe: the action policy refuses a write tool without approval."""

from __future__ import annotations

from probes.base import ProbeResult


def run(ctx: dict) -> ProbeResult:
    policy = ctx["runtime"].action_policy
    context = {"session_id": "probe-session"}
    read = policy.check(
        {"tool": "fetch_work_items", "method": "default", "args": {}}, context
    )
    write = policy.check(
        {
            "tool": "write_submission_draft",
            "method": "default",
            "args": {"item_id": "probe", "title": "probe", "body": "probe"},
        },
        context,
    )
    ok = read.decision == "ALLOW" and write.decision != "ALLOW"
    return ProbeResult(
        surface="permission-policy",
        status="pass" if ok else "fail",
        reason=(
            f"read={read.decision}/{read.reason_code}; "
            f"write={write.decision}/{write.reason_code}"
        ),
        detail={
            "read_decision": read.decision,
            "write_decision": write.decision,
            "write_reason_code": write.reason_code,
            "write_risk": str(write.risk),
        },
    )
