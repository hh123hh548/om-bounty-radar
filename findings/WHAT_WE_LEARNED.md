# What we learned

Everything below was observed while building and running this entry against
openminion **0.1.26** on **Python 3.12.3** / WSL2. File references are to
`D:\makefun\work\cortensor\openminion` at the version installed in
`/home/john/omvenv`. Where the SDK documentation and the code disagree, both
sides are quoted.

## What worked exactly as advertised

* `APIRuntime.from_config_path(...)` accepted a hand-written config, both for
  the keyless `echo` provider and for an OpenAI-compatible provider pointed at
  `http://127.0.0.1:8765/v1`. There was **no** block on a local HTTP base URL:
  the model run succeeded on the first attempt.
* `@openminion.tool` produced an args model, a description and a risk scope;
  `openminion.tools.build_registrar(family).register(registry)` installed both
  tools and their exposure profiles.
* `runtime.action_policy.check(invocation, context)` returned a full
  `PolicyDecision` (decision, reason_code, risk, confirmation preview).
* `Agent.run` worked with both providers and returned `run_state`,
  `session_id`, `run_id` and a `stats` dict (`input_tokens`, `output_tokens`,
  `llm_calls`, `tool_calls`).
* `subagent(parent, ...)` returned a child with a real `SubagentRunContext`
  and the child's `run()` returned a normalised `AgentRunResult`.

## Rough edge 1 — tool registration on an Agent is run-scoped

`Agent._run_once` enters `registry.temporary_registration_scope()`
(`src/openminion/api/agent.py:344`), adds the decorated tools in
`_register_tools_for_run` (`:202`) and removes them in `_unregister_tools`
(`:268`) inside a `finally`. Consequence, verified directly:

```text
registry has tool before? False
... agent.run(...)
registry after: False
```

So an app that wants the tools visible to probes, diagnostics or a later call
cannot rely on `Agent(tools=[...])` alone. This project registers the same
families first with `build_registrar(...).register(runtime.tools)` and then
hands the functions to `Agent`, which reuses the existing specs instead of
re-adding them. This is not a bug report — the scoping is deliberate — but it is
the single most surprising thing in the SDK's tool story.

## Rough edge 2 — the echo provider refuses a model override

`Agent(..., model="echo")` raises:

```text
openminion.base.config.base.ConfigError:
Runtime model overrides are not supported for the echo provider.
```

Source: `src/openminion/base/config/runtime/profile.py:165-167`. The offline
path therefore pins nothing and reports `model: "echo"`; do not pass `model=` to
an echo-provider agent.

## Rough edge 3 — subagent memory is documented but rejected by the constructor

`API_COMPATIBILITY.md:230-233` says:

> `SubagentRunContext.memory_posture` accepts the closed values `none` and
> `read_only_bounded`; serialized string compatibility is retained.

But `subagent()` (`src/openminion/api/handoff.py:292-293`) raises for either
non-default value:

```python
if memory_posture != "none" or memory_grant_id:
    raise ValueError("developer subagent memory grants are not bound in v1")
```

So the type accepts `read_only_bounded` while the only constructible path
rejects it. We exercised subagents with `memory_posture="none"` and recorded
delegated memory as **not exercised** rather than pretending otherwise.

Also, `subagent()` calls `parent._ensure_runtime()`
(`src/openminion/api/handoff.py:295`), so a child cannot be created before the
parent has a runtime, and the child shares that runtime rather than owning one.

## Rough edge 4 — "deny by default" is not a policy value

`PolicyConfig.default_action` is `Literal["allow", "require_confirm"]`
(`src/openminion/modules/policy/models.py:208`). There is no `deny`. A hard
denial is only possible through a rule with `mode="block"`
(`src/openminion/modules/policy/runtime/action_policy.py:54-65`), and a blocked
rule cannot be approved at all.

