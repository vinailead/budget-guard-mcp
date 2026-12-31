# budget-guard-mcp

[![Glama MCP Server](https://glama.ai/mcp/servers/vinailead/budget-guard-mcp/badges/score.svg)](https://glama.ai/mcp/servers/vinailead/budget-guard-mcp)

Zero-dependency Python library and stdio **MCP server** for fail-closed, exact-`Decimal` LLM spend governance.

## Why
Most agent loops track cost *after* calling the model. `budget-guard-mcp` enforces **preflight reservation → reconciliation / release** so retries and failovers cannot silently blow past your budget cap.

## MCP Tools
- `budget_reserve(estimated_usd, provider?)` — reserves projected spend; fails closed if `BUDGET_CAP_USD` is unset/`0` or exceeded
- `budget_reconcile(reservation_id, actual_usd)` — records actual billed usage (including billed failures) and releases the reservation
- `budget_release(reservation_id)` — frees a reservation on unbilled failure before failover
- `budget_status()` — returns `cap_usd`, `spent_usd`, `reserved_usd`, `remaining_usd`, `active_reservations`

## Usage
```bash
BUDGET_CAP_USD=2.50 python3 mcp_server.py
```

## Run tests
```bash
python3 -m unittest discover -s tests
```

## License
MIT
