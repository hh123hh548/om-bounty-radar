"""Shared probe plumbing: one result type, one status vocabulary."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

STATUSES = ("pass", "fail", "not-exercised")


@dataclass
class ProbeResult:
    """Outcome of one SDK surface probe."""

    surface: str
    status: str
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        if self.status not in STATUSES:
            raise ValueError(f"invalid probe status: {self.status}")
        return {
            "surface": self.surface,
            "status": self.status,
            "reason": self.reason,
            "detail": self.detail,
        }
