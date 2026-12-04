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


def load_agent(name: str, with_root: bool = True) -> dict:
    folder = AGENTS_DIR / name
    cfg = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    body = expand_imports((folder / "CLAUDE.md").read_text(encoding="utf-8"))
    if with_root:
        root = expand_imports((BASE / "CLAUDE.md").read_text(encoding="utf-8"))
        body = root + "\n\n---\n\n" + body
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
