"""The OpenMinion-facing part: runtime, tools, policy gate, memory, subagent.

Everything here uses the SDK's real names from openminion 0.1.26:

* ``APIRuntime.from_config_path`` for the runtime,
* ``openminion.tool`` + ``openminion.tools.build_registrar`` for tools,
* ``runtime.action_policy`` for the approval gate,
* ``runtime.runtime_memory_assembly.service`` for durable memory,
* ``openminion.api.subagent`` for delegation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import openminion
from openminion.api import APIRuntime, Agent, subagent
from openminion.base.config import OpenMinionConfig, save_config
from openminion.modules.memory.interfaces import ListQueryOptions
from openminion.tools import build_registrar, tool

AGENT_ID = "bounty-radar"
MEMORY_SCOPE = f"agent:{AGENT_ID}"
DEFAULT_MODEL = "opencode-go/deepseek-v4.1-flash"
DEFAULT_BASE_URL = "http://127.0.0.1:8765/v1"
KEY_ENV = "OPENCODE_GO_KEY"

PARENT_PROMPT = "Reply with the single word READY."
DRAFT_TOOL = "write_submission_draft"
FETCH_TOOL = "fetch_work_items"


def build_config(
    config_path: Path,
    *,
    provider: str,
    model: str,
    base_url: str,
) -> Path:
    """Write the minimal OpenMinion config this agent needs and return its path.

    ``provider="echo"`` is the offline path: the SDK's keyless echo provider,
    no network, deterministic replies. ``provider="openai"`` points the
    OpenAI-compatible adapter at the local proxy's ``base_url``.
    """

    profile: dict[str, Any] = {
        "name": AGENT_ID,
        "provider": provider,
        "default_channel": "console",
    }
    payload: dict[str, Any] = {
        "default_agent": AGENT_ID,
        "agents": {AGENT_ID: profile},
        "action_policy": {
            "mode": "auto",
            # Deny-by-default for anything with side effects: a non-read tool
            # needs an explicit approval before it may run.
            "default_action": "require_confirm",
            "allow_read_only_without_prompt": True,
            "rules": [
                {"match": {"tool_name": DRAFT_TOOL}, "mode": "ask"},
            ],
        },
        "runtime": {"memory_enabled": True, "telemetry_enabled": False},
        "storage": {
            "backend": "sqlite",
            "path": str(config_path.parent / "state" / "openminion.db"),
        },
    }
    if provider == "openai":
        identity = {
            "model_family": "deepseek",
            "service_vendor": "unknown",
            "transport_adapter": "openai_chat",
            "wire_protocol_family": "openai_chat_completions",
        }
        payload["providers"] = {
            "openai": {
                "api_key": "",
                "api_key_env": KEY_ENV,
                "base_url": base_url,
                "model": model,
                "provider_identity": identity,
            }
        }
        profile["model_connections"] = {
            "custom-openai-compatible": {
                "default": True,
                "display_name": "Local opencode proxy",
                "models": [model],
                "provider": "openai",
                "provider_config_overrides": {
                    "api_key": "",
                    "api_key_env": KEY_ENV,
                    "base_url": base_url,
                    "provider_identity": identity,
                },
            }
        }
    save_config(OpenMinionConfig.from_dict(payload), str(config_path))
    return config_path


def build_tools(
    draft_dir: Path,
    *,
    default_data_path: str = "",
    default_offline: bool = False,
    default_limit: int = 50,
):
    """Create the two decorated tools bound to this run's defaults."""

    @tool(
        name=FETCH_TOOL,
        min_scope="READ_ONLY",
        idempotent=True,
        description="Read open make.fun bounty work items.",
    )
    def fetch_work_items(
        data_path: str = default_data_path,
        offline: bool = default_offline,
        limit: int = default_limit,
    ) -> dict[str, Any]:
        from .fetch import fetch_work
        from .model import utc_now

        source = fetch_work(
            now=utc_now(),
            offline=offline,
            data_path=data_path or None,
            limit=limit,
        )
        rows = [
            {"id": item.id, "title": item.title, "pot_usd": item.pot_usd}
            for item in source.items
        ]
        return {
            "ok": True,
            "content": json.dumps({"source": source.source, "count": len(rows)}),
            "data": {"source": source.source, "items": rows},
        }

    @tool(
        name=DRAFT_TOOL,
        min_scope="WRITE_SAFE",
        idempotent=False,
        description="Write a submission draft for one work item (approval required).",
    )
    def write_submission_draft(item_id: str, title: str, body: str) -> dict[str, Any]:
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in item_id)[:80]
        path = draft_dir / f"{safe}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
        return {
            "ok": True,
            "content": f"draft written to {path}",
            "data": {"path": str(path)},
        }

    return fetch_work_items, write_submission_draft


