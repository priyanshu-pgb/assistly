"""Assistly - Orders + Billing MCP server (remote HTTP).

One of the two MCP servers the Assistly agent uses. TrueForge connects to
REMOTE HTTP MCP servers only, so this server runs over streamable HTTP
(transport="http"); stdio would never connect.

Tools:
  Reads (annotations readOnlyHint=True):
    get_order, find_orders, get_payment, check_refund_policy, refund_status,
    get_run_summary
  Writes (annotations readOnlyHint=False, destructiveHint=True - these are
  the tools the agent config also names in require_approval_for_tools, so
  TrueForge pauses for a human Allow/Deny before either can run):
    initiate_refund, update_address

Safety rules enforced here, in code, not in the prompt:
  - initiate_refund re-runs the SAME policy function the agent runs in the
    sandbox (policy_check.py) against server-side data before writing
    anything. A tricked model cannot refund an ineligible order.
  - initiate_refund requires amount == the order amount on file and the
    payment state to still be "captured".
  - initiate_refund is idempotent: a repeated idempotency_key returns the
    first result and writes nothing again. Double-approve can never cause
    a double refund (failure drill F8).
  - Every tool returns clean data or {"error": code, "detail": ...}.
    Tools never raise and never return partial data.
  - Data files are reloaded fresh at the start of every call; writes are
    atomic (temp file, then os.replace).
  - Every tool appends one row to data/audit_log.jsonl itself
    (time, ticket, step, actor, detail). The model never writes the log.

Failure simulation for the drill (F3/F9): data/failure_mode.json controls
get_payment. Set it with scripts/set_failure_mode.py:
  {"get_payment": "error"}   -> get_payment returns a clean error
  {"get_payment": "timeout"} -> get_payment sleeps 12s, so the caller's
                                ~10s timeout fires as a clean error (F9)
  {"get_payment": "off"}     -> normal behaviour (default)

Run:  python3 server.py            (PORT env, default 8001; HOST default 0.0.0.0)
Endpoint: http://<host>:8001/mcp
"""

import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from fastmcp import FastMCP

from policy_check import policy_check

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ORDERS_MCP_DATA_DIR", BASE / "data"))

mcp = FastMCP("assistly-orders")

_lock = threading.Lock()
READ_ONLY = {"readOnlyHint": True}
WRITE_DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True}


# --------------------------------------------------------------------------
# Storage helpers
# --------------------------------------------------------------------------

