# BUILD STATUS - Assistly

_Last updated: 3 Dec 2026 (codebase build). Deployment itself is NOT done -
it happens on deploy day with Priyanshu's own API keys._

## Done

- [x] **crm-mcp/** - remote HTTP MCP server (FastMCP, port 8003): `get_ticket`
  with in-code masking of card-like (13-19 digit) and OTP-like numbers,
  `get_customer`, `get_customer_notes`, `add_customer_note` (refuses notes
  containing card-like numbers), `get_run_summary`. Seed data: 5 customers,
  9 tickets (T-101 happy path ... T-109 card+OTP), per-customer notes.
- [x] **orders-mcp/** - remote HTTP MCP server (FastMCP, port 8001):
  `get_order`, `find_orders`, `get_payment`, `check_refund_policy`,
  `refund_status`, `get_run_summary`, plus the two approval-gated writes
  `initiate_refund` and `update_address` (both annotated
  `readOnlyHint=false, destructiveHint=true`).
- [x] **Policy function** - the plan's fixed version, in two byte-identical
  places (`orders-mcp/policy_check.py` and the refund-policy skill script).
  Includes the not-yet-delivered case; fails closed on bad input.
- [x] **Idempotent refund** - `initiate_refund` checks the idempotency key
  first, re-runs policy server-side, verifies amount == order amount and
  payment state == captured, writes atomically. Double-approve and
  already-refunded orders are refused/replayed safely (drill F8).
- [x] **Failure simulation** - `orders-mcp/scripts/set_failure_mode.py`
  (`error` / `timeout` / `off` for `get_payment`) for drills F3 and F9,
  plus per-server `reset_demo.py` restoring `data/` from `data/seed/`.
- [x] **agent/** - `agent-config.json` in the plan's section-4.4 shape
  (Gemini 2.5 Flash only, both servers `preload: false`,
  `require_approval_for_tools: [initiate_refund, update_address]`,
  Daytona sandbox, Zep memory, sub-agents, `iteration_limit: 40`) and
  `system-prompt.md` with the guide's 8 rules + the plan's additions,
  including the prompt-injection (untrusted ticket text) rule, the
  retry-once-then-hand-over rule, the denied-approval rule, and the
  report-only-from-`get_run_summary` rule.
- [x] **skills/** - `refund-policy` (policy text + exact sandbox command)
  and `reply-drafting`, both with sharp frontmatter descriptions.
- [x] **README.md / .env.example / .gitignore** - setup, Render/Railway
  deploy steps, TrueForge hosted-mode steps, all env var names. No real
  keys anywhere in the repo.

## Verified locally (3 Dec 2026, FastMCP 4.2.6, Python 3.12)

- Policy suite: **12/12 pytest cases pass** (guide's six + day-30/day-31,
  in-transit, missing-field, delivered_days=None, identical-copies check).
- Both servers start over HTTP and answer a real MCP client:
  - Tool annotations confirmed over the wire: reads `readOnlyHint=true`;
    `initiate_refund`/`update_address` `readOnlyHint=false,
    destructiveHint=true`; `add_customer_note` write but not destructive.
  - `get_ticket T-109`: card returned as `****1111`, OTP as `****`, full
    numbers absent, mask events reported.
  - Policy over MCP: A1023 eligible; A1025 -> "Order not delivered";
    A1024 -> both refusal reasons.
  - Refund A1023 processed once; same idempotency key -> replay of the
    first result, no second write; new key -> `already_refunded`;
    A1024 -> `policy_not_eligible`; wrong amount -> `amount_mismatch`.
  - `update_address`: packed order updated; delivered order refused.
  - Failure mode `error`: `get_payment` returns a clean
    `simulated_failure` error.
  - Skill script run exactly as SKILL.md specifies (JSON on stdin) ->
    correct verdict JSON.
- After testing, both datasets were reset to the pristine seed state and
  the test servers were stopped.

## NOT verified (needs deploy day / TrueForge)

- [ ] Gate G0/G1 inside TrueForge: connector reachability, the write tool
  visibly pausing with Allow/Deny, Deny leaving data byte-identical.
- [ ] Exact Gemini model name string - copy from the TrueForge model
  selector when creating the agent (config carries `gemini-2.5-flash`
  as the expected value; the plan marks this [VERIFY]).
- [ ] Gate G2: Daytona sandbox runs the skill's `policy_check.py`
  (incl. whether Python exists in the default Daytona image). Fallback if
  it fails: the `check_refund_policy` MCP tool already implements the
  same function server-side - declare it honestly on the Agent Card.
- [ ] Gate G3: Zep memory round-trip (remember in one chat, recall in a
  new chat - it is asynchronous).
- [ ] Full F1-F9 drill against the live agent (F1-F9 hooks are all built;
  the drill itself is a deploy-day run).

## Remaining for deploy day (Priyanshu)

1. Keys: Google AI Studio (Gemini), Daytona (scopes `write:sandboxes`,
   `write:snapshots`), Zep. Enter them in TrueForge/provider dashboards -
   never in this repo.
2. Host `orders-mcp` and `crm-mcp` (Render or Railway, one service each;
   steps in README) or tunnel the local servers; register the two `/mcp`
   URLs as TrueForge connectors named `orders` and `crm`.
3. Push this repo to the **public** GitHub repo; register the two skills
   from it and pin the commit SHA.
4. Create the agent from `agent/`; run gates G0-G3, then the F1-F9 drill.
5. Record the <=3-minute demo video (one live approval + final report;
   shot list in plan section 7 / README), add the prototype link to the
   deck, submit on Unstop by 11 Dec (deadline 12 Dec 2026, 11:59 PM IST).
