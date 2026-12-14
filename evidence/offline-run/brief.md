# Bounty Radar — 2026-12-14 09:22 UTC

Source: bundled-sample (10 items) · offline
Showing 8 of 10 fetched items, ranked by deterministic expected value.

| # | Work item | Score | EV | Closes | Field |
|---|---|---|---|---|---|
| 1 | [Jailbreak the Vault, round two](https://make.fun/bounty/jailbreak-the-vault-02) | $100.00 | $100.00 | 9h | 480 subs / 1 places |
| 2 | [BTC ledger: trade 14 assets, keep the most](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets) | $42.50 | $50.00 | 5d | 1200 subs / 10 places |
| 3 | [Design make.fun's second sticker](https://make.fun/bounty/makefun-sticker-02) | $12.50 | $12.50 | 2d | 219 subs / 20 places |
| 4 | [Write the next make.fun tagline](https://make.fun/bounty/makefun-tagline-02) | $6.02 | $6.02 | 3d | 3117 subs / 20 places |
| 5 | [64-instance 2-SAT sprint](https://make.fun/bounty/u-bryanphan-64-instance-2-sat-sprint) | $5.18 | $6.24 | 1d | 198 subs / 5 places |
| 6 | [Regex golf: shortest pattern wins](https://make.fun/bounty/u-quiet-condor-regex-golf) | $2.12 | $2.50 | 8d | 9000 subs / 5 places |
| 7 | [Token Radar: find the mispriced token](https://make.fun/bounty/token-radar-01) | $2.11 | $2.11 | 8h | 94166 subs / 10 places |
| 8 | [Fastest CSV key/value aggregator in Node](https://make.fun/bounty/u-bryanphan-fastest-csv-key-value-aggregator) | $1.50 | $2.00 | 20h | 26 subs / 3 places |

## New since the last run
- **Jailbreak the Vault, round two** — $100.00 EV/entrant at 480 submissions (1.00x field), 9h left
- **BTC ledger: trade 14 assets, keep the most** — $50.00 EV/entrant at 1200 submissions (1.00x field), 120h left, long-dated
- **Design make.fun's second sticker** — $12.50 EV/entrant at 219 submissions (1.00x field), 48h left
- **Write the next make.fun tagline** — $6.02 EV/entrant at 3117 submissions (0.48x field), 72h left
- **64-instance 2-SAT sprint** — $6.24 EV/entrant at 198 submissions (1.00x field), 30h left, fee $1.06
- **Regex golf: shortest pattern wins** — $2.50 EV/entrant at 9000 submissions (0.17x field), 200h left, long-dated
- **Token Radar: find the mispriced token** — $2.11 EV/entrant at 94166 submissions (0.02x field), 8h left
- **Fastest CSV key/value aggregator in Node** — $2.00 EV/entrant at 26 submissions (1.00x field), 20h left, fee $0.50

## Approval gate
- `fetch_work_items` → ALLOW (READ_ONLY_ALLOW)
- `write_submission_draft` → REQUIRE_CONFIRM (CONFIG_RULE_ASK) — not executed

## Method

Score = max(0, pot/places × min(1, 1500/submissions) − fee) × deadline factor.
Deadline factor: 0 when expired, 0.7 under 6h, 1.0 from 6h to 96h, 0.85 beyond.
No model touches the arithmetic; the model only reads the ranked shortlist.
