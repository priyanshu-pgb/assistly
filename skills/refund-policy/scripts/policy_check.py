"""Assistly refund policy check.

This file is the single source of truth for refund eligibility.
It exists in exactly two identical places (gate-by-gate plan, section 4.2):

  1. orders-mcp/policy_check.py            - imported by the money tool,
                                             which re-runs it server-side
                                             before any refund is written.
  2. skills/refund-policy/scripts/policy_check.py
                                           - run by the agent inside the
                                             Daytona sandbox.

Keep the two copies byte-identical. tests/test_policy_check.py enforces this.

Design rules:
  - Eligibility is decided by code, never by the model's opinion.
  - Fails closed: missing or malformed input returns "not eligible".
  - An order that has not been delivered yet is NEVER refundable
    (the case the original guide missed).
"""

import json
import sys

ELIGIBLE_CONDITIONS = {"damaged", "defective", "wrong_item"}


def policy_check(order, customer, window_days=30, claim_limit=3):
    """Return {"eligible": bool, "reasons": [str], "amount": int}."""
    try:
        if order["status"] != "delivered":
            return {
                "eligible": False,
                "reasons": ["Order not delivered"],
                "amount": int(order["amount"]),
            }
        reasons = []
        if order["delivered_days"] > window_days:
            reasons.append("Outside the 30-day window")
        if order["condition"] not in ELIGIBLE_CONDITIONS:
            reasons.append("No defect reported")
        if customer["claims_90d"] >= claim_limit:
            reasons.append("Repeat-claim pattern - escalate")
        return {
            "eligible": not reasons,
            "reasons": reasons,
            "amount": int(order["amount"]),
        }
    except (KeyError, TypeError, ValueError) as e:
        return {"eligible": False, "reasons": [f"Invalid input: {e}"], "amount": 0}


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    print(json.dumps(policy_check(payload["order"], payload["customer"])))
