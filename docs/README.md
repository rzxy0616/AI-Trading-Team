# Polymarket Dashboard

Static, mobile-friendly dashboard for the paper-only Polymarket research project.

## Data contract
- `data/latest.json`: latest public-market scan and audit log.
- `data/ledger.json`: simulated account, positions, and fills.
- The current release intentionally contains an empty trade ledger because no simulated fills have been implemented yet. Do not insert fabricated trades or PnL.

## Publish
The GitHub Actions workflow deploys `docs/` to GitHub Pages. In repository Settings → Pages, select **GitHub Actions** as the build and deployment source if it is not already configured.

The dashboard does not connect a wallet or place real orders.
