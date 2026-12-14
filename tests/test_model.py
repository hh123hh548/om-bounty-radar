"""Scorer arithmetic, field discount, deadline factors and ordering."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from bounty_radar.model import WorkItem, rank, score_item

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def item(**overrides) -> WorkItem:
    values = dict(
        id="w1",
        title="Work one",
        url="https://make.fun/bounty/w1",
        pot_usd=100.0,
        places=4,
        submissions=500,
        deadline_utc=NOW + timedelta(hours=24),
        fee_usd=0.0,
    )
    values.update(overrides)
    return WorkItem(**values)


def test_score_arithmetic_is_exact():
    score = score_item(item(fee_usd=2.0), NOW)
    assert score.ev_usd == 25.0  # 100 / 4 places, field under 1500
    assert score.field_factor == 1.0
    assert score.net_usd == 23.0
    assert score.deadline_factor == 1.0
    assert score.value == 23.0


def test_field_factor_discounts_a_crowded_field():
    score = score_item(item(pot_usd=100.0, places=10, submissions=3000), NOW)
    assert score.field_factor == 0.5  # min(1, 1500/3000)
    assert score.ev_usd == 5.0


def test_deadline_factors_for_rush_and_long_dated_work():
    rush = score_item(item(deadline_utc=NOW + timedelta(hours=3)), NOW)
    long_dated = score_item(item(deadline_utc=NOW + timedelta(hours=240)), NOW)
    assert rush.deadline_factor == pytest.approx(0.7)
    assert rush.value == pytest.approx(17.5)
    assert long_dated.deadline_factor == pytest.approx(0.85)
    assert long_dated.value == pytest.approx(21.25)


def test_expired_item_scores_zero_and_says_so():
    score = score_item(item(deadline_utc=NOW - timedelta(hours=1)), NOW)
    assert score.value == 0.0
    assert score.deadline_factor == 0.0
    assert "passed" in score.reason


def test_rank_orders_by_value_then_deadline_then_id_and_limits():
    soon = item(id="soon", pot_usd=100.0, deadline_utc=NOW + timedelta(hours=10))
    later = item(id="later", pot_usd=100.0, deadline_utc=NOW + timedelta(hours=30))
    better = item(id="better", pot_usd=200.0)
    scores = rank([later, soon, better], NOW)
    assert [s.item.id for s in scores] == ["better", "soon", "later"]
    assert len(rank([later, soon, better], NOW, limit=2)) == 2


def test_fee_can_reduce_value_to_zero_but_not_below():
    score = score_item(item(places=10, submissions=10_000, fee_usd=5.0), NOW)
    assert score.net_usd < 0
    assert score.value == 0.0
