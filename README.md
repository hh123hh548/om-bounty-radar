# Bounty Radar — an OpenMinion 0.1 agent for paid-work triage

**Cortensor Hackathon #5 entry.** A small agent built on the [OpenMinion](https://github.com/openminion/openminion)
0.1 Python SDK that turns a list of paid work items into a ranked daily brief, with a human approval gate before any
outward action, durable memory of what it has already seen, and a per-run record that says exactly which SDK building
blocks it exercised.

It is not a demo of a chatbot. It runs one repeatable workflow an operator actually needs: *what is worth doing today,
what did we already look at, and what would we submit.*

## What it does

1. **Fetch** — reads open work from public APIs (make.fun bounties; a JSON file in offline mode).
2. **Score** — a deterministic scorer ranks items by payout per place, field size and deadline, so the model's job is
   judgement on the top slice, not arithmetic on everything.
3. **Judge** — the model reads the shortlist and writes a recommendation per item with a one-line reason.
4. **Gate** — anything that would leave the machine (a submission draft) requires explicit approval; the tool is
   registered with a deny-by-default policy.
5. **Remember** — items already seen are carried in a durable memory record, so a second run only reports what is new.
6. **Report** — one markdown artifact per run plus `run-record.json`: the building blocks touched, their outcome, and
   any rough edge found along the way.

## Why it is shaped this way

The hackathon scores findings about OpenMinion's building blocks at 25%, so the agent is written to *touch* them rather
than to hide them: sessions, tools and their contracts, permission policy, memory, subagent delegation, and diagnostics.
`findings/BUILDING_BLOCKS.md` is the result of running the probe suite, and it is part of the entry, not an afterthought.

## Install

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Python 3.11+ is required by the SDK; this was built on 3.12.

## Run

```bash
# offline, no model, no network: exercises the whole pipeline deterministically
bounty-radar run --offline

# optional: score a specific file instead of the live API
bounty-radar run --offline --data tests/data/open_work.json
```

Every run writes `runs/<timestamp>/brief.md` and `runs/<timestamp>/run-record.json`;
durable "seen item" memory lives under `.bounty-radar/` (override with
`BOUNTY_RADAR_STATE` and `BOUNTY_RADAR_RUNS`).

## Run with a model

The model endpoint is OpenAI-compatible but requires an `x-opencode-session`
header, so the project ships a small local proxy (`scripts/opencode_proxy.py`)
that adds it and forwards to `https://opencode.ai/inference/openai/v1`.

```bash
# terminal 1
export OPENCODE_GO_KEY=...            # read only by the proxy; never written to a file
python scripts/opencode_proxy.py      # listens on 127.0.0.1:8765

# terminal 2
bounty-radar run --provider local --limit 8
```

Three environment variables matter:

| Variable | Default | Meaning |
|---|---|---|
| `OPENCODE_GO_KEY` | required | bearer key; the proxy injects it, the SDK config references the env var by name only |
| `OPENCODE_GO_BASE_URL` | `http://127.0.0.1:8765/v1` | OpenAI-compatible base URL the SDK is pointed at |
| `OPENCODE_GO_MODEL` | `opencode-go/deepseek-v4.1-flash` | model id sent by the SDK |

The SDK receives a `custom-openai-compatible` provider profile written into
`.bounty-radar/openminion/agents.json`; the API key stays in the environment.

## Probe the SDK

```bash
bounty-radar probe            # runs the building-block probes, writes findings/probe-report.json
```

## Layout

```
src/bounty_radar/    agent, scorer, tools, memory, run record
probes/              building-block probes, one per SDK surface
scripts/             local OpenAI-compatible proxy for the model endpoint
findings/            BUILDING_BLOCKS.md, WHAT_WE_LEARNED.md, probe reports
tests/               deterministic tests, no network and no model
```

## Status and honesty

Nothing here claims more than it did. The probe report records a pass, a fail or a "not exercised" for every surface;
what failed is written down in `findings/` with the version, the platform and the reproduction steps. Anything the SDK
did not let me reach is listed as not exercised rather than guessed.

## Licence

Apache-2.0, matching the SDK it builds on.

## Evidence in this repository

evidence/ holds what the code actually produced on this machine:

- evidence/offline-run/ — ounty-radar run --offline, no network and no model.
- evidence/model-run/ — ounty-radar run --provider local, through scripts/opencode_proxy.py to a real
  model (opencode-go/deepseek-v4.1-flash), with the brief it wrote and the run record's token counts.
- evidence/probe-report.json — the building-block probe results, the same file ounty-radar probe writes.
