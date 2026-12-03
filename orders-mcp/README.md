# orders-mcp/

Assistly's Orders + Billing MCP server - remote HTTP (streamable HTTP),
the only transport TrueForge connects to. Default port **8001**,
endpoint `/mcp`.

## Tools

| Tool | Type | Purpose |
|---|---|---|
| `get_order` | read | One order: item, amount, status, delivered_days, condition |
| `find_orders` | read | All orders of a customer (ambiguity check, drill F1) |
| `get_payment` | read | Billing record: method, state (captured/refunded), amount |
| `check_refund_policy` | read | Deterministic policy verdict (same `policy_check.py` the sandbox runs; also the plan's fallback if Daytona is unavailable) |
| `refund_status` | read | Payment state + refund record for an order |
| `get_run_summary` | read | Audit-log numbers for the final report (steps, approver, elapsed) |
| `initiate_refund` | **write, approval-gated** | Executes a refund - see below |
| `update_address` | **write, approval-gated** | Address change, only while status is `packed` |

## Why the refund tool cannot be tricked

`initiate_refund(order_id, amount, idempotency_key, ticket_id)`:

1. **Idempotency first** - a repeated `idempotency_key` returns the first
   result and writes nothing (drill F8: double-approve != double refund).
2. Payment must still be `captured`; an already-refunded order is refused.
3. `amount` must equal the order amount on file.
4. The policy function is **re-run server-side** on disk data
   (`policy_check.py`, identical to the sandbox skill script). Ineligible
   (outside window, no defect, repeat claimant, **not yet delivered**)
   means refused, nothing written.

## Data

`data/` holds the live JSON files; `data/seed/` is the pristine demo
state. `python3 reset_demo.py` restores live data from the seed, clears
`audit_log.jsonl` and turns the failure switch off.

Notable seed cases: `A1023` happy-path refund - `A1024` outside window +
repeat claimant (F2) - `A1025` **not yet delivered** - `A1026` wrong item,
second order of the same customer (F1) - `A1027` **already refunded** -
`A1028` packed, address change allowed.

## Failure drill switch

```bash
python3 scripts/set_failure_mode.py --mode error    # get_payment returns a clean error (F3 rehearsal)
python3 scripts/set_failure_mode.py --mode timeout  # get_payment hangs 12s -> clean timeout (F9)
python3 scripts/set_failure_mode.py --mode off      # back to normal
```

## Run

```bash
pip install -r requirements.txt
python3 server.py            # PORT env (default 8001), HOST env (default 0.0.0.0)
python3 -m pytest tests/ -q  # policy suite, from this folder or repo root
```