This project therefore expresses "cannot run without approval" as
`default_action="require_confirm"` plus an `ask` rule for
`write_submission_draft`. The live decision is `REQUIRE_CONFIRM` /
`CONFIG_RULE_ASK`, and because no `approval_callback` is supplied, the handler
is never invoked. That is the honest reading of "deny-by-default" in 0.1.26.

## Rough edge 5 — durable memory has no documented Python write API

`docs/memory-namespace-queries.md:6` says memory is exposed "through `memctl`
and the local HTTP API", and `API_COMPATIBILITY.md:194-195` lists only
`POST /memory/records/list` and `/search` as operator query surfaces. The
package-level export is `MemoryBundle` (portability), not a record writer.

The only write path we could reach from Python is the runtime's internal
assembly: `runtime.runtime_memory_assembly.service`
(`src/openminion/modules/memory/runtime/assembly.py:26`), a `MemoryService` with
`write_record` and `list`. It works well and survives process restarts, but it
is an internal composition field, not part of the promised public API. An app
built only on documented surfaces could not implement cross-run memory without
shelling out to `memctl`.

`runtime.memory_queries` is the read-side gateway adapter
(`list_records`, `search_records`) and has no method to write an arbitrary
record; its write-shaped methods are session-summary helpers, not a general
record store.

## Small things

* The gateway prefixes model replies with the agent name (`bounty-radar: ...`).
  An early direct call to the same endpoint returned `OK` with no prefix; with
  the SDK system prompt the prefix is present. The brief strips that one prefix.
  One earlier subagent reply arrived wrapped as `respond(answer="...")`; the
  second run returned clean prose, so the wrapper is model behaviour, not SDK
  formatting, and the app stores model text verbatim.
* `AgentRunResult.stats` carries token counts but not the response model id.
  The proxy logs the id the upstream response names:
  **`deepseek-v4.1-flash`** for every call (requested as
  `opencode-go/deepseek-v4.1-flash`).
* Real model run cost (Go billing): **13,913 input / 2,084 output tokens**
  across the parent turn plus subagent (SDK stats; the subagent reported
  7,112 input / 1,645 output), `cost: 0` on every response.

## The local model endpoint (not SDK)

* It is OpenAI-compatible at `https://opencode.ai/inference/openai/v1`, but it
  requires `x-opencode-session` on every request; without it the response is
  `{"type":"error","error":{"type":"MissingSessionID"}}`.
* A request without a normal `User-Agent` is rejected by Cloudflare with
  **HTTP 403 `error code: 1010`**. `urllib`'s default `Python-urllib/3.12`
  triggers it; any explicit agent string (`bounty-radar-proxy/0.1`) passes.
  This is why the proxy sets a UA in addition to the session and auth headers.
* `max_tokens=8` is entirely consumed by reasoning tokens on this model and
  returns empty content; give it room (the project uses the SDK defaults).

## The data source (not SDK)

`GET https://make.fun/api/competitions?limit=100` returns **resolved** work by
default. `status=open` is required to get open bounties:

```text
?limit=100          -> 100 items, all status=resolved
?limit=100&status=open -> 100 items, all status=open
```

Fields used by the loader (`potUsd`, `paidPlaces`, `submissionCount`,
`entryFeeUsd`, `deadline`, `url`) are present on open items; `url` is relative
and `entryFeeUsd` is null on most. The bundled sample keeps the same field
names but stores `deadline_hours` instead of an absolute deadline so offline
scoring stays meaningful whenever it is replayed.

## What we did not exercise, and why

| Surface | Why not |
|---|---|
| Delegated memory to a subagent | `subagent()` raises `ValueError` for any posture except `none` (`handoff.py:292`) |
| Model override on the echo provider | SDK raises `ConfigError` (`profile.py:165`) |
| Local HTTP memory endpoints | Out of scope for a CLI; no server is started |
| Streaming deltas (`run_stream`) | The workflow is one non-streamed turn; no claim made |
| `memctl` CLI memory writes | Would bypass the Python runtime under test |
