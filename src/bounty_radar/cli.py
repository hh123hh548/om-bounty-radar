"""Command line entry point: ``bounty-radar run`` and ``bounty-radar probe``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib import error, request

from .agent import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    KEY_ENV,
    BountyAgent,
    iso_now,
    sdk_version,
)
from .fetch import WorkSource, fetch_work
from .model import Score, hours_label, parse_utc, rank
from .record import block, build_record

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = REPO_ROOT / ".bounty-radar"
DEFAULT_RUNS = REPO_ROOT / "runs"


def _state_dir() -> Path:
    return Path(os.environ.get("BOUNTY_RADAR_STATE", DEFAULT_STATE)).expanduser()


def _runs_dir() -> Path:
    return Path(os.environ.get("BOUNTY_RADAR_RUNS", DEFAULT_RUNS)).expanduser()


def _now(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc).replace(microsecond=0)
    parsed = parse_utc(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _run_dir() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = _runs_dir()
    candidate = base / stamp
    suffix = 2
    while candidate.exists():
        candidate = base / f"{stamp}-{suffix}"
        suffix += 1
    return candidate


def _proxy_reachable(base_url: str) -> str | None:
    try:
        request.urlopen(base_url.rstrip("/") + "/models", timeout=3).close()
        return None
    except error.HTTPError:
        return None  # an HTTP answer still proves something is listening
    except Exception as exc:  # noqa: BLE001 - report the transport failure
        return f"{type(exc).__name__}: {exc}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_brief(
    *,
    scores: list[Score],
    new_ids: set[str],
    source: WorkSource,
    gate: dict,
    summary_text: str | None,
    now: datetime,
    offline: bool,
) -> str:
    """Render the markdown brief; deterministic for the same inputs."""

    lines = [
        f"# Bounty Radar — {now.strftime('%Y-%m-%d %H:%M')} UTC",
        "",
        f"Source: {source.source} ({len(source.items)} items)"
        f"{' · offline' if offline else ''}",
        f"Showing {len(scores)} of {len(source.items)} fetched items, ranked by "
        "deterministic expected value.",
        "",
        "| # | Work item | Score | EV | Closes | Field |",
        "|---|---|---|---|---|---|",
    ]
    for index, score in enumerate(scores, start=1):
        item = score.item
        lines.append(
            f"| {index} | [{_cell(item.title)}]({item.url}) | ${score.value:.2f} | "
            f"${score.ev_usd:.2f} | {hours_label(score.hours_left)} | "
            f"{item.submissions} subs / {item.places} places |"
        )
    lines.append("")

    lines.append("## New since the last run")
    if new_ids:
        for score in scores:
            if score.item.id in new_ids:
                lines.append(f"- **{_cell(score.item.title)}** — {score.reason}")
        if not any(score.item.id in new_ids for score in scores):
            lines.append(f"- {len(new_ids)} new item(s) outside the shown slice")
    else:
        lines.append("- none (every item in this run was already in memory)")
    lines.append("")

    if gate:
        lines.append("## Approval gate")
        lines.append(
            f"- `fetch_work_items` → {gate['read']['decision']} "
            f"({gate['read']['reason_code']})"
        )
        lines.append(
            f"- `write_submission_draft` → {gate['write']['decision']} "
            f"({gate['write']['reason_code']}) — not executed"
        )
        lines.append("")

    if summary_text:
        lines.append("## Model readout")
        lines.append("")
        lines.append(summary_text)
        lines.append("")

    lines.extend(
        [
            "## Method",
            "",
            "Score = max(0, pot/places × min(1, 1500/submissions) − fee) × deadline factor.",
            "Deadline factor: 0 when expired, 0.7 under 6h, 1.0 from 6h to 96h, 0.85 beyond.",
            "No model touches the arithmetic; the model only reads the ranked shortlist.",
            "",
        ]
    )
    return "\n".join(lines)


def _run(args: argparse.Namespace) -> int:
    if args.offline and args.provider == "local":
        print("--offline and --provider local are mutually exclusive", file=sys.stderr)
        return 2
    now = _now(args.now)
    provider = "echo" if args.offline else args.provider
    offline = provider == "echo" and args.offline

    base_url = os.environ.get("OPENCODE_GO_BASE_URL", DEFAULT_BASE_URL)
    model = os.environ.get("OPENCODE_GO_MODEL", DEFAULT_MODEL)
    if provider == "local":
        if not os.environ.get(KEY_ENV, "").strip():
            print(f"{KEY_ENV} is not set; export it before --provider local", file=sys.stderr)
            return 2
        problem = _proxy_reachable(base_url)
        if problem:
            print(
                f"local model proxy unreachable at {base_url} ({problem}).\n"
                "start it with: python scripts/opencode_proxy.py",
                file=sys.stderr,
            )
            return 2

    source = fetch_work(
        now=now,
        offline=args.offline,
        data_path=args.data,
        # Fetch the whole page (up to 100) and let --limit only cut the brief.
        limit=100,
    )
    scores = rank(source.items, now, limit=args.limit)

    agent = BountyAgent(
        _state_dir(),
        provider="openai" if provider == "local" else "echo",
        model=model,
        base_url=base_url,
        offline=args.offline,
        data_path=args.data or "",
        limit=args.limit,
    )
    seen = agent.seen_ids()
    new_ids = {item.id for item in source.items if item.id not in seen}
    gate = agent.policy_gate()
    agent.session_turn()

    prompt = "\n".join(
        [
            f"Ranked open work as of {now.strftime('%Y-%m-%d %H:%M')} UTC:",
            *[
                f"{index}. {score.item.title} — ${score.value:.2f} score, "
                f"{hours_label(score.hours_left)} left, {score.reason}"
                for index, score in enumerate(scores, start=1)
            ],
            "Which should be done first and which should be skipped?",
        ]
    )
    agent.delegate_summary(prompt)
    titles = {item.id: item.title for item in source.items}
    agent.remember([item.id for item in source.items], titles)
    agent.diagnostics()

    blocks = dict(agent.report.blocks)
    blocks["memory"] = {
        "status": "pass" if agent.memory is not None else "not-exercised",
        "detail": (
            f"{len(seen)} seen id(s) read before, {len(new_ids)} new; "
            f"{len(source.items)} id(s) upserted after"
            if agent.memory is not None
            else "runtime memory service unavailable"
        ),
    }
    run_dir = _run_dir()
    blocks["artifact"] = block(
        "pass", f"wrote {run_dir.name}/brief.md and {run_dir.name}/run-record.json"
    )

    rough_edges = []
    if source.error:
        rough_edges.append(f"data source fell back: {source.error}")
    rough_edges.extend(f"data source note: {note}" for note in source.notes)
    if provider == "local":
        rough_edges.append(
            "model replies arrive prefixed with the agent name; the brief strips it"
        )
    rough_edges.append(
        "Agent tool registration is run-scoped (openminion/api/agent.py), so the "
        "tools are also registered with build_registrar to stay in the registry"
    )

    tokens = dict(agent.report.token_usage) if provider == "local" else {}
    if tokens:
        tokens["total"] = {
            "input_tokens": sum(
                int(part.get("input_tokens") or 0) for part in tokens.values()
            ),
            "output_tokens": sum(
                int(part.get("output_tokens") or 0) for part in tokens.values()
            ),
        }

    record = build_record(
        sdk_version=sdk_version(),
        now_iso=iso_now(now),
        offline=offline,
        provider={
            "name": provider,
            "model": model if provider == "local" else "echo",
            "base_url": base_url if provider == "local" else "",
        },
        source={
            "kind": source.source,
            "detail": source.detail,
            "raw_count": source.raw_count,
            "error": source.error,
            "notes": source.notes,
        },
        counts={
            "fetched": len(source.items),
            "ranked": len(scores),
            "new": len(new_ids),
            "seen_before": len(seen),
        },
        blocks=blocks,
        rough_edges=rough_edges,
        artifacts=[f"{run_dir.name}/brief.md", f"{run_dir.name}/run-record.json"],
        token_usage=tokens,
    )
    brief = render_brief(
        scores=scores,
        new_ids=new_ids,
        source=source,
        gate=gate,
        summary_text=agent.report.summary_text,
        now=now,
        offline=offline,
    )
    paths = agent.write_artifact(run_dir, brief, record)
    agent.close()

    print(f"items: {len(source.items)} from {source.source}, {len(new_ids)} new")
    print(f"brief:  {paths[0]}")
    print(f"record: {paths[1]}")
    return 0


def _probe(_args: argparse.Namespace) -> int:
    sys.path.insert(0, str(REPO_ROOT))
    from probes.run_all import run_probes, write_report

    report = run_probes()
    path = write_report(report, REPO_ROOT / "findings" / "probe-report.json")
    for probe in report["probes"]:
        print(f"{probe['status']:14} {probe['surface']:20} {probe['reason']}")
    print(f"report: {path}")
    return 0 if all(p["status"] != "fail" for p in report["probes"]) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bounty-radar", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="rank open work and write a brief")
    run.add_argument("--offline", action="store_true", help="no network, no model")
    run.add_argument("--limit", type=int, default=8, help="items to show (default 8)")
    run.add_argument("--data", help="read work items from this JSON file")
    run.add_argument(
        "--provider",
        choices=("echo", "local"),
        default="echo",
        help="echo = SDK offline provider; local = proxy on 127.0.0.1:8765",
    )
    run.add_argument("--now", help="ISO-8601 reference time (default: real UTC now)")
    run.set_defaults(func=_run)

    probe = sub.add_parser("probe", help="probe SDK surfaces, write a JSON report")
    probe.set_defaults(func=_probe)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
