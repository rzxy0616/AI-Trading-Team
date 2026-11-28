# Agent prompts — index

Six agents, one job each. Prompts are split per agent so a runtime can load only the
prompt it needs instead of the whole combined document.

| # | Agent | File | Code |
|---|---|---|---|
| 1 | Scout — market scanner | `scout.md` | `agents/scout.py` |
| 2 | Lab — strategy researcher | `lab.md` | `agents/lab.py` |
| 3 | Shield — independent risk manager | `shield.md` | `agents/shield.py` + `risk.py` |
| 4 | Pilot — paper execution operator | `pilot.md` | `agents/pilot.py` |
| 5 | Journal — trade recorder | `journal.md` | `journal.py` + `agents/reporter.py` |
| 6 | Coordinator — only user-facing agent | `coordinator.md` | `agents/coordinator.py` |

## Approval protocol (applies to every order)

Presented for each order: instrument and direction, entry type and price, quantity,
stop-loss and take-profit, maximum estimated loss including costs, Shield decision,
paper account id. Execution waits for the user's explicit approval of **that exact order**;
any change requires new approval; no approval means no execution.

## System-wide failure policy

On stale or missing data, API timeout, duplicate-order uncertainty, partial-fill uncertainty,
failed risk check or restart: block new orders, preserve logs, reconcile account state,
notify Coordinator, and require safe recovery checks before resuming.

This documentation defines responsibilities; it does not itself enforce permissions.
Runtime enforcement lives in `risk.py`, `pilot.py`, `state.py` and is covered by `tests/`.
