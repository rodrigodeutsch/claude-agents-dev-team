# Workflow: go-to-market

Single source of truth for marketing, sales and advertising requests: positioning, launches, campaigns, ad and email copy, results. No product code: a landing page's code is a normal request for `frontend-dev`, which takes `gtm/copy/` as input. All GTM artifacts live in `gtm/` (template: `gtm/_template-positioning.md`).

## 1. Pick the path
Take the smallest path that fits. Calls are a budget, not a target.

| Request | Calls |
|---|---|
| Question about marketing ("what is CAC?") | 0: answer yourself |
| Copy only, and `gtm/positioning.md` exists | 1: `copywriter` |
| Results or a report ("how did last week's ads do?") | 1: `growth-analyst` |
| Positioning, "how do I sell X", or `gtm/positioning.md` is missing | 1 to 2: `market-researcher` if competitors or prices are unknown, then `gtm-strategist` |
| Launch or campaign plan | 3 to 4: `market-researcher` only if `gtm/research/` lacks it, `gtm-strategist` (plan in `gtm/plans/`), `copywriter`, then `ads-manager` for paid channels (draft in `gtm/campaigns/`) |
| Apply an approved campaign draft (the human started the run with `--allow-spend`) | 1: `ads-manager`, which creates it paused |

- Every path except answers and reports needs `gtm/positioning.md`. If it is missing, create it first with `gtm-strategist`; briefs pass its path, never its content.
- Plans and positioning are `standard`: keep `docs/runs/<slug>/status.md`. Copy and reports are `small`: no status file.
- No `code-reviewer` or `qa-tester`: there is no code. A rejected piece goes back to its author with the human's or the strategist's notes in `findings` (rule 7, at most 2 cycles).

## 2. Gates
- **GTM-G1 (positioning):** in `with-approval` mode, stop after `gtm/positioning.md` is written or changed and ask the human to approve it before copy or campaigns use it.
- **Spend gate (every mode):** no agent spends money or reaches customers on its own: creating or activating campaigns, changing budgets, sending emails, publishing posts, writing to a CRM. The agent writes a ready-to-apply draft and reports `needs_input` naming what to approve and the maximum spend. The human applies it, or reruns with `--allow-spend` so `ads-manager` creates the approved draft, paused. Never rule on this yourself, in any mode. It is also enforced in code: `orchestration/spend_gate.py` denies every MCP tool that is not a read unless the agent has `mcp_write` and the run has `--allow-spend`.

## 3. Closing
Final report: the files written, the decisions waiting for the human (GTM-G1, spend), and the next experiment with its check date.
