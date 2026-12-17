"""Spend gate: guards the scripts in tools/ that can spend money or reach customers.

config/tools.yaml lists the scripts that call outside services and their read
subcommands. A Bash command that runs one of them (`python3 tools/meta_ads.py apply ...`,
found anywhere in the command, so a prefix or chaining does not get around it) is allowed
when the subcommand is a read, or when the caller is the orchestrator AND the run was
started with --allow-spend (the human's explicit yes; TEAM_ALLOW_SPEND=1 for the native
command hook). Everything else is denied, so an unknown subcommand fails closed.

Only the orchestrator applies an approved draft: the draft is a file a person approved,
and applying it is a deterministic script call, so no agent call is spent on it.

- runner.build_options registers `sdk_hook` on the orchestrator session, which sees the
  orchestrator's own Bash calls (no agent_type) and every subagent's (agent_type set).
- Native Claude Code: `python3 orchestration/spend_gate.py` as a PreToolUse command hook
  on Bash in .claude/settings.json (docs/protocol.md); export_native.py also adds it to
  every exported agent with Bash.
"""
from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parent.parent
TOOLS_CONFIG = BASE / "config" / "tools.yaml"
ORCHESTRATOR = "orchestrator"
HELP = {"-h", "--help"}


def load_tools(path: Path = TOOLS_CONFIG) -> dict[str, dict]:
    """{script name: {"reads": [...]}}, validated. Missing file: {}."""
    if not path.exists():
        return {}
    tools = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("tools") or {}
    for name, t in tools.items():
        if not name.endswith(".py") or "/" in name:
            raise ValueError(f"tools.yaml {name}: use the script's file name in tools/, e.g. meta_ads.py")
        reads = (t or {}).get("reads")
        if not isinstance(reads, list) or not reads or not all(isinstance(r, str) and r for r in reads):
            raise ValueError(f"tools.yaml {name}: reads must be a non-empty list of subcommands")
        if not (BASE / "tools" / name).is_file():
            raise ValueError(f"tools.yaml {name}: tools/{name} does not exist")
    return tools


def calls(command: str, tools: dict) -> list[tuple[str, str | None]]:
    """(script, subcommand) for every gated script the command runs."""
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    out = []
    for i, w in enumerate(words):
        name = w.rsplit("/", 1)[-1]
        if name in tools and ("tools/" in w or w == name):
            out.append((name, words[i + 1] if i + 1 < len(words) else None))
    return out


def check(agent: str | None, command: str, tools: dict, allow_spend: bool) -> str | None:
    """None if allowed, otherwise the reason."""
    agent = agent or ORCHESTRATOR
    for script, sub in calls(command, tools):
        if sub is None or sub in HELP or sub in tools[script]["reads"]:
            continue
        if agent != ORCHESTRATOR:
            return (f"{script} {sub} can spend money or reach customers and only the orchestrator runs it, "
                    "after the human's yes: write a draft and report needs_input")
        if not allow_spend:
            return (f"{script} {sub} can spend money or reach customers: report the draft and the maximum "
                    "spend to the human; it runs only when the human starts the run with --allow-spend")
    return None


def sdk_hook(tools: dict, allow_spend: bool):
    """Agent SDK PreToolUse callback for Bash."""

    async def hook(input_data, tool_use_id, context):
        if input_data.get("tool_name") != "Bash":
            return {}
        command = (input_data.get("tool_input") or {}).get("command", "")
        reason = check(input_data.get("agent_type"), command, tools, allow_spend)
        if reason is None:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": f"spend gate: {reason}",
            }
        }

    return hook


def main(argv: list[str]) -> int:
    """Command hook for native Claude Code. `spend_gate.py [agent]`: without a name, the
    event's agent_type decides (none = the main session, the orchestrator). Fails closed."""
    try:
        tools = load_tools()
        data = json.load(sys.stdin)
    except Exception as exc:  # noqa: BLE001 - any failure must block, not allow
        print(f"spend_gate: could not load config/tools.yaml or the event: {exc}", file=sys.stderr)
        return 2
    if data.get("tool_name") != "Bash":
        return 0
    agent = argv[1] if len(argv) > 1 else data.get("agent_type")
    allow = os.environ.get("TEAM_ALLOW_SPEND") == "1"
    reason = check(agent, (data.get("tool_input") or {}).get("command", ""), tools, allow)
    if reason is None:
        return 0
    print(f"spend gate: {reason}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
