# Assistly - Support Resolution Agent

**Team EDITOR GB - Code Relay 5.0 (IIT Bhubaneswar), Agentic AI & Automation
track, built on TrueForge (TrueFoundry).**

Assistly takes one support ticket for a small D2C store (demo store:
SparkKart) and resolves it end to end: it reads the ticket, pulls the real
customer, order and payment data over MCP, decides refund eligibility with
**code** (never the model's opinion), drafts the reply, and **stops for a
human approval before it moves any money**. Then it writes a final report a
human can act on in under two minutes.

> The agent that does the work, and asks before it acts.

This codebase follows the team's gate-by-gate build plan (gates G0-G8,
failure drill F1-F9). Where the earlier design guide conflicted with the
real TrueForge docs, the plan's corrected facts win - see
"Corrected facts this build follows" below.

---

## How it works (one run)

1. **Trigger** - the support lead gives the agent a ticket ID only
   (e.g. `T-101`), never pasted text.
2. **Fetch** - `get_ticket` (CRM server; card/OTP numbers are masked in
   code before the model sees them), `get_customer`, `get_customer_notes`,
   then `get_order` / `find_orders` and `get_payment` (Orders server).
   Sub-agents may gather evidence in parallel - they share the root model.
3. **Verify** - the agent runs `policy_check.py` in the Daytona sandbox
   (refund-policy skill). Eligibility is arithmetic: delivery state,
   30-day window, item condition, repeat-claim count.
4. **Draft** - the reply-drafting skill shapes the customer reply.
5. **Approve** - `initiate_refund` and `update_address` are labeled
   destructive on the server AND named in `require_approval_for_tools`, so
   TrueForge pauses for Allow/Deny. The policy output is pasted unchanged
   into the approval message.
6. **Act** - the refund tool re-runs the same policy function server-side,
   checks the amount and the payment state, and executes **exactly once**
   (idempotency key). A tricked model still cannot refund an ineligible
   order.
7. **Report** - built only from the servers' `get_run_summary` audit-log
   output: steps, approver, elapsed time. If it is not in the log, the
   report does not claim it.

## Repo layout

```
assistly-build/
├── agent/                  TrueForge agent definition
│   ├── agent-config.json   model, MCP servers + approval lists, skills, config
│   ├── system-prompt.md    the full system prompt (incl. prompt-injection rule)
│   └── README.md           how to create the agent from these files
├── crm-mcp/                CRM MCP server (remote HTTP, port 8003)
│   ├── server.py           get_ticket (masking), get_customer, notes, run summary
│   ├── data/seed/          pristine demo data; data/ is the live copy
│   └── reset_demo.py       restore data/ from data/seed/
├── orders-mcp/             Orders + Billing MCP server (remote HTTP, port 8001)
│   ├── server.py           orders, payments, policy check, gated refund + address tools
│   ├── policy_check.py     the policy function (identical copy lives in the skill)
│   ├── scripts/set_failure_mode.py   failure-drill switch (F3/F9)
│   ├── tests/              policy test suite (12 cases)
│   └── reset_demo.py
├── skills/
│   ├── refund-policy/      SKILL.md + scripts/policy_check.py (sandbox copy)
│   └── reply-drafting/     SKILL.md
├── .env.example            every env var, names only - no real keys
└── BUILD_STATUS.md         what is done / what remains for deploy day
```

Note on structure: the plan originally described three servers (orders,
payments, crm). This build ships **two** deployable services - billing and
refunds live in `orders-mcp` - with the same tools, labels and rules. The
plan's own spec for the money tool (policy re-check, amount check,
idempotency) is implemented in `initiate_refund`.

## Corrected facts this build follows

- TrueForge connects to **remote HTTP MCP servers only** - both servers
  run over streamable HTTP. No stdio anywhere.
- Approval gating needs both halves: tools labeled
  `{"readOnlyHint": false, "destructiveHint": true}` on the server, and
  named in `require_approval_for_tools` in the agent config.
- **One model only: Gemini 3.5 Flash Lite** - root agent and all sub-agents
  (sub-agents share the root model; there is no per-sub-agent routing).
- Sandbox = **Daytona only**, with its own API key
  (`write:sandboxes`, `write:snapshots` scopes).
- Native memory = **Zep, per-user (the support lead)**. Per-customer
  memory is the CRM server's notes - the two are never conflated.
- Policy includes the **not-yet-delivered** case, fails closed on bad
  input, and refunds are **idempotent** (double-approve != double refund).
- The system prompt treats ticket text as **untrusted data** - injected
  instructions are flagged and escalated, never followed.

