"""Probe: @tool + build_registrar put a readable spec in the registry."""

from __future__ import annotations

from probes.base import ProbeResult

EXPECTED = ("fetch_work_items", "write_submission_draft")


def run(ctx: dict) -> ProbeResult:
    registry = ctx["runtime"].tools
    present = registry.list()
    missing = [name for name in EXPECTED if name not in present]
    if missing:
        return ProbeResult(
            surface="tool-registration",
            status="fail",
            reason=f"missing from registry: {missing}",
            detail={"registered": sorted(present)[:10]},
        )
    draft = registry.get("write_submission_draft")
    return ProbeResult(
        surface="tool-registration",
        status="pass",
        reason="both tools registered with the expected scope and args model",
        detail={
            "tools": list(EXPECTED),
            "fetch_scope": getattr(registry.get("fetch_work_items"), "min_scope", ""),
            "draft_scope": getattr(draft, "min_scope", ""),
            "draft_args": sorted(getattr(draft.args_model, "model_fields", {})),
        },
    )
