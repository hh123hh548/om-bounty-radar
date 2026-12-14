# Submission notes — Cortensor Hackathon #5

**Project:** Bounty Radar — an OpenMinion 0.1 agent that ranks paid work into a daily brief.
**Repository:** https://github.com/hh123hh548/om-bounty-radar
**Demo video:** https://github.com/hh123hh548/om-bounty-radar/blob/main/demo.mp4 (2:07)
**SDK:** openminion 0.1.26, Python 3.12.3, Ubuntu (WSL2)

## What it is

A small agent that runs one repeatable workflow: it fetches open paid work, scores it by expected value per
place, asks a model to judge the shortlist, requires approval before anything leaves the machine, remembers what
it has already seen, and writes a brief plus a run record naming every SDK surface it touched.

It is deliberately small. The point is not a polished app; it is a working agent whose building blocks are
visible and whose failures are written down.

## What the entry contains

| Path | What it is |
|---|---|
| `src/bounty_radar/agent.py` | the OpenMinion runtime: two tools, the approval gate, durable memory, subagent delegation |
| `src/bounty_radar/model.py` | the deterministic scorer (EV per place, fee penalty, deadline window) |
| `probes/` | seven probes, one per SDK surface, each returning pass / fail / not-exercised with a reason |
| `findings/BUILDING_BLOCKS.md` | what was exercised, what was called, with evidence |
| `findings/WHAT_WE_LEARNED.md` | six concrete findings with file and line, plus two doc/code disagreements |
| `evidence/` | the briefs and run records produced on this machine, offline and model-backed |
| `tests/` | 18 tests: scorer arithmetic, offline end to end, memory de-duplication, the refusal path, the proxy |

## Building blocks tested (summary)

| Surface | Result |
|---|---|
| Provider configuration (`OpenMinionConfig`, custom OpenAI-compatible base URL) | pass |
| Tool registration (`@openminion.tool` + registrar, read and write scopes) | pass, with a caveat about run-scoped lifetime |
| Permission policy (`runtime.action_policy.check`, `require_confirm`) | pass; there is no `deny`, only `allow` and `require_confirm` |
| Memory (write and list, survives across processes) | pass; no public Python writer, only an internal service |
| Session (`Agent.run`, `run_state`, `session_id`, stats) | pass |
| Subagent (`openminion.api.subagent`, isolated turn) | pass; documented memory posture is not constructible |
| Diagnostics (`runtime_posture()`) | pass, 9 keys |

## What we learned (short version)

1. **Tool registration is run-scoped.** After `agent.run()` the tools are gone from `runtime.tools`
   (`api/agent.py:344`). Registering through the registrar first makes them reusable.
2. **The echo provider refuses a model override** (`base/config/runtime/profile.py:165`), so a deterministic
   offline run has to pass no model at all.
3. **Documented subagent memory cannot be built.** `API_COMPATIBILITY.md:232` describes `read_only_bounded`;
   `api/handoff.py:292` raises `ValueError("developer subagent memory grants are not bound in v1")`.
4. **The policy has no hard denial.** `default_action` is `Literal["allow", "require_confirm"]`
   (`modules/policy/models.py:208`); a real block needs a `block` rule, which can never be approved.
5. **Memory has no public Python write path.** The docs point at `memctl`/HTTP; the reachable writer is
   `modules/memory/runtime/assembly.py:26`.
6. **Token stats do not name the served model.** The response names it, `AgentRunResult.stats` does not, so a
   run record has to read it from the provider response.

The full versions, with reproduction steps and the exact error text, are in `findings/WHAT_WE_LEARNED.md`.

## Reproduce

```bash
git clone https://github.com/hh123hh548/om-bounty-radar
cd om-bounty-radar
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
bounty-radar run --offline      # no network, no model
bounty-radar probe              # the building-block probes
python -m pytest -q             # 18 tests
```

The model-backed path used a local proxy that speaks OpenAI-compatible HTTP and adds the provider's session
header; `scripts/opencode_proxy.py` is in the repository, and the key is read from the environment only.

## Honest scope

Not exercised, and said so rather than guessed: delegated subagent memory, streaming deltas, the local HTTP
memory endpoints, and any Portal or Gemma4 integration (no access was granted during the build window).
