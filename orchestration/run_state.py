"""Run state written by code: one row per subagent call in docs/runs/<slug>/.

The orchestrator used to add a row to status.md with Edit after every report, and each
edit is one more turn of the run's most expensive context. Now a PostToolUse hook on the
Agent tool does it from the JSON brief and report, which are already parsed and validated:

- docs/runs/<run>/tasks.json  every call, in order (task, agent, goal, status, artifacts,
                              findings by severity, failed checks, fix-loop flag)
- docs/runs/<run>/status.md   the block between TABLE_START and TABLE_END is re-rendered
                              from tasks.json; the orchestrator writes everything else
                              (type, size, phase, gates, rulings, risks)

Nothing is written unless docs/runs/<run>/status.md already exists: the orchestrator
creates it only for standard and large runs, so small and POC runs leave no files.

- runner.build_options registers `sdk_hooks()` on the orchestrator session.
- Native Claude Code: `python3 orchestration/run_state.py hook` as a PostToolUse command
  hook on Agent|Task in .claude/settings.json (docs/protocol.md).
- `python3 tools/run_status.py <slug>` prints the compact state for resuming a run.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from protocol import ProtocolError, parse_brief, parse_report

BASE = Path(__file__).resolve().parent.parent
AGENT_TOOL_NAMES = {"Agent", "Task"}  # "Task" in older Claude Code versions
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")  # same as the brief schema's `run`
SEVERITIES = ("blocker", "major", "minor", "info")
TABLE_START = "<!-- tasks:start (written by orchestration/run_state.py, do not edit) -->"
TABLE_END = "<!-- tasks:end -->"


def texts(response: Any) -> list[str]:
    """Text parts of an Agent tool response: a string, a list of blocks or {"content": [...]}."""
    if isinstance(response, str):
        return [response]
    if isinstance(response, dict):
        if isinstance(response.get("result"), str):
            return [response["result"]]
        return texts(response.get("content"))
    out = []
    for block in response or []:
        text = block.get("text") if isinstance(block, dict) else getattr(block, "text", None)
        if isinstance(text, str):
            out.append(text)
    return out


def entry(tool_input: dict, response: Any) -> dict | None:
    """One task row from an Agent call's brief and the report it returned. None when the
    prompt is not a valid brief (the protocol hook already denied that call)."""
    try:
        brief = parse_brief((tool_input or {}).get("prompt", ""), (tool_input or {}).get("subagent_type"))
    except ProtocolError:
        return None
    row = {"run": brief["run"], "task": brief["task"], "agent": brief["to"], "goal": brief["goal"],
           "fix": bool(brief.get("findings")), "status": "invalid", "artifacts": [],
           "findings": {}, "failed_checks": 0}
    for text in texts(response):
        try:
            report = parse_report(text)
        except ProtocolError:
            continue
        counts = {s: 0 for s in SEVERITIES}
        for f in report.get("findings", []):
            counts[f["severity"]] += 1
        row.update(status=report["status"], artifacts=report.get("artifacts", []),
                   findings={s: n for s, n in counts.items() if n},
                   failed_checks=sum(not c.get("ok") for c in report.get("checks", [])))
        break
    return row


def run_dir(run: str, cwd: Path) -> Path | None:
    """docs/runs/<run>/ when the run has a status.md, otherwise None (nothing is written)."""
    if not SLUG.match(run or ""):
        return None
    folder = Path(cwd) / "docs" / "runs" / run
    return folder if (folder / "status.md").is_file() else None


def render(rows: list[dict]) -> str:
    lines = ["| # | Task | Agent | Goal | Status | Fix | Findings | Artifacts |",
             "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        found = ", ".join(f"{n} {s}" for s, n in r["findings"].items()) or "-"
        if r["failed_checks"]:
            found += f"; {r['failed_checks']} failed check(s)"
        arts = r["artifacts"][:3] + ([f"+{len(r['artifacts']) - 3}"] if len(r["artifacts"]) > 3 else [])
        goal = r["goal"].replace("|", "/")
        lines.append(f"| {i} | {r['task']} | {r['agent']} | {goal} | {r['status']} | "
                     f"{'yes' if r['fix'] else '-'} | {found} | {', '.join(arts) or '-'} |")
    return "\n".join(lines)


def write(row: dict, cwd: Path) -> Path | None:
    """Append the row to tasks.json and re-render the table in status.md."""
    folder = run_dir(row["run"], cwd)
    if folder is None:
        return None
    log = folder / "tasks.json"
    rows = json.loads(log.read_text(encoding="utf-8")) if log.is_file() else []
    rows.append(row)
    log.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    status = folder / "status.md"
    text = status.read_text(encoding="utf-8")
    block = f"{TABLE_START}\n{render(rows)}\n{TABLE_END}"
    if TABLE_START in text and TABLE_END in text:
        head, rest = text.split(TABLE_START, 1)
        text = head + block + rest.split(TABLE_END, 1)[1]
    else:
        text = text.rstrip("\n") + f"\n\n## Agents invoked\n{block}\n"
    status.write_text(text, encoding="utf-8")
    return folder


class RunLog:
    """Rows of the current run in memory (for gates) and on disk (for people and resumes)."""

    def __init__(self, cwd: Path = BASE):
        self.cwd = Path(cwd)
        self.rows: list[dict] = []

    def record(self, tool_input: dict, response: Any) -> dict | None:
        row = entry(tool_input, response)
        if row is not None:
            self.rows.append(row)
            write(row, self.cwd)
        return row

    def sdk_hooks(self) -> dict[str, list]:
        from claude_agent_sdk import HookMatcher

        async def post_agent(input_data, tool_use_id, context):
            if input_data.get("tool_name") in AGENT_TOOL_NAMES:
                self.record(input_data.get("tool_input") or {}, input_data.get("tool_response"))
            return {}

        return {"PostToolUse": [HookMatcher(matcher="|".join(sorted(AGENT_TOOL_NAMES)), hooks=[post_agent])]}


def main(argv: list[str]) -> int:
    """Command hook for native Claude Code: PostToolUse event on stdin. Never blocks."""
    if argv[:1] != ["hook"]:
        print("usage: run_state.py hook   (PostToolUse command hook, event JSON on stdin)", file=sys.stderr)
        return 2
    event = json.load(sys.stdin)
    if event.get("tool_name") in AGENT_TOOL_NAMES:
        row = entry(event.get("tool_input") or {}, event.get("tool_response"))
        if row is not None:
            write(row, Path(event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
