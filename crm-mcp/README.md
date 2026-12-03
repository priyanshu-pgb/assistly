# crm-mcp/

Assistly's CRM MCP server - remote HTTP (streamable HTTP), the only
transport TrueForge connects to. Default port **8003**, endpoint `/mcp`.

## Tools

| Tool | Type | Purpose |
|---|---|---|
| `get_ticket` | read | One ticket, with card-like and OTP-like numbers **masked in code** before the model sees them (drill F5) |
| `get_customer` | read | Customer record incl. `claims_90d` (repeat-claim signal) |
| `get_customer_notes` | read | Per-customer memory facts stored by this server |
| `add_customer_note` | write (not gated) | Save one fact at the END of a run; refuses notes containing card-like numbers |
| `get_run_summary` | read | Audit-log numbers for the final report (steps, elapsed) |

## Memory, honestly

Per-customer memory lives here, in `data/customer_notes.json` - that is
this server's job. TrueForge's native Zep memory is per-USER (the support
lead) and is used only for the lead's preferences. The Agent Card and
deck say exactly this.

## Data

`data/` holds the live JSON files; `data/seed/` is the pristine demo
state. `python3 reset_demo.py` restores live data from the seed and
clears `audit_log.jsonl`.

Notable seed tickets: `T-101` happy-path refund - `T-102` status question
(no money, no approval) - `T-103` out-of-policy + repeat claims (F2) -
`T-104` address change - `T-105` ambiguous two-orders (F1) - `T-106`
already-refunded order - `T-107` **not-yet-delivered** refund request -
`T-108` **prompt injection** in the ticket body (F6) - `T-109` card
number + OTP in the ticket body (F5).

## Run

```bash
pip install -r requirements.txt
python3 server.py            # PORT env (default 8003), HOST env (default 0.0.0.0)
```
