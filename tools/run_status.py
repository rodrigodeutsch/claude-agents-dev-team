"""Compact state of a run, from docs/runs/<slug>/tasks.json (written by orchestration/run_state.py).

For resuming a run without re-reading every report: the latest status per task, the open
blocker and major findings of the latest review, and the fix-loop cycles so far.

Usage:
  python3 tools/run_status.py SLUG
Prints one JSON object. Exit code 1 when the run has no tasks.json.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
REVIEWERS = ("code-reviewer", "security-reviewer")


def summary(rows: list[dict]) -> dict:
    tasks: dict[str, dict] = {}
    for r in rows:
        tasks[r["task"]] = {"agent": r["agent"], "status": r["status"]}
    last_review = {}
    for r in rows:
        if r["agent"] in REVIEWERS:
            last_review[r["agent"]] = r["findings"]
    open_findings = {a: {s: n for s, n in f.items() if s in ("blocker", "major")} for a, f in last_review.items()}
    return {
        "calls": len(rows),
        "tasks": tasks,
        "not_done": sorted(t for t, v in tasks.items() if v["status"] != "done"),
        "fix_cycles": sum(r["fix"] and r["agent"] not in REVIEWERS for r in rows),
        "open_findings": {a: f for a, f in open_findings.items() if f},
        "failed_checks": sum(r["failed_checks"] for r in rows),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not SLUG.match(argv[0]):
        print(__doc__, file=sys.stderr)
        return 2
    log = Path("docs") / "runs" / argv[0] / "tasks.json"
    if not log.is_file():
        print(json.dumps({"error": f"{log} not found: the run has no status.md, or no agent was called yet"}))
        return 1
    print(json.dumps(summary(json.loads(log.read_text(encoding="utf-8"))), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
