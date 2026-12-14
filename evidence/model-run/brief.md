# Bounty Radar — 2026-12-14 09:17 UTC

Source: network (100 items)
Showing 6 of 100 fetched items, ranked by deterministic expected value.

| # | Work item | Score | EV | Closes | Field |
|---|---|---|---|---|---|
| 1 | [Sharpe-ratio climb desk round: Thursday 10 December 2026](https://make.fun/bounty/desk-sharpe-climb-20261210) | $6.13 | $6.63 | 3d | 186 subs / 50 places |
| 2 | [Chromatic Blitz: Fastest Graph Coloring Solver](https://make.fun/bounty/u-bryanphan-chromatic-blitz-fastest-graph-coloring-01127639) | $4.47 | $6.22 | 21h | 74 subs / 5 places |
| 3 | [Nonogram Blitz: Fastest Solver Wins](https://make.fun/bounty/u-hamsyh-nonogram-blitz-fastest-solver-wins-73986aee) | $4.25 | $5.75 | 3d | 75 subs / 5 places |
| 4 | [15-Puzzle Speed Sprint: Optimal Solvers, Least CPU](https://make.fun/bounty/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea) | $4.25 | $6.50 | 5d | 62 subs / 5 places |
| 5 | [Sokoban Blitz: Fewest-Push Solver in Least CPU](https://make.fun/bounty/u-bryanphan-sokoban-blitz-fewest-push-solver-in-least-10104419) | $3.75 | $5.21 | 2d | 62 subs / 5 places |
| 6 | [Exact Cover Blitz: Fastest 64-Board Solver Wins](https://make.fun/bounty/u-bryanphan-exact-cover-blitz-fastest-64-board-solver-8304666b) | $3.70 | $5.40 | 22h | 72 subs / 5 places |

## New since the last run
- **Sharpe-ratio climb desk round: Thursday 10 December 2026** — $6.63 EV/entrant at 186 submissions (1.00x field), 75h left, fee $0.50
- **Chromatic Blitz: Fastest Graph Coloring Solver** — $6.22 EV/entrant at 74 submissions (1.00x field), 21h left, fee $1.75
- **Nonogram Blitz: Fastest Solver Wins** — $5.75 EV/entrant at 75 submissions (1.00x field), 68h left, fee $1.50
- **15-Puzzle Speed Sprint: Optimal Solvers, Least CPU** — $6.50 EV/entrant at 62 submissions (1.00x field), 118h left, fee $1.50, long-dated
- **Sokoban Blitz: Fewest-Push Solver in Least CPU** — $5.21 EV/entrant at 62 submissions (1.00x field), 48h left, fee $1.46
- **Exact Cover Blitz: Fastest 64-Board Solver Wins** — $5.40 EV/entrant at 72 submissions (1.00x field), 22h left, fee $1.70

## Approval gate
- `fetch_work_items` → ALLOW (READ_ONLY_ALLOW)
- `write_submission_draft` → REQUIRE_CONFIRM (CONFIG_RULE_ASK) — not executed

## Model readout

**First:** #2 Chromatic Blitz — $6.22 EV on the smallest field of the urgent set (74), and 21h is the tightest clock that still pays to start now.

**Skip:** #1 Sharpe-ratio climb desk — 186 entrants (2.5x every other field) dilutes the $6.63 edge, it's a desk-style round rather than a build, and 3 days of slack means starting now buys nothing.

**Then:** #6 Exact Cover if #2 lands early — same 21–22h window, $5.40 EV clears the $1.70 fee.

**Deprioritize:** #5 Sokoban — lowest score and EV, and 48h makes it the natural casualty of a two-item week.

**Ignore:** #4 15-Puzzle — long-dated at 118h; revisit after the blitz window closes.

## Method

Score = max(0, pot/places × min(1, 1500/submissions) − fee) × deadline factor.
Deadline factor: 0 when expired, 0.7 under 6h, 1.0 from 6h to 96h, 0.85 beyond.
No model touches the arithmetic; the model only reads the ranked shortlist.
