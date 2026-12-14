"""Probe: provider configuration resolves without any network call."""

from __future__ import annotations

from probes.base import ProbeResult


def run(ctx: dict) -> ProbeResult:
    runtime = ctx["runtime"]
    provider = runtime.provider
    name = str(getattr(provider, "name", "") or "")
    model = str(getattr(provider, "model", "") or "")
    config_exists = ctx["config_path"].exists()
    status = "pass" if name and config_exists else "fail"
    return ProbeResult(
        surface="provider-config",
        status=status,
        reason=f"resolved provider={name!r} model={model!r} from a written config",
        detail={
            "provider": name,
            "model": model,
            "base_url": str(getattr(provider, "base_url", "") or ""),
            "config_path_relative": ctx["config_label"],
        },
    )
