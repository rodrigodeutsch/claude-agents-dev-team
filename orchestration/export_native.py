"""Exports the subagents to .claude/agents/<name>.md (Claude Code format).

The orchestrator is not exported: in native Claude Code that role belongs to the
main session. Copy agents/orchestrator/CLAUDE.md into the project's CLAUDE.md if
you want that behavior.

The root CLAUDE.md is already loaded by Claude Code, so it is not repeated here.
"""
from pathlib import Path
from loader import BASE, AGENTS_DIR, load_agent

OUT = BASE / ".claude" / "agents"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for folder in sorted(AGENTS_DIR.iterdir()):
        if not folder.is_dir() or folder.name == "orchestrator":
            continue
        a = load_agent(folder.name, with_root=False)
        front = (
            "---\n"
            f"name: {a['name']}\n"
            f"description: {a['description']}\n"
            f"tools: {', '.join(a['tools'])}\n"
            f"model: {a['model']}\n"
            "---\n\n"
        )
        (OUT / f"{a['name']}.md").write_text(front + a["prompt"], encoding="utf-8")
        print("exported", OUT / f"{a['name']}.md")


if __name__ == "__main__":
    main()
