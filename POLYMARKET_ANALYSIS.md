# Polymarket research team — milestone 2

Adds six explainable analysis roles over public market observations:
1. Data quality
2. Liquidity
3. Market activity
4. Descriptive price momentum
5. Uncertainty flags
6. Risk gate

Important limitations:
- Market-implied probability is the displayed market price, not an independently estimated fair probability.
- Momentum is descriptive only and is not a predictive model.
- A market is only a research candidate after sufficient price observations and basic liquidity/activity checks.
- No simulated orders are created in this milestone; execution is explicitly disabled.
- History is passed into the analysis function by the caller. Persistent cross-run history and a simulated portfolio ledger are the next engineering task.