@dataclass
class AgentReport:
    """Facts and artefacts produced by one BountyAgent session."""

    blocks: dict[str, dict[str, str]] = field(default_factory=dict)
    rough_edges: list[str] = field(default_factory=list)
    seen_before: set[str] = field(default_factory=set)
    new_ids: list[str] = field(default_factory=list)
    summary_text: str | None = None
    gate: dict[str, Any] = field(default_factory=dict)
    token_usage: dict[str, Any] = field(default_factory=dict)
    session_id: str | None = None


class BountyAgent:
    """Owns one OpenMinion runtime and the SDK surfaces the run exercises."""

    def __init__(
        self,
        state_dir: Path,
        *,
        provider: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        offline: bool = False,
        data_path: str = "",
        limit: int = 50,
        draft_dir: Path | None = None,
    ) -> None:
        self.state_dir = state_dir
        self.provider_name = provider
        self.model = model
        self.base_url = base_url
        self.offline = offline
        self.data_path = data_path
        self.limit = limit
        self.draft_dir = draft_dir or state_dir / "drafts"
        self.report = AgentReport()

        root = state_dir / "openminion"
        root.mkdir(parents=True, exist_ok=True)
        self.config_path = build_config(
            root / "agents.json",
            provider=provider,
            model=model,
            base_url=base_url,
        )
        self.runtime = APIRuntime.from_config_path(
            str(self.config_path), home_root=root, data_root=root
        )

        self.fetch_tool, self.draft_tool = build_tools(
            self.draft_dir,
            default_data_path=data_path,
            default_offline=offline,
            default_limit=limit,
        )
        for func in (self.fetch_tool, self.draft_tool):
            build_registrar(func.tool_family_spec()).register(self.runtime.tools)

        # Agent's own tool registration is run-scoped, so the tools are also
        # registered above to stay visible to the registry after the turn.
        self.agent = Agent(
            instructions=(
                "You are Bounty Radar. You triage paid work and gate outward "
                "actions behind human approval."
            ),
            tools=[self.fetch_tool, self.draft_tool],
            runtime=self.runtime,
            name=AGENT_ID,
        )
        self._risk_scope = self.runtime.action_policy.temporary_tool_risks(
            {
                FETCH_TOOL: self.runtime.tools.get(FETCH_TOOL),
                DRAFT_TOOL: self.runtime.tools.get(DRAFT_TOOL),
            }
        )
        self._risk_scope.__enter__()
        self.memory = self.runtime.runtime_memory_assembly.service
        self.report.blocks["provider-config"] = {
            "status": "pass",
            "detail": (
                f"provider={provider} model={model if provider == 'openai' else 'echo'} "
                f"config={self.config_path}"
            ),
        }
        self.report.blocks["tool-registration"] = {
            "status": "pass",
            "detail": (
                "build_registrar registered "
                f"{FETCH_TOOL} (READ_ONLY) and {DRAFT_TOOL} (WRITE_SAFE); "
                "both are in runtime.tools"
            ),
        }

    # -- memory ---------------------------------------------------------

    def seen_ids(self) -> set[str]:
        if self.memory is None:
            return set()
        records = self.memory.list(ListQueryOptions(scopes=[MEMORY_SCOPE]))
        return {
            str(record.key)[len("seen:") :]
            for record in records
            if str(record.key or "").startswith("seen:")
        }

    def remember(self, item_ids: list[str], titles: dict[str, str]) -> int:
        if self.memory is None:
            return 0
        for item_id in item_ids:
            self.memory.write_record(
                scope=MEMORY_SCOPE,
                record_type="fact",
                key=f"seen:{item_id}",
                title=f"Seen work item {item_id}",
                content={"id": item_id, "title": titles.get(item_id, "")},
                tags=["bounty-radar", "seen"],
                agent_id=AGENT_ID,
            )
        return len(item_ids)

    # -- policy gate ----------------------------------------------------

    def policy_gate(self) -> dict[str, Any]:
        """Check both tools against the configured action policy.

        The draft tool must not run without approval: its decision is recorded
        and the handler is never called from here.
        """

        context = {"session_id": self.agent.session_id}
        read_decision = self.runtime.action_policy.check(
            {"tool": FETCH_TOOL, "method": "default", "args": {"limit": 5}}, context
        )
        write_decision = self.runtime.action_policy.check(
            {
                "tool": DRAFT_TOOL,
                "method": "default",
                "args": {"item_id": "preview", "title": "preview", "body": "preview"},
            },
            context,
        )
        gate = {
            "read": {
                "decision": read_decision.decision,
                "reason_code": read_decision.reason_code,
            },
            "write": {
                "decision": write_decision.decision,
                "reason_code": write_decision.reason_code,
                "reason": write_decision.reason,
                "executed": False,
            },
        }
        self.report.gate = gate
        ok = gate["read"]["decision"] == "ALLOW" and gate["write"]["decision"] != "ALLOW"
        self.report.blocks["permission-policy"] = {
            "status": "pass" if ok else "fail",
            "detail": (
                f"{FETCH_TOOL}={gate['read']['decision']}, "
                f"{DRAFT_TOOL}={gate['write']['decision']} "
                f"({gate['write']['reason_code']}); draft handler not invoked"
            ),
        }
        return gate

    # -- session + subagent ---------------------------------------------

    def session_turn(self) -> None:
        result = self.agent.run(PARENT_PROMPT, timeout_seconds=120)
        self.report.session_id = result.session_id or self.agent.session_id
        self.report.token_usage["parent"] = dict(result.stats)
        self.report.blocks["session"] = {
            "status": "pass" if result.run_state == "completed" else "fail",
            "detail": (
                f"session={self.report.session_id} run_state={result.run_state} "
                f"tokens_in={result.stats.get('input_tokens', '?')} "
                f"tokens_out={result.stats.get('output_tokens', '?')}"
            ),
        }

    def delegate_summary(self, prompt: str) -> None:
        try:
            child = subagent(
                self.agent,
                instructions=(
                    "You are a bounty triage assistant. Read the ranked list and "
                    "reply with at most five short lines: which item to do first, "
                    "which to skip, and why. No preamble."
                ),
                name="brief-writer",
            )
            result = child.run(prompt, timeout_seconds=180)
        except Exception as exc:  # noqa: BLE001 - the record must survive this
            self.report.blocks["subagent"] = {
                "status": "fail",
                "detail": f"subagent failed: {type(exc).__name__}: {exc}",
            }
            return

        context = child.subagent_context
        text = result.text.strip()
        # The gateway prefixes replies with the agent name; strip only that.
        for prefix in (f"{AGENT_ID}: ", "bounty-radar: "):
            if text.startswith(prefix):
                text = text[len(prefix) :]
        self.report.token_usage["subagent"] = dict(result.stats)
        if self.provider_name == "echo":
            self.report.blocks["subagent"] = {
                "status": "pass",
                "detail": (
                    "subagent constructed and run (context_id="
                    f"{context.context_id if context else '?'}); echo provider "
                    "reply is deterministic text, so it is not used in the brief"
                ),
            }
            return
        self.report.summary_text = text
        self.report.blocks["subagent"] = {
            "status": "pass",
            "detail": (
                f"child={child.name} context_id={context.context_id if context else '?'} "
                f"tokens_in={result.stats.get('input_tokens', '?')} "
                f"tokens_out={result.stats.get('output_tokens', '?')}"
            ),
        }

    # -- diagnostics + artifact -----------------------------------------

    def diagnostics(self) -> dict[str, Any]:
        posture = self.runtime.runtime_posture()
        self.report.blocks["diagnostics"] = {
            "status": "pass",
            "detail": f"runtime_posture keys={sorted(posture)[:6]}",
        }
        return posture

    def write_artifact(self, run_dir: Path, brief: str, record: dict[str, Any]) -> list[str]:
        run_dir.mkdir(parents=True, exist_ok=True)
        brief_path = run_dir / "brief.md"
        record_path = run_dir / "run-record.json"
        brief_path.write_text(brief, encoding="utf-8")
        record_path.write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        self.report.blocks["artifact"] = {
            "status": "pass",
            "detail": f"wrote {brief_path.name} and {record_path.name}",
        }
        return [str(brief_path), str(record_path)]

    def close(self) -> None:
        try:
            self._risk_scope.__exit__(None, None, None)
        finally:
            self.runtime.close()


def sdk_version() -> str:
    return str(openminion.__version__)


def iso_now(now: datetime) -> str:
    return now.isoformat().replace("+00:00", "Z")
