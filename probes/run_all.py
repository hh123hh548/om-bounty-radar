"""Run one probe per reachable OpenMinion surface and write a JSON report.

No network: the probes use the SDK's keyless ``echo`` provider and a temporary
state directory, so the report is reproducible on any machine with the SDK.
"""

from __future__ import annotations

import json
import platform
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from probes.base import ProbeResult
from probes import (
    probe_diagnostics,
    probe_memory,
    probe_policy,
    probe_provider,
    probe_session,
    probe_subagent,
    probe_tools,
)

PROBES = (
    probe_provider,
    probe_tools,
    probe_policy,
    probe_memory,
    probe_session,
    probe_subagent,
    probe_diagnostics,
)


def build_context(state_dir: Path) -> tuple[dict[str, Any], Any]:
    from bounty_radar.agent import BountyAgent

    agent = BountyAgent(state_dir, provider="echo", offline=True)
    context = {
        "runtime": agent.runtime,
        "parent_agent": agent.agent,
        "config_path": agent.config_path,
        "config_label": "state/openminion/agents.json",
    }
    return context, agent


def run_probes() -> dict[str, Any]:
    import openminion

    results: list[ProbeResult] = []
    state_dir = Path(tempfile.mkdtemp(prefix="bounty-radar-probes-"))
    agent = None
    try:
        context, agent = build_context(state_dir)
        for module in PROBES:
            try:
                results.append(module.run(context))
            except Exception as exc:  # noqa: BLE001 - a probe failure is data
                results.append(
                    ProbeResult(
                        surface=module.__name__.split(".")[-1].removeprefix("probe_"),
                        status="fail",
                        reason=f"{type(exc).__name__}: {exc}",
                    )
                )
    except Exception as exc:  # noqa: BLE001 - report setup failure for all probes
        for module in PROBES:
            results.append(
                ProbeResult(
                    surface=module.__name__.split(".")[-1].removeprefix("probe_"),
                    status="fail",
                    reason=f"probe setup failed: {type(exc).__name__}: {exc}",
                )
            )
    finally:
        if agent is not None:
            agent.close()
        shutil.rmtree(state_dir, ignore_errors=True)

    return {
        "sdk": {"name": "openminion", "version": openminion.__version__},
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "probes": [result.as_dict() for result in results],
    }


def write_report(report: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    output = Path(__file__).resolve().parents[1] / "findings" / "probe-report.json"
    data = run_probes()
    write_report(data, output)
    for probe in data["probes"]:
        print(f"{probe['status']:14} {probe['surface']:20} {probe['reason']}")
    print(f"report: {output}")
