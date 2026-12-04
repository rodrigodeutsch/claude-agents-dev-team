"""Loads the agents from the agents/<name>/ folders (CLAUDE.md + config.yaml).

Does not depend on the SDK: returns plain dictionaries. The caller decides how to
turn them into an AgentDefinition (main.py) or native files (export_native.py).
"""
from pathlib import Path
import re
import yaml

BASE = Path(__file__).resolve().parent.parent
AGENTS_DIR = BASE / "agents"
IMPORT_LINE = re.compile(r"^@(\S+\.md)\s*$")
PLACEHOLDER = re.compile(r"<[^<>]*\be\.g\.[^<>]*>")
CONTEXT_HEADING = "## Project context"
OWNERSHIP_HEADING = "## File ownership"


def expand_imports(text: str, depth: int = 0) -> str:
    """Replace lines containing only `@path.md` with the file's content.

    Imports do not reduce context cost: the content is loaded along with the file.
    """
    if depth > 3:
        raise RuntimeError("Imports nested too deeply")
    out = []
    for line in text.splitlines():
        m = IMPORT_LINE.match(line)
        if m:
            target = BASE / m.group(1)
            out.append(expand_imports(target.read_text(encoding="utf-8"), depth + 1))
        else:
            out.append(line)
    return "\n".join(out)


def split_sections(text: str) -> list[tuple[str, list[str]]]:
    """Split markdown into (`## heading` line or "", body lines) chunks."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        if line.startswith("## "):
            sections.append((line, []))
        else:
            sections[-1][1].append(line)
    return sections


def trim_project_context(lines: list[str]) -> list[str]:
    """Drop context lines whose value is still an unfilled `<e.g. ...>` placeholder."""
    return [l for l in lines if not PLACEHOLDER.search(l)]


def owner_rows(lines: list[str], agent: str) -> list[str]:
    """Keep the ownership table header plus the rows that name `agent`."""
    table = [l for l in lines if l.startswith("|")]
    rows = [
        r for r in table[2:]
        if agent in (c.strip() for c in r.strip("|").split("|")[0].split(","))
    ]
    if not rows:
        return ["", "Your role owns no paths here: edit only the artifacts the table above assigns you.", ""]
    return [""] + table[:2] + rows + [""]


def scope_root(text: str, agent: str) -> str:
    """Root CLAUDE.md trimmed to what `agent` needs.

    Unfilled Project context placeholders are dropped (the whole section if none is
    filled). Subagents get only their own ownership row; the orchestrator keeps the
    full table because it plans parallel work across scopes.
    """
    out = []
    for heading, lines in split_sections(text):
        if heading.startswith(CONTEXT_HEADING):
            lines = trim_project_context(lines)
            if not any(l.strip() for l in lines):
                continue
        elif heading.startswith(OWNERSHIP_HEADING) and agent != "orchestrator":
            heading, lines = "## Files you may edit", owner_rows(lines, agent)
        out.extend(([heading] if heading else []) + lines)
    return "\n".join(out).strip() + "\n"


def load_agent(name: str, with_root: bool = True) -> dict:
    folder = AGENTS_DIR / name
    cfg = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    body = expand_imports((folder / "CLAUDE.md").read_text(encoding="utf-8"))
    if with_root:
        root = expand_imports((BASE / "CLAUDE.md").read_text(encoding="utf-8"))
        body = scope_root(root, name) + "\n---\n\n" + body
    return {
        "name": name,
        "description": cfg["description"],
        "prompt": body,
        "tools": cfg["tools"],
        "model": cfg["model"],
    }


def load_all(with_root: bool = True) -> dict:
    names = sorted(p.name for p in AGENTS_DIR.iterdir() if p.is_dir())
    return {n: load_agent(n, with_root) for n in names}


def load_orchestrator() -> dict:
    return load_agent("orchestrator")


def load_subagents() -> dict:
    return {n: a for n, a in load_all().items() if n != "orchestrator"}
