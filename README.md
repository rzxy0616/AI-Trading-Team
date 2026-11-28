# AI-Trading-Team

[![CI — Safety Tests](https://github.com/rzxy0616/AI-Trading-Team/actions/workflows/main.yml/badge.svg?branch=main)](https://github.com/rzxy0616/AI-Trading-Team/actions/workflows/main.yml)

AI Multi-Agent Trading System — **paper trading only**. Six agents, one job each, with
hard risk gates, per-order user approval and a tamper-evident journal.

> This repository contains no live-trading code path. The only broker implementation is
> `PaperBroker`. Real-money orders are structurally impossible here.

## Agents

| # | Agent | Job | Code |
|---|---|---|---|
| 1 | **Scout** | scan markets, propose setups, never trade | `agents/scout.py` |
| 2 | **Lab** | backtest rules, mandatory out-of-sample report | `agents/lab.py` |
| 3 | **Shield** | independent risk approval/rejection, kill switch | `agents/shield.py`, `risk.py` |
| 4 | **Pilot** | execute only the exact user-approved paper order | `agents/pilot.py` |
| 5 | **Journal** | append-only hash-chained audit trail | `journal.py`, `agents/reporter.py` |
| 6 | **Coordinator** | only user-facing agent; never approves or executes | `agents/coordinator.py` |

Agent prompts live in `config/agents/` (`scout.md`, `lab.md`, `shield.md`, `pilot.md`,
`journal.md`, `coordinator.md`, plus `README.md` index).

## Hard limits (enforced in code, validated at startup)

- Paper account only, reference balance **3000 USD**, `live_trading_enabled: false`
- Max planned loss per trade **15 USD** (also capped at 0.5% of equity)
- Max daily loss **90 USD**; halt after **3 consecutive losses**
- No stop-loss → rejected; stale quote → rejected; unknown contract spec → rejected
- Duplicate order signature → rejected; changed order after approval → approval void
- Kill switch is sticky and only clears via explicit `manual_restart(requested_by="user")`

`config.validate_safety_invariants()` refuses to load a config that loosens any of these.

## Quickstart

```bash
pip install -r requirements.txt
pip install -e ".[dev]"

python scripts/check_safety.py     # fail closed if config was loosened
python scripts/example_cycle.py    # offline demo: Scout -> Shield -> approval -> Pilot -> Journal
python -m pytest -q tests/         # 44 safety tests
```

## Layout

```
config/
  risk_rules.yaml               # limits, paper-only flags, kill switch
  market_rules.yaml             # markets, sessions, strategies, data-quality filters
  backtest_rules.yaml           # recovered from the mangled path; Lab must stay paper-only
  agents/                       # six agent prompts + index
src/ai_trading_team/
  config.py  models.py  state.py  risk.py  broker.py  journal.py
  specs.py  pipeline.py
  agents/    base.py scout.py lab.py shield.py pilot.py reporter.py coordinator.py
tests/                          # config, risk, approval, journal, scout, lab, pipeline
scripts/                        # check_safety.py, example_cycle.py
```

## Approval protocol

Every order is presented with instrument, direction, entry, quantity, stop-loss and
take-profit, max estimated loss including costs, Shield decision, and the paper account id.
Execution waits for the user's **explicit approval of that exact order signature**; any change
requires a new approval. Silence is never approval.

## What changed in this pass

Workflow (`.github/workflows/main.yml`) fixes: it referenced a non-existent `tests/` directory
so every run failed; it had no pip cache, no concurrency cancellation and no config gate.
Now: tests exist, dependencies are cached, concurrent runs cancel, `compileall` +
`scripts/check_safety.py` run before pytest, and the matrix is explicit.

Cleanup: the repo had junk files committed under `config/agents/config/config/` — including a
misplaced `src/main.py`, a broken test path, and `backtest_rules.yaml`. `backtest_rules.yaml`
was recovered to `config/backtest_rules.yaml` (now validated at startup); the rest was removed.

Config cleanup: `market_rules.yaml` moved out of the accidental
`config/agents/config/market_rules.yaml` path to `config/market_rules.yaml`, and gained the
explicit `max_quote_age_seconds: 60` threshold used by Scout and Shield.
