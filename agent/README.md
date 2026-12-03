# agent/

The TrueForge agent definition for Assistly. TrueForge agents are created
in the TrueForge UI (or its API) - this folder holds the exact inputs so
the agent can be recreated identically on deploy day.

## Files

- `agent-config.json` - the agent spec in the shape of the gate-by-gate
  plan (section 4.4): model, MCP servers with `require_approval_for_tools`,
  skills, and the sandbox / memory / sub-agent / iteration-limit config.
  Read its `notes` array - it carries the corrected facts (one model,
  Daytona-only sandbox, per-lead Zep memory) and the one [VERIFY] item.
- `system-prompt.md` - the full system prompt. Paste its entire contents
  into the agent's instructions field.

## Create the agent (deploy day)

1. Start TrueForge (`npx @truefoundry/trueforge@latest`) or open the
   hosted workspace.
2. Add the Gemini provider with your Google AI Studio key.
3. Settings -> Connectors: add two remote-HTTP connectors named exactly
   `orders` and `crm`, pointing at the two MCP server URLs (path `/mcp`).
4. Settings -> Skills: register `refund-policy` and `reply-drafting` from
   the public GitHub repo (path to each folder under `skills/`), and pin
   the commit SHA once stable. Skills need the Daytona sandbox enabled.
5. Create the agent from `agent-config.json`, pasting `system-prompt.md`
   as the instructions. Copy the exact Gemini 3.5 Flash Lite model name
   from the model selector (deployed agent uses `gemini-3-5-flash-lite`).
6. Gate G1 check: on the agent's Overview tab, confirm `initiate_refund`
   and `update_address` show as approval-gated; run one read tool (no
   prompt) and one write tool (must pause with Allow/Deny); press Deny and
   confirm the data files are unchanged.
