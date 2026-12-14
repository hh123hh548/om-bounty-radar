"""Work loading: live payload mapping, field fallbacks, and offline fallback."""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from urllib import error

from bounty_radar import fetch

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def test_parse_live_payload_shape():
    payload = {
        "items": [
            {
                "id": "a",
                "status": "open",
                "title": "A",
                "url": "/bounty/a",
                "potUsd": "1325.00",
                "paidPlaces": 10,
                "submissionCount": 94166,
                "entryFeeUsd": None,
                "deadline": "2026-12-15T10:00:00.000Z",
            },
            {  # non-open rows are skipped
                "id": "b",
                "status": "resolved",
                "title": "B",
                "deadline": "2026-12-15T10:00:00.000Z",
            },
        ]
    }
    items, raw_count, notes = fetch.parse_items(payload, NOW)
    assert raw_count == 2
    assert [i.id for i in items] == ["a"]
    assert items[0].url == "https://make.fun/bounty/a"
    assert items[0].pot_usd == 1325.0
    assert items[0].fee_usd == 0.0
    assert notes and "skipped 1" in notes[0]


def test_bundled_sample_scores_with_relative_deadlines():
    source = fetch.fetch_work(now=NOW, offline=True, limit=100)
    assert source.source == "bundled-sample"
    assert 8 <= len(source.items) <= 12
    expired = [i for i in source.items if i.id == "photo-geolocator-02"]
    assert expired and expired[0].deadline_utc < NOW


def test_network_error_falls_back_to_the_sample(monkeypatch):
    def boom(*args, **kwargs):
        raise error.URLError("offline for test")

    monkeypatch.setattr(fetch.request, "urlopen", boom)
    source = fetch.fetch_work(now=NOW, offline=False, limit=100)
    assert source.source == "bundled-sample"
    assert source.error and "URLError" in source.error
    assert "fell back to the bundled sample" in source.notes


def test_network_success_is_used_without_a_key(monkeypatch):
    payload = {
        "items": [
            {
                "id": "net-1",
                "status": "open",
                "title": "Network item",
                "url": "/bounty/net-1",
                "potUsd": "10",
                "paidPlaces": 2,
                "submissionCount": 4,
                "deadline": "2026-12-20T00:00:00Z",
            }
        ]
    }

    def fake_urlopen(req, timeout=0):
        del req, timeout
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(fetch.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(fetch, "read_api_key", lambda: None)
    source = fetch.fetch_work(now=NOW, offline=False, limit=10)
    assert source.source == "network"
    assert source.items[0].id == "net-1"
    assert any("unauthenticated" in note for note in source.notes)
