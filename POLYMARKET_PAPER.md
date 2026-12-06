# Polymarket paper research — milestone 1

This module is deliberately read-only. It uses the public Polymarket Gamma API to collect active binary markets, stores market snapshots in SQLite, and reports the top liquid outcomes.

## Safety
- Starting paper balance: USD 50.
- No wallet connection, private key, signature, CLOB order endpoint, or live order code.
- The current milestone does not create simulated trades. It only gathers observations.
- No claim of fair value or guaranteed edge is made.
- The database is local to the GitHub Actions runner unless a later, separately reviewed persistence mechanism is added.

## Run
`python -m polymarket.paper_team --limit 500`

## Schedule
GitHub Actions attempts a scan every 10 minutes and can also be started manually. GitHub scheduled workflows are best-effort, may be delayed, and are not a guaranteed always-on runtime. Each hosted runner is ephemeral, so its SQLite file does not persist between runs by default.

## Next milestone
Add a tested signal model and persistent paper ledger before enabling simulated entries/exits. Any later order simulation must apply spread, slippage, fees, liquidity constraints, position limits, and a hard stop.
