# Polymarket Dashboard

Static, mobile-friendly dashboard for the Polymarket paper-only research project.

## Data contract
- `data/latest.json`: latest public-market scan and six-role audit log.
- `data/ledger.json`: simulated account, open positions, and simulated fills.
- `data/paper_state.db`: persistent SQLite paper ledger used by the scheduled scanner.

## Paper execution rules
- Starting simulated balance: USD 50.
- Entry: three persisted observations with a rising price sequence and at least 2 percentage points of movement, subject to liquidity and volume filters.
- Position cap: 6% of starting capital per position; maximum two concurrent positions.
- Modeled costs: 0.2% fee and 0.3% slippage per fill.
- Exit: 8% take-profit or 5% stop-loss; new entries halt at 10% equity drawdown.
- These are transparent simulation rules, not a validated predictive model or a profitability promise.

## Publish
The GitHub Actions workflow deploys `docs/` to GitHub Pages. In repository Settings → Pages, select **GitHub Actions** as the build and deployment source if it is not already configured. The dashboard data is refreshed by the paper scanner workflow; GitHub Actions schedules are best-effort, not guaranteed real-time hosting.

The dashboard is paper-only: no wallet connection, private key, signature, or real order execution is enabled.
