"""Probe: write a record through the runtime memory service and read it back."""

from __future__ import annotations

from openminion.modules.memory.interfaces import ListQueryOptions

from probes.base import ProbeResult


def run(ctx: dict) -> ProbeResult:
    service = ctx["runtime"].runtime_memory_assembly.service
    if service is None:
        return ProbeResult(
            surface="memory",
            status="not-exercised",
            reason="runtime_memory_assembly.service is None in this build",
        )
    scope = "agent:probe"
    service.write_record(
        scope=scope,
        record_type="fact",
        key="seen:probe-1",
        title="Probe record",
        content={"id": "probe-1"},
        tags=["probe"],
        agent_id="probe",
    )
    rows = service.list(ListQueryOptions(scopes=[scope]))
    keys = [record.key for record in rows]
    ok = "seen:probe-1" in keys
    return ProbeResult(
        surface="memory",
        status="pass" if ok else "fail",
        reason=f"wrote and read back {len(rows)} record(s) in {scope}",
        detail={"keys": keys[:5]},
    )
