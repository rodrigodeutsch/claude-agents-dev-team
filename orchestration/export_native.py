"""Exports the subagents to .claude/agents/<name>.md (Claude Code format).

The orchestrator is not exported: in native Claude Code that role belongs to the
main session. Copy agents/orchestrator/CLAUDE.md into the project's CLAUDE.md if
you want that behavior.

The root CLAUDE.md is already loaded by Claude Code, so it is not repeated here.

Agents with `bash_allow` get a PreToolUse command hook that runs
orchestration/bash_policy.py, so that file and pyyaml must be present wherever
the exported agents are used. Frontmatter hooks in a project's .claude/agents/
run only once the folder is trusted.
"""
import yaml
from loader import BASE, AGENTS_DIR, load_agent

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
    if a["bash_allow"]:
        command = f'python3 "$CLAUDE_PROJECT_DIR/orchestration/bash_policy.py" {a["name"]}'
        fm["hooks"] = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]}
    return fm


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for folder in sorted(AGENTS_DIR.iterdir()):
        if not folder.is_dir() or folder.name == "orchestrator":
            continue
        a = load_agent(folder.name, with_root=False)
        front = "---\n" + yaml.safe_dump(frontmatter(a), sort_keys=False, width=1000) + "---\n\n"
        (OUT / f"{a['name']}.md").write_text(front + a["prompt"], encoding="utf-8")
        print("exported", OUT / f"{a['name']}.md")


if __name__ == "__main__":
    main()
