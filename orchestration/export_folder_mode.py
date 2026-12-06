"""Builds the "folder mode" layout from the same sources as the multi-agent team.

One main Claude Code session does the work. Implementers become path-scoped rules,
process roles and workflows become skills, and only the read-only reviewers and
the debugger stay as subagents. agents/ and workflows/ remain the source of truth.

  python orchestration/export_folder_mode.py --out build/folder-mode

Copy the output (CLAUDE.md and .claude/) into a copy of the project that also has
orchestration/ and agents/ (the Bash hook reads them).
"""
import argparse
import json
import re
from pathlib import Path

import yaml
from export_native import frontmatter
from loader import (BASE, CONTEXT_HEADING, OWNERSHIP_HEADING, apply_profile, load_agent,
                    profile_name, split_sections, trim_project_context)

RULE_AGENTS = ["frontend-dev", "backend-dev", "database-engineer", "devops-engineer",
               "ios-developer", "mobile-dev", "ai-engineer"]
SKILL_AGENTS = ["product-manager", "architect", "ui-designer", "qa-tester", "tech-writer",
                "gtm-strategist", "market-researcher", "copywriter", "growth-analyst", "ads-manager"]
SUBAGENTS = ["code-reviewer", "security-reviewer", "debugger"]
WORKFLOWS = ["feature", "bugfix", "refactor", "hotfix", "gtm"]
# Third-party skills (MIT, license alongside), copied unchanged.
VENDOR = BASE / "vendor" / "mattpocock-skills"

NOTE = ("Folder mode: you are the main session. Where this text mentions a brief, a JSON report "
        "or the orchestrator, work from the human's request and the artifacts, and answer in plain "
        "text. `needs_input` means: ask the human.\n\n")

GUIDE = """
## How to work (folder mode)
You do the work yourself, in one session.
- Size first. A question or text edit: just do it. Code in one area: implement, test, then `code-reviewer`.
- Feature, bug, refactor or hotfix across areas, or marketing work (`workflow-gtm`): use the matching `workflow-*` skill.
- Area rules in `.claude/rules/` load when you read matching files. Before creating the first file in an area, read its rule.
- Roles named in a workflow: implementers are rules; product-manager, architect, ui-designer, qa-tester, tech-writer and the GTM roles are skills.
- Subagents only for `code-reviewer`, `security-reviewer` (auth, user input, secrets) and `debugger` (cause unknown). Give them paths and the diff range, not pasted content.
- Stop for human approval at gates G1 and G2.

## State between sessions
For work spanning phases, keep `docs/runs/<slug>/status.md` current (done, decisions, next step), then suggest `/clear`. A new session reads it first.

## Compact instructions
Keep the current task, decisions, changed files and test commands with their results.
"""


def root_claude_md() -> str:
    text = (BASE / "CLAUDE.md").read_text(encoding="utf-8")
    parts = ["# Project rules"]
    for heading, lines in split_sections(text):
        if heading.startswith(CONTEXT_HEADING):
            lines = trim_project_context(lines)
        elif heading == "## Conventions":
            lines = [l.replace("No agent edits files outside its scope (table below).",
                               "Stay inside the area of the task you are doing.")
                      .replace(", and JSON briefs and reports", "") for l in lines]
        else:
            continue
        if any(l.strip() for l in lines):
            parts += ["", heading, *lines]
    return "\n".join(parts).rstrip() + "\n" + GUIDE


def owned_paths(agent: str) -> list[str]:
    """Globs from the agent's row in the root ownership table."""
    text = (BASE / "CLAUDE.md").read_text(encoding="utf-8")
    for heading, lines in split_sections(text):
        if not heading.startswith(OWNERSHIP_HEADING):
            continue
        for line in lines:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if line.startswith("|") and cells[0] == agent:
                return [p + "**" if p.endswith("/") else p for p in re.findall(r"`([^`]+)`", cells[1])]
    raise SystemExit(f"no ownership paths for {agent} in CLAUDE.md")


def with_front(meta: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(meta, sort_keys=False, width=1000) + "---\n\n" + body.rstrip() + "\n"


def build(profile: str | None = None) -> dict[str, str]:
    """Return {relative path: content} for the whole layout."""
    names = RULE_AGENTS + SKILL_AGENTS + SUBAGENTS
    agents = apply_profile({n: load_agent(n, with_root=False) for n in names}, profile_name(profile))
    files = {"CLAUDE.md": root_claude_md()}
    for n in RULE_AGENTS:
        files[f".claude/rules/{n}.md"] = with_front({"paths": owned_paths(n)}, NOTE + agents[n]["prompt"])
    for n in SKILL_AGENTS:
        files[f".claude/skills/{n}/SKILL.md"] = with_front(
            {"name": n, "description": agents[n]["description"]}, NOTE + agents[n]["prompt"])
    for w in WORKFLOWS:
        text = (BASE / "workflows" / f"{w}.md").read_text(encoding="utf-8")
        files[f".claude/skills/workflow-{w}/SKILL.md"] = with_front(
            {"name": f"workflow-{w}", "description": f"Phases and gates for a {w}. Use when the task is a {w} spanning more than a small edit."},
            NOTE + "Roles below are rules, skills or subagents (see CLAUDE.md); phases run one after another.\n\n" + text)
    for n in SUBAGENTS:
        files[f".claude/agents/{n}.md"] = with_front(
            frontmatter(agents[n]),
            agents[n]["prompt"] + "\n\nReply with a short plain-text list of findings (severity, file:line, fix), not JSON.")
    for src in sorted(VENDOR.rglob("*")):
        if src.is_file() and src.parent != VENDOR:
            files[f".claude/skills/{src.relative_to(VENDOR).as_posix()}"] = src.read_text(encoding="utf-8")
    files[".claude/skills/MATTPOCOCK-LICENSE"] = (VENDOR / "LICENSE").read_text(encoding="utf-8")
    hook = 'python3 "$CLAUDE_PROJECT_DIR/orchestration/bash_policy.py" backend-dev'
    files[".claude/settings.json"] = json.dumps({
        "permissions": {"deny": ["Read(./.env)", "Read(./.env.*)", "Read(./secrets/**)"]},
        # Implementers' deny-list (no force push, hook skipping, hard reset) for every Bash call.
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": hook}]}]},
    }, indent=2) + "\n"
    return files


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=BASE / "build" / "folder-mode")
    p.add_argument("--profile", help="model profile from config/models.yaml")
    args = p.parse_args()
    if args.out.resolve() == BASE:
        raise SystemExit("--out must not be the repository root: it would overwrite CLAUDE.md")
    for rel, content in build(args.profile).items():
        path = args.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print("wrote", path)


if __name__ == "__main__":
    main()
