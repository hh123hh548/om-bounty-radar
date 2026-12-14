"""Build the per-run record: what ran, which SDK blocks it touched, and how."""

from __future__ import annotations

import platform
import sys
from typing import Any

BLOCK_ORDER = (
    "provider-config",
    "tool-registration",
    "permission-policy",
    "memory",
    "session",
    "subagent",
    "artifact",
    "diagnostics",
)


def block(status: str, detail: str) -> dict[str, str]:
    """One building-block outcome; ``status`` is pass, fail or not-exercised."""

    if status not in {"pass", "fail", "not-exercised"}:
        raise ValueError(f"invalid block status: {status}")
    return {"status": status, "detail": detail}


def build_record(
    *,
    sdk_version: str,
    now_iso: str,
    offline: bool,
    provider: dict[str, Any],
    source: dict[str, Any],
    counts: dict[str, int],
    blocks: dict[str, dict[str, str]],
    rough_edges: list[str],
    artifacts: list[str],
    token_usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the JSON-safe run record written next to the brief."""

    ordered = {key: blocks[key] for key in BLOCK_ORDER if key in blocks}
    for key, value in blocks.items():
        ordered.setdefault(key, value)
    return {
        "project": "bounty-radar",
        "generated_at": now_iso,
        "offline": offline,
        "sdk": {"name": "openminion", "version": sdk_version},
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "provider": provider,
        "source": source,
        "counts": counts,
        "building_blocks": ordered,
        "token_usage": token_usage or {},
        "rough_edges": rough_edges,
        "artifacts": artifacts,
    }
