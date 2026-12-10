"""Workflow gates in code: rules the orchestrator follows in its prompt, checked by hooks.

Reads the run's rows from run_state.RunLog (one per Agent call, in order):

- Review gate (Stop): code changed by an implementer after the last `code-reviewer` report
  means the run cannot end yet: every size that changes code has a review
  (agents/orchestrator/CLAUDE.md, "Task sizing"). Artifacts under docs/ do not count, so a
  data design in Phase 2 does not trigger it.
- Open findings (Stop): the latest report of a reviewer still has blocker or major findings
  and fewer than MAX_FIX_CYCLES fix cycles were used: run the fix loop first (rule 7).
  After the last cycle, ending the run to escalate to the human is the rule, so it passes.
- Fix-loop cap (PreToolUse on Agent): a fix brief (one carrying `findings`) to a
  non-reviewer once MAX_FIX_CYCLES were used is denied: escalate to the human instead.

A Stop is blocked once with the reason; if the orchestrator stops again anyway, the run
ends and `warnings` says which gate was open, so main.py can tell the human. Not used in
POC mode, which has no reviews.

- runner.build_options registers `sdk_hooks()` on the orchestrator session.
- Native Claude Code: not wired (the main session follows the prompt's rules).
"""
from __future__ import annotations

from typing import Any

from protocol import ProtocolError, parse_brief
from run_state import RunLog

AGENT_TOOL_NAMES = {"Agent", "Task"}
REVIEWERS = {"code-reviewer", "security-reviewer"}
# Agents whose artifacts are product code that needs a review. qa-tester (tests) and
# devops-engineer (delivery) run alongside or after the review, so they do not reopen it.
IMPLEMENTERS = {"frontend-dev", "ios-developer", "mobile-dev", "backend-dev", "database-engineer", "ai-engineer"}
MAX_FIX_CYCLES = 2
BLOCKING = ("blocker", "major")


def fix_cycles(rows: list[dict]) -> int:
    return sum(r["fix"] and r["agent"] not in REVIEWERS for r in rows)


def unreviewed(rows: list[dict]) -> list[str]:
    """Implementer tasks with code artifacts after the last code-reviewer report."""
    last_review = max((i for i, r in enumerate(rows) if r["agent"] == "code-reviewer"), default=-1)
    return [f"{r['agent']}:{r['task']}" for r in rows[last_review + 1:]
            if r["agent"] in IMPLEMENTERS and r["status"] == "done"
            and any(not a.startswith("docs/") for a in r["artifacts"])]


def open_findings(rows: list[dict]) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for r in rows:
        if r["agent"] in REVIEWERS:
            latest[r["agent"]] = {s: n for s, n in r["findings"].items() if s in BLOCKING}
    return {a: f for a, f in latest.items() if f}


class Gates:
    def __init__(self, log: RunLog, max_fix_cycles: int = MAX_FIX_CYCLES):
        self.log = log
        self.max_fix_cycles = max_fix_cycles
        self.warnings: list[str] = []

    def check_delegation(self, tool_input: dict) -> str | None:
        """None to allow the Agent call, otherwise the reason to deny it."""
        try:
            brief = parse_brief((tool_input or {}).get("prompt", ""), (tool_input or {}).get("subagent_type"))
        except ProtocolError:
            return None  # the protocol hook denies it with the details
        if not brief.get("findings") or brief["to"] in REVIEWERS:
            return None
        used = fix_cycles([r for r in self.log.rows if r["run"] == brief["run"]])
        if used >= self.max_fix_cycles:
            return (f"fix loop: {used} cycles already used in this run (at most {self.max_fix_cycles}). "
                    "Escalate the open findings to the human in the final report instead.")
        return None

    def on_stop(self, stop_hook_active: bool) -> str | None:
        """None to let the run end, otherwise the reason to keep it going."""
        rows = self.log.rows
        problems = []
        pending = unreviewed(rows)
        if pending:
            problems.append(f"review gate: {', '.join(pending)} changed code after the last code-reviewer "
                            "report; call code-reviewer (scoped re-review if it already reviewed) before finishing")
        found = open_findings(rows)
        if found and fix_cycles(rows) < self.max_fix_cycles:
            detail = "; ".join(f"{a}: " + ", ".join(f"{n} {s}" for s, n in f.items()) for a, f in found.items())
            problems.append(f"open findings ({detail}): send them to the owner in one fix brief, then a scoped "
                            "re-review (rule 7)")
        if not problems:
            return None
        if stop_hook_active:
            self.warnings = problems
            return None
        return "Gates still open. " + " | ".join(problems)

    def sdk_hooks(self) -> dict[str, list]:
        from claude_agent_sdk import HookMatcher

        async def pre_agent(input_data, tool_use_id, context):
            if input_data.get("tool_name") not in AGENT_TOOL_NAMES:
                return {}
            reason = self.check_delegation(input_data.get("tool_input") or {})
            if reason is None:
                return {}
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}

        async def stop(input_data, tool_use_id, context):
            reason = self.on_stop(bool(input_data.get("stop_hook_active")))
            return {"decision": "block", "reason": reason} if reason else {}

        return {
            "PreToolUse": [HookMatcher(matcher="|".join(sorted(AGENT_TOOL_NAMES)), hooks=[pre_agent])],
            "Stop": [HookMatcher(hooks=[stop])],
        }
