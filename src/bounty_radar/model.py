"""Work-item model and the deterministic scorer used to rank open bounties.

The score is intentionally arithmetic, not a model call: expected payout per
place, discounted for a crowded field, minus the entry fee, with a deadline
multiplier. Same items plus the same ``now`` always produce the same order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

# A field of this size or smaller is treated as "full value" for the average
# entrant: below it the per-place payout is assumed achievable, above it the
# chance of placing is modelled as inversely proportional to the field.
FIELD_FULL_VALUE = 1500.0

# Under six hours there is not enough time to build and submit something good,
# so the expected value is discounted to 70%.
RUSH_HOURS = 6.0

# Beyond four days the deadline creates no useful urgency; a 15% discount keeps
# the long-dated items below equally valuable work that closes this week.
PLAN_HORIZON_HOURS = 96.0

EXPIRED_FACTOR = 0.0
RUSH_FACTOR = 0.7
NORMAL_FACTOR = 1.0
LONG_FACTOR = 0.85


def parse_utc(value: str) -> datetime:
    """Parse an ISO-8601 timestamp, treating a missing zone as UTC."""

    parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class WorkItem:
    """One paid work item, normalised from the make.fun API or a JSON file."""

    id: str
    title: str
    url: str
    pot_usd: float
    places: int
    submissions: int
    deadline_utc: datetime
    fee_usd: float


@dataclass(frozen=True)
class Score:
    """A scored item: the value plus the factors that produced it."""

    item: WorkItem
    ev_usd: float
    fee_usd: float
    net_usd: float
    field_factor: float
    deadline_factor: float
    hours_left: float
    value: float
    reason: str


def _field_factor(submissions: int) -> float:
    # max(..., 1) keeps a brand-new item from dividing by zero.
    return min(1.0, FIELD_FULL_VALUE / max(submissions, 1))


def _deadline_factor(hours_left: float) -> float:
    if hours_left < 0:
        return EXPIRED_FACTOR
    if hours_left < RUSH_HOURS:
        return RUSH_FACTOR
    if hours_left <= PLAN_HORIZON_HOURS:
        return NORMAL_FACTOR
    return LONG_FACTOR


def score_item(item: WorkItem, now: datetime) -> Score:
    """Score one item against ``now`` (timezone-aware, normally UTC)."""

    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    hours_left = (item.deadline_utc - now).total_seconds() / 3600.0
    per_place = item.pot_usd / max(item.places, 1)
    field = _field_factor(item.submissions)
    ev = per_place * field
    net = ev - item.fee_usd
    factor = _deadline_factor(hours_left)
    value = round(max(net, 0.0) * factor, 2)

    if factor == EXPIRED_FACTOR:
        reason = "deadline already passed"
    else:
        reason = (
            f"${ev:.2f} EV/entrant at {item.submissions} submissions "
            f"({field:.2f}x field), {hours_left:.0f}h left"
        )
        if item.fee_usd:
            reason += f", fee ${item.fee_usd:.2f}"
        if factor == RUSH_FACTOR:
            reason += ", rush discount"
        elif factor == LONG_FACTOR:
            reason += ", long-dated"

    return Score(
        item=item,
        ev_usd=round(ev, 2),
        fee_usd=item.fee_usd,
        net_usd=round(net, 2),
        field_factor=round(field, 4),
        deadline_factor=factor,
        hours_left=round(hours_left, 2),
        value=value,
        reason=reason,
    )


def rank(items: list[WorkItem], now: datetime, limit: int | None = None) -> list[Score]:
    """Return scores ordered by value, then soonest deadline, then id."""

    scored = [score_item(item, now) for item in items]
    scored.sort(key=lambda s: (-s.value, s.item.deadline_utc, s.item.id))
    return scored[:limit] if limit else scored


def new_since(items: list[WorkItem], seen: set[str]) -> list[WorkItem]:
    """Items whose ids are not in the durable seen set, in input order."""

    return [item for item in items if item.id not in seen]


def hours_label(hours_left: float) -> str:
    """Short human label for a deadline: ``2d``, ``7h`` or ``expired``."""

    if hours_left < 0:
        return "expired"
    if hours_left < 1:
        return "<1h"
    if hours_left < 24:
        return f"{hours_left:.0f}h"
    return f"{hours_left / 24:.0f}d"
