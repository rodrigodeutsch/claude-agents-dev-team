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
EFFORT_LEVELS = {"low", "medium", "high", "xhigh", "max"}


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
        **_limits(name, cfg),
    }


def _limits(name: str, cfg: dict) -> dict:
    """Validate and return max_turns, effort and bash_allow (all optional)."""
    max_turns = cfg.get("max_turns")
    if max_turns is not None and (not isinstance(max_turns, int) or max_turns < 1):
        raise ValueError(f"{name}: max_turns must be a positive integer")
    effort = cfg.get("effort")
    if effort is not None and effort not in EFFORT_LEVELS:
        raise ValueError(f"{name}: effort must be one of {sorted(EFFORT_LEVELS)}")
    bash_allow = cfg.get("bash_allow")
    if bash_allow is not None:
        if "Bash" not in cfg["tools"]:
            raise ValueError(f"{name}: bash_allow is set but Bash is not in tools")
        if not bash_allow or not all(isinstance(p, str) and p.strip() for p in bash_allow):
            raise ValueError(f"{name}: bash_allow must be a non-empty list of command patterns")
    return {"max_turns": max_turns, "effort": effort, "bash_allow": bash_allow}


def load_all(with_root: bool = True) -> dict:
    names = sorted(p.name for p in AGENTS_DIR.iterdir() if p.is_dir())
    return {n: load_agent(n, with_root) for n in names}


def load_orchestrator() -> dict:
    return load_agent("orchestrator")


def load_subagents() -> dict:
    return {n: a for n, a in load_all().items() if n != "orchestrator"}
