"""Exports the subagents to .claude/agents/<name>.md (Claude Code format).

The orchestrator is not exported: in native Claude Code that role belongs to the
main session. Copy agents/orchestrator/CLAUDE.md into the project's CLAUDE.md if
you want that behavior.

The root CLAUDE.md is already loaded by Claude Code, so it is not repeated here.

Agents with Bash get PreToolUse command hooks that run orchestration/bash_policy.py
and orchestration/spend_gate.py, so those files and pyyaml must be present wherever
the exported agents are used. Frontmatter hooks in a project's .claude/agents/
run only once the folder is trusted.

Models follow the same profile and overrides as main.py (config/models.yaml):
  python orchestration/export_native.py --profile economy --model architect=opus
The main session's model is yours to pick in Claude Code (/model sonnet).
"""
import argparse

import yaml
from loader import BASE, AGENTS_DIR, apply_profile, load_agent, model_overrides, profile_name

OUT = BASE / ".claude" / "agents"


def frontmatter(a: dict) -> dict:
    fm = {
        "name": a["name"],
        "description": a["description"],
        "tools": ", ".join(a["tools"]),
        "model": a["model"],
    }
    if a["max_turns"]:
        fm["maxTurns"] = a["max_turns"]
    if a["effort"]:
        fm["effort"] = a["effort"]
    hooks = []
    if "Bash" in a["tools"]:
        policy = f'python3 "$CLAUDE_PROJECT_DIR/orchestration/bash_policy.py" {a["name"]}'
        # Spend gate: a subagent may run only the read subcommands of the tools/ scripts.
        gate = f'python3 "$CLAUDE_PROJECT_DIR/orchestration/spend_gate.py" {a["name"]}'
        hooks.append({"matcher": "Bash", "hooks": [{"type": "command", "command": policy},
                                                   {"type": "command", "command": gate}]})
    if hooks:
        fm["hooks"] = {"PreToolUse": hooks}
    return fm


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profile", help="model profile from config/models.yaml")
    p.add_argument("--model", action="append", metavar="AGENT=MODEL", help="override one agent's model")
    args = p.parse_args()
    profile = profile_name(args.profile)
    names = [f.name for f in sorted(AGENTS_DIR.iterdir()) if f.is_dir() and f.name != "orchestrator"]
    agents = apply_profile({n: load_agent(n, with_root=False) for n in names}, profile)
    for n, model in model_overrides(args.model).items():
        if n in agents:
            agents[n]["model"] = model
    OUT.mkdir(parents=True, exist_ok=True)
    print("profile", profile)
    for a in agents.values():
        front = "---\n" + yaml.safe_dump(frontmatter(a), sort_keys=False, width=1000) + "---\n\n"
        (OUT / f"{a['name']}.md").write_text(front + a["prompt"], encoding="utf-8")
        print("exported", OUT / f"{a['name']}.md")


if __name__ == "__main__":
    main()
