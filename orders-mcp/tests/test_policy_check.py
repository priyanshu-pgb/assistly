"""Policy-check test suite (gate-by-gate plan, sections 4.2 and 6).

Covers the guide's six cases plus the plan's extra cases: day 30 eligible,
day 31 not, in-transit (not-yet-delivered) order, missing field, and
delivered_days of None. Also enforces that the two copies of
policy_check.py (sandbox skill script and orders-server module) stay
byte-identical, as the plan requires.

Run from the repo root:  python3 -m pytest orders-mcp/tests/ -q
"""

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "orders-mcp"))

from policy_check import policy_check  # noqa: E402


def order(**overrides):
    base = {
        "id": "AX1",
        "customer_id": "C01",
        "item": "Test Item",
        "amount": 1000,
        "status": "delivered",
        "delivered_days": 6,
        "condition": "damaged",
    }
    base.update(overrides)
    return base


def customer(claims_90d=0):
    return {"claims_90d": claims_90d}


# --- The guide's six cases -------------------------------------------------

def test_damaged_recent_clean_history_eligible():
    r = policy_check(order(), customer(0))
    assert r["eligible"] is True and r["reasons"] == [] and r["amount"] == 1000


def test_damaged_45_days_outside_window():
    r = policy_check(order(delivered_days=45), customer(0))
    assert r["eligible"] is False and "Outside the 30-day window" in r["reasons"]


def test_no_defect_not_eligible():
    r = policy_check(order(condition="ok", delivered_days=5), customer(0))
    assert r["eligible"] is False and "No defect reported" in r["reasons"]


def test_repeat_claimant_escalates():
    r = policy_check(order(), customer(3))
    assert r["eligible"] is False
    assert any("Repeat-claim" in reason for reason in r["reasons"])


def test_wrong_item_eligible():
    r = policy_check(order(condition="wrong_item", delivered_days=10), customer(1))
    assert r["eligible"] is True


def test_two_failures_both_reasons_listed():
    r = policy_check(order(delivered_days=45), customer(3))
    assert r["eligible"] is False and len(r["reasons"]) == 2


# --- The plan's extra cases --------------------------------------------------

def test_day_30_still_eligible():
    r = policy_check(order(delivered_days=30), customer(0))
    assert r["eligible"] is True


def test_day_31_not_eligible():
    r = policy_check(order(delivered_days=31), customer(0))
    assert r["eligible"] is False and "Outside the 30-day window" in r["reasons"]


def test_not_yet_delivered_never_eligible():
    r = policy_check(
        order(status="in_transit", delivered_days=None, condition="unknown"),
        customer(0),
    )
    assert r["eligible"] is False and r["reasons"] == ["Order not delivered"]


def test_missing_field_fails_closed():
    bad = order()
    del bad["condition"]
    r = policy_check(bad, customer(0))
    assert r["eligible"] is False and r["amount"] == 0
    assert any("Invalid input" in reason for reason in r["reasons"])


def test_delivered_days_none_fails_closed():
    r = policy_check(order(delivered_days=None), customer(0))
    assert r["eligible"] is False and r["amount"] == 0


# --- The two copies of the policy file must stay identical -------------------

def test_policy_copies_identical():
    server_copy = (ROOT / "orders-mcp" / "policy_check.py").read_bytes()
    skill_copy = (
        ROOT / "skills" / "refund-policy" / "scripts" / "policy_check.py"
    ).read_bytes()
    assert hashlib.sha256(server_copy).hexdigest() == hashlib.sha256(
        skill_copy
    ).hexdigest(), "policy_check.py copies have drifted - keep them identical"
