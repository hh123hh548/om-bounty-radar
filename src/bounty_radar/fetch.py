"""Load make.fun open work from the API, a JSON file, or the bundled sample.

Network failures never abort a run: the loader falls back to
``tests/data/open_work.json`` and reports that it did, so the run record can
say exactly where the items came from.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib import error, parse, request

from .model import WorkItem, parse_utc

API_BASE = "https://make.fun/api/competitions"
SITE_BASE = "https://make.fun"
REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PATH = REPO_ROOT / "tests" / "data" / "open_work.json"
CREDENTIALS_PATH = Path.home() / ".makefun" / "credentials"
HTTP_TIMEOUT_SECONDS = 15


@dataclass
class WorkSource:
    """Items plus provenance: where they came from and what went wrong."""

    items: list[WorkItem]
    source: str
    detail: str
    error: str | None = None
    raw_count: int = 0
    notes: list[str] = field(default_factory=list)


def read_api_key(path: Path = CREDENTIALS_PATH) -> str | None:
    """Read the make.fun API key without ever logging or copying it.

    Accepts a JSON object (``api_key``/``key``/``token``) or a plain
    ``KEY=VALUE`` / bare-token file.
    """

    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text:
        return None
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return None
        for name in ("api_key", "x-api-key", "key", "token"):
            value = str(data.get(name) or "").strip()
            if value:
                return value
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            name, value = line.split("=", 1)
            if name.strip().lower() in {"api_key", "x-api-key", "key", "token"}:
                return value.strip().strip('"') or None
            continue
        return line
    return None


def _as_float(value: object, default: float = 0.0) -> float:
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return default


def _as_int(value: object, default: int = 0) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def _deadline(item: dict, now: datetime) -> datetime | None:
    raw = str(item.get("deadline") or "").strip()
    if raw:
        try:
            return parse_utc(raw)
        except ValueError:
            return None
    # The bundled sample stores hours-from-now so offline scoring stays
    # meaningful whenever the sample is replayed.
    if item.get("deadline_hours") is not None:
        from datetime import timedelta

        return now + timedelta(hours=_as_float(item.get("deadline_hours")))
    return None


def parse_items(payload: object, now: datetime) -> tuple[list[WorkItem], int, list[str]]:
    """Map the API/file payload onto WorkItem, skipping unusable rows."""

    notes: list[str] = []
    if isinstance(payload, dict):
        raw_items = payload.get("items")
        if raw_items is None:
            raise ValueError("payload has no 'items' list")
    elif isinstance(payload, list):
        raw_items = payload
    else:
        raise ValueError("payload must be an object with 'items' or a list")
    if not isinstance(raw_items, list):
        raise ValueError("'items' must be a list")

    items: list[WorkItem] = []
    skipped = 0
    for row in raw_items:
        if not isinstance(row, dict):
            skipped += 1
            continue
        status = str(row.get("status") or "open").strip().lower()
        if status and status != "open":
            skipped += 1
            continue
        item_id = str(row.get("id") or row.get("slug") or "").strip()
        title = str(row.get("title") or "").strip()
        deadline = _deadline(row, now)
        if not item_id or not title or deadline is None:
            skipped += 1
            continue
        url = str(row.get("url") or "").strip()
        if url.startswith("/"):
            url = SITE_BASE + url
        items.append(
            WorkItem(
                id=item_id,
                title=title,
                url=url,
                pot_usd=_as_float(row.get("potUsd", row.get("rewardAmount"))),
                places=max(_as_int(row.get("paidPlaces"), 1), 1),
                submissions=max(_as_int(row.get("submissionCount")), 0),
                deadline_utc=deadline,
                fee_usd=_as_float(row.get("entryFeeUsd")),
            )
        )
    if skipped:
        notes.append(f"skipped {skipped} unusable or non-open rows")
    return items, len(raw_items), notes


def _http_get(url: str, api_key: str | None) -> object:
    headers = {"Accept": "application/json", "User-Agent": "bounty-radar/0.1"}
    if api_key:
        headers["x-api-key"] = api_key
    req = request.Request(url, headers=headers)
    with request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as response:
        body = response.read().decode("utf-8")
    return json.loads(body)


def _load_file(path: Path, now: datetime) -> tuple[object, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload, str(path)


def fetch_work(
    *,
    now: datetime,
    offline: bool = False,
    data_path: str | Path | None = None,
    limit: int = 100,
) -> WorkSource:
    """Load up to ``limit`` open items using the best available source."""

    if data_path:
        path = Path(data_path).expanduser()
        try:
            payload, detail = _load_file(path, now)
        except (OSError, json.JSONDecodeError) as exc:
            sample = _load_sample(now)
            sample.error = f"data file {path} failed: {exc}"
            sample.notes.append("fell back to the bundled sample")
            return sample
        items, raw_count, notes = parse_items(payload, now)
        return WorkSource(
            items=items[:limit],
            source="data-file",
            detail=detail,
            raw_count=raw_count,
            notes=notes,
        )

    if offline:
        return _load_sample(now, limit=limit)

    api_key = read_api_key()
    query = parse.urlencode({"limit": max(limit, 1), "status": "open"})
    url = f"{API_BASE}?{query}"
    try:
        payload = _http_get(url, api_key)
        items, raw_count, notes = parse_items(payload, now)
        notes.insert(
            0,
            "the default make.fun listing is resolved work; "
            "status=open is required for open bounties",
        )
        if not api_key:
            notes.append("no ~/.makefun/credentials; request was unauthenticated")
        return WorkSource(
            items=items[:limit],
            source="network",
            detail=url,
            raw_count=raw_count,
            notes=notes,
        )
    except (error.URLError, error.HTTPError, TimeoutError, ValueError) as exc:
        sample = _load_sample(now, limit=limit)
        sample.error = f"{type(exc).__name__}: {exc}"
        sample.notes.append("fell back to the bundled sample")
        return sample


def _load_sample(now: datetime, limit: int = 100) -> WorkSource:
    try:
        payload, detail = _load_file(SAMPLE_PATH, now)
    except (OSError, json.JSONDecodeError) as exc:
        return WorkSource(
            items=[],
            source="bundled-sample",
            detail=str(SAMPLE_PATH),
            error=f"sample unreadable: {exc}",
        )
    items, raw_count, notes = parse_items(payload, now)
    return WorkSource(
        items=items[:limit],
        source="bundled-sample",
        detail=detail,
        raw_count=raw_count,
        notes=notes,
    )


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
