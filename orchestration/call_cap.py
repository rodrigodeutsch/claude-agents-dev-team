"""Hard cap on subagent calls per run, enforced by a PreToolUse hook.

The orchestrator's task sizing (agents/orchestrator/CLAUDE.md) sets a call budget in
the prompt; `--max-agent-calls` makes it a limit the model cannot talk its way past.
Once the cap is reached, further Agent calls are denied with a reason the orchestrator
sees, so it can finish with what it has or ask the human.
"""
from __future__ import annotations

AGENT_TOOL_NAMES = {"Agent", "Task"}  # "Task" in older Claude Code versions


class CallCap:
    def __init__(self, limit: int):
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
            raise ValueError("max_agent_calls must be an integer >= 0")
        self.limit = limit
        self.calls = 0

    def check(self, tool_name: str) -> str | None:
        """Count one tool call. Return None to allow it, or the reason to deny it."""
        if tool_name not in AGENT_TOOL_NAMES:
            return None
        if self.calls >= self.limit:
            return (f"agent call cap reached ({self.limit} per run). Do the remaining work "
                    "yourself if it is within your tools, or finish and report what is left.")
        self.calls += 1
        return None

    def sdk_hook(self):
        """Agent SDK PreToolUse callback."""

        async def hook(input_data, tool_use_id, context):
            reason = self.check(input_data.get("tool_name", ""))
            if reason is None:
                return {}
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }

        return hook