def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _load(name: str):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def _save_atomic(name: str, obj) -> None:
    tmp = DATA / (name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(tmp, DATA / name)


def _audit(step: str, ticket: str, actor: str, detail: str) -> None:
    row = {
        "time": _now(),
        "ticket": ticket or "",
        "step": step,
        "actor": actor,
        "detail": detail,
    }
    with open(DATA / "audit_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _err(code: str, detail: str) -> dict:
    return {"error": code, "detail": detail}


def _find_order(order_id: str):
    for order in _load("orders.json"):
        if order["id"] == order_id:
            return order
    return None


def _find_payment(order_id: str):
    for payment in _load("payments.json"):
        if payment["order_id"] == order_id:
            return payment
    return None


def _claims_90d(customer_id: str):
    table = _load("customers_policy.json")
    entry = table.get(customer_id)
    if entry is None:
        return None
    return entry["claims_90d"]


def _failure_mode(tool: str) -> str:
    try:
        modes = _load("failure_mode.json")
    except Exception:
        return "off"
    return modes.get(tool, "off")


# --------------------------------------------------------------------------
# Read tools
# --------------------------------------------------------------------------

@mcp.tool(annotations=READ_ONLY)
def get_order(order_id: str, ticket_id: str = "") -> dict:
    """Fetch one order by ID: item, amount, status, delivered_days, condition."""
    try:
        order = _find_order(order_id)
        if order is None:
            _audit("get_order", ticket_id, "agent", f"order {order_id} not found")
            return _err("order_not_found", f"No order with id {order_id}")
        _audit("get_order", ticket_id, "agent", f"fetched order {order_id}")
        return order
    except Exception as e:  # never raise out of a tool
        return _err("internal_error", str(e))


@mcp.tool(annotations=READ_ONLY)
def find_orders(customer_id: str, ticket_id: str = "") -> dict:
    """List all orders belonging to a customer. Use this when a ticket does
    not name an order - if more than one order comes back, the agent must
    ask the customer which one (failure drill F1), never guess."""
    try:
        orders = [o for o in _load("orders.json") if o["customer_id"] == customer_id]
        _audit(
            "find_orders",
            ticket_id,
            "agent",
            f"{len(orders)} order(s) for customer {customer_id}",
        )
        return {"customer_id": customer_id, "orders": orders}
    except Exception as e:
        return _err("internal_error", str(e))


@mcp.tool(annotations=READ_ONLY)
def get_payment(order_id: str, ticket_id: str = "") -> dict:
    """Fetch the billing/payment record for an order:
    method, state (captured / refunded), amount."""
    try:
        mode = _failure_mode("get_payment")
        if mode == "error":
            _audit("get_payment", ticket_id, "agent", "simulated failure (drill)")
            return _err(
                "simulated_failure",
                "get_payment was made to fail by the drill switch (failure_mode.json)",
            )
        if mode == "timeout":
            _audit("get_payment", ticket_id, "agent", "simulated hang (drill)")
            time.sleep(12)  # caller timeout (~10s) fires first: clean error, F9
        payment = _find_payment(order_id)
        if payment is None:
            _audit("get_payment", ticket_id, "agent", f"no payment for {order_id}")
            return _err("payment_not_found", f"No payment record for order {order_id}")
        _audit("get_payment", ticket_id, "agent", f"fetched payment for {order_id}")
        return payment
    except Exception as e:
        return _err("internal_error", str(e))


@mcp.tool(annotations=READ_ONLY)
def check_refund_policy(order_id: str, ticket_id: str = "") -> dict:
    """Deterministic server-side refund policy check for an order.

    Runs the same policy_check.py the agent runs in the sandbox. This tool is
    the plan's documented fallback if the Daytona sandbox is unavailable, and
    initiate_refund re-runs the identical function before paying out."""
    try:
        order = _find_order(order_id)
        if order is None:
            return _err("order_not_found", f"No order with id {order_id}")
        claims = _claims_90d(order["customer_id"])
        if claims is None:
            _audit("policy_check", ticket_id, "agent", f"no policy record for {order_id}")
            return _err(
                "customer_policy_missing",
                f"No claims record for customer {order['customer_id']}",
            )
        result = policy_check(order, {"claims_90d": claims})
        _audit(
            "policy_check",
            ticket_id,
            "agent",
            f"order {order_id}: eligible={result['eligible']} reasons={result['reasons']}",
        )
        return {"order_id": order_id, **result}
    except Exception as e:
        return _err("internal_error", str(e))


@mcp.tool(annotations=READ_ONLY)
def refund_status(order_id: str, ticket_id: str = "") -> dict:
    """Report whether an order has been refunded, and the refund record."""
    try:
        payment = _find_payment(order_id)
        if payment is None:
            return _err("payment_not_found", f"No payment record for order {order_id}")
        record = None
        for r in _load("refunds.json")["records"]:
            if r["order_id"] == order_id:
                record = r
        _audit("refund_status", ticket_id, "agent", f"status for {order_id}: {payment['state']}")
        return {
            "order_id": order_id,
            "payment_state": payment["state"],
            "refund": record,
        }
    except Exception as e:
        return _err("internal_error", str(e))


@mcp.tool(annotations=READ_ONLY)
def get_run_summary(ticket_id: str) -> dict:
    """Numbers for the final report, computed from this server's audit log -
    steps, approver and elapsed seconds. Report figures come from here,
    never from the model's memory."""
    try:
        rows = []
        log_path = DATA / "audit_log.jsonl"
        if log_path.exists():
            with open(log_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    row = json.loads(line)
                    if row.get("ticket") == ticket_id:
                        rows.append(row)
        elapsed = None
        approver = None
        if rows:
            start = datetime.fromisoformat(rows[0]["time"])
            end = datetime.fromisoformat(rows[-1]["time"])
            elapsed = int((end - start).total_seconds())
            for row in rows:
                if row["step"] == "refund_executed":
                    approver = row["actor"]
        return {
            "ticket_id": ticket_id,
            "source": "orders",
            "step_count": len(rows),
            "steps": rows,
            "approver": approver,
            "elapsed_seconds": elapsed,
        }
    except Exception as e:
        return _err("internal_error", str(e))


# --------------------------------------------------------------------------
# Write tools - approval-gated in the agent config (require_approval_for_tools)
# --------------------------------------------------------------------------

@mcp.tool(annotations=WRITE_DESTRUCTIVE)
def initiate_refund(
    order_id: str, amount: int, idempotency_key: str, ticket_id: str = ""
) -> dict:
    """Execute a refund for an order. IRREVERSIBLE - TrueForge pauses this
    tool for human approval before it runs.

    Defense in depth (the tool does not trust the model):
      1. Idempotency: if idempotency_key was already processed, the first
         result is returned and nothing is written again (F8).
      2. The policy function is re-run here, server-side, on data loaded
         from disk. Ineligible order -> refused, nothing written.
      3. amount must equal the order amount on file.
      4. The payment must still be in state "captured"; an already-refunded
         order is refused.
    """
    with _lock:
        try:
            refunds = _load("refunds.json")
            for record in refunds["records"]:
                if record["idempotency_key"] == idempotency_key:
                    _audit(
                        "refund_idempotent_replay",
                        ticket_id,
                        "agent",
                        f"key {idempotency_key} already processed; returned first result",
                    )
                    return {**record, "idempotent_replay": True}

            order = _find_order(order_id)
            if order is None:
                return _err("order_not_found", f"No order with id {order_id}")

            payment = _find_payment(order_id)
            if payment is None:
                return _err("payment_not_found", f"No payment record for order {order_id}")
            if payment["state"] == "refunded":
                _audit("refund_refused", ticket_id, "agent", f"order {order_id} already refunded")
                return _err("already_refunded", f"Order {order_id} has already been refunded")
            if payment["state"] != "captured":
                return _err(
                    "payment_not_captured",
                    f"Payment for order {order_id} is in state {payment['state']}",
                )

            if int(amount) != int(order["amount"]):
                _audit(
                    "refund_refused",
                    ticket_id,
                    "agent",
                    f"amount mismatch: asked {amount}, order amount {order['amount']}",
                )
                return _err(
                    "amount_mismatch",
                    f"Refund amount {amount} does not equal order amount {order['amount']}",
                )

            claims = _claims_90d(order["customer_id"])
            if claims is None:
                return _err(
                    "customer_policy_missing",
                    f"No claims record for customer {order['customer_id']}",
                )
            verdict = policy_check(order, {"claims_90d": claims})
            if not verdict["eligible"]:
                _audit(
                    "refund_refused",
                    ticket_id,
                    "agent",
                    f"policy refused refund for {order_id}: {verdict['reasons']}",
                )
                return _err(
                    "policy_not_eligible",
                    "Policy check failed: " + "; ".join(verdict["reasons"]),
                )

            refund_id = "RF-" + re.sub(r"[^A-Za-z0-9]", "", idempotency_key)[-8:].upper()
            record = {
                "refund_id": refund_id,
                "order_id": order_id,
                "amount": int(order["amount"]),
                "idempotency_key": idempotency_key,
                "status": "processed",
                "time": _now(),
            }
            refunds["records"].append(record)
            _save_atomic("refunds.json", refunds)

            payments = _load("payments.json")
            for p in payments:
                if p["order_id"] == order_id:
                    p["state"] = "refunded"
            _save_atomic("payments.json", payments)

            _audit(
                "refund_executed",
                ticket_id,
                "lead (via TrueForge approval)",
                f"refund {refund_id} of Rs {record['amount']} for order {order_id}",
            )
            return {**record, "idempotent_replay": False}
        except Exception as e:
            return _err("internal_error", str(e))


@mcp.tool(annotations=WRITE_DESTRUCTIVE)
def update_address(order_id: str, new_address: str, ticket_id: str = "") -> dict:
    """Change the delivery address of an order that has NOT been dispatched
    yet (status "packed"). IRREVERSIBLE once dispatched - TrueForge pauses
    this tool for human approval before it runs. Refused for orders already
    in transit or delivered."""
    with _lock:
        try:
            orders = _load("orders.json")
            for order in orders:
                if order["id"] == order_id:
                    if order["status"] != "packed":
                        _audit(
                            "address_change_refused",
                            ticket_id,
                            "agent",
                            f"order {order_id} status is {order['status']}",
                        )
                        return _err(
                            "address_change_not_allowed",
                            f"Order {order_id} is '{order['status']}'; address can only "
                            "change while the order is packed and not yet dispatched",
                        )
                    old = order.get("address", "")
                    order["address"] = new_address
                    _save_atomic("orders.json", orders)
                    _audit(
                        "address_updated",
                        ticket_id,
                        "lead (via TrueForge approval)",
                        f"order {order_id} address changed from '{old}' to '{new_address}'",
                    )
                    return {
                        "order_id": order_id,
                        "address": new_address,
                        "status": order["status"],
                    }
            return _err("order_not_found", f"No order with id {order_id}")
        except Exception as e:
            return _err("internal_error", str(e))


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8001"))
    # transport="http" = streamable HTTP, the remote transport TrueForge uses.
    mcp.run(transport="http", host=host, port=port)