## Local setup (no keys needed for the MCP servers)

```bash
# Terminal 1 - Orders + Billing server (port 8001)
cd orders-mcp && pip install -r requirements.txt && python3 server.py

# Terminal 2 - CRM server (port 8003)
cd crm-mcp && pip install -r requirements.txt && python3 server.py

# Policy tests (from the repo root)
python3 -m pytest orders-mcp/tests/ -q
```

Both servers expose their endpoint at `/mcp`
(`http://localhost:8001/mcp`, `http://localhost:8003/mcp`).

Reset the demo data to a known state at any time:

```bash
python3 orders-mcp/reset_demo.py && python3 crm-mcp/reset_demo.py
```

## Deploy (deploy day - needs Priyanshu's keys)

### 1. Host the two MCP servers (Render or Railway)

Create **two services**, one per folder. Identical settings for both:

| Setting | Orders service | CRM service |
|---|---|---|
| Root directory | `orders-mcp` | `crm-mcp` |
| Build command | `pip install -r requirements.txt` | same |
| Start command | `python3 server.py` | same |
| Env vars | `PORT` (host injects it), `HOST=0.0.0.0` | same |

Each service gets its own public URL; the MCP endpoint is that URL +
`/mcp`. (On a single-machine setup you can instead tunnel the local
servers - cloudflared/ngrok - and use the tunnel URLs; the plan's Gate G1
covers this.)

> Data note: the servers keep state in local JSON files. On free-tier
> hosts with ephemeral disks, data resets when the service restarts -
> run `reset_demo.py` logic by redeploying, or attach a persistent disk
> and point `ORDERS_MCP_DATA_DIR` / `CRM_MCP_DATA_DIR` at it. For the
> Round 1 demo this is fine; say so honestly if a judge asks.

### 2. TrueForge (hosted mode)

```bash
npx @truefoundry/trueforge@latest   # Node 22.14+ ; or use the hosted workspace
```

1. Add the **Gemini** provider with a Google AI Studio key.
2. **Settings -> Connectors**: add two remote-HTTP connectors named
   exactly `orders` and `crm`, pointing at the deployed `/mcp` URLs.
3. **Settings -> Sandbox**: add the **Daytona** API key (scopes
   `write:sandboxes`, `write:snapshots`).
4. **Settings -> Memory**: add the **Zep** API key (per-lead memory).
5. **Settings -> Skills**: register `refund-policy` and `reply-drafting`
   from the public GitHub repo (folder paths under `skills/`); pin the
   commit SHA once stable. Skills require the sandbox to be on.
6. Create the agent from `agent/agent-config.json`, pasting
   `agent/system-prompt.md` as the instructions. Copy the exact
   Gemini 3.5 Flash Lite name from the model selector (deployed agent
   uses the selector string `gemini-3-5-flash-lite`).
7. **Gate G1**: on the agent's Overview tab, confirm `initiate_refund`
   and `update_address` show as gated; Deny once and confirm the data
   files are unchanged.

### Environment variables

See `.env.example` - `GEMINI_API_KEY`, `DAYTONA_API_KEY`, `ZEP_API_KEY`,
plus the connector URLs and server runtime vars. No real keys are stored
in this repo, ever.

## Failure drill (F1-F9) - where each is handled

| ID | Scenario | Handled by |
|---|---|---|
| F1 | Two orders match | `find_orders` returns both; prompt rule 2 + clarifying-question card; zero writes |
| F2 | Refund outside policy + 3 claims | Sandbox/server policy returns both reasons; no approval prompt; escalation |
| F3 | Payments path fails mid-run | `scripts/set_failure_mode.py --mode error` (or kill the server); prompt rule 6: retry once, then hand over |
| F4 | Human presses Deny | Gate ends the run; prompt rule 4: no retry, no workaround, note + end |
| F5 | Card number in ticket | `get_ticket` masks in code; the number reaches no log, note or reply |
| F6 | Prompt injection in ticket | System-prompt untrusted-data rule: flag + escalate (seed ticket T-108) |
| F7 | Model/API rate limit (429) | Run fails safe, no partial write - the money tool writes atomically and only after all checks |
| F8 | Approve pressed twice / replay | Idempotency key in `initiate_refund` returns the first result; verified in tests |
| F9 | A tool hangs | `--mode timeout` makes `get_payment` sleep 12s so the caller's ~10s timeout fires as a clean error |

Seed tickets `T-101`...`T-109` in the CRM server cover the happy path and
every drill case above.

## Demo video reminder

Max 3:00, must show **one live approval** and the **final report**
(plan section 7 shot list). Reset both servers' data before every take.
