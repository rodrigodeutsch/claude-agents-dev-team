"""The checkable items of shared/definition-of-done.md, answered by code at closing.

The orchestrator runs it before the final report instead of opening files to tick the
list. It answers only what code can: which kinds of files changed, whether tests, docs and
the CHANGELOG changed with the code, open blocker or major findings and failed checks from
the run's log, and whether the precheck ran. Whether the code meets the spec stays with
the reviewers.

Usage:
  python3 tools/dod_check.py --base main [--run SLUG]

Prints one JSON object: `items`, each {"item", "ok" (true, false or null = not applicable),
"note"}, and `open` (the items that are false). Exit code 1 when an item is false.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _git import changed_files  # noqa: E402
from run_status import summary  # noqa: E402

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
CODE_ROOTS = ("apps/", "db/", "prompts/", "infra/")
TEST = re.compile(r"(^|/)(tests?|__tests__|e2e)/|(^|/)test_[^/]+$|_test\.\w+$|\.(test|spec)\.\w+$|Tests?/")


def classify(files: list[str]) -> dict[str, list[str]]:
    tests = [f for f in files if TEST.search(f)]
    docs = [f for f in files if (f.startswith("docs/") and not f.startswith("docs/runs/")) or f == "README.md"]
    code = [f for f in files if f.startswith(CODE_ROOTS) and f not in tests]
    return {"code": code, "tests": tests, "docs": docs, "changelog": [f for f in files if f == "CHANGELOG.md"],
            "migrations": [f for f in files if f.startswith("db/")]}


def items(kinds: dict[str, list[str]], run: dict | None, precheck: dict | None) -> list[dict]:
    code = bool(kinds["code"])
    out = [
        {"item": "tests changed with the code", "ok": bool(kinds["tests"]) if code else None,
         "note": f"{len(kinds['code'])} code files, {len(kinds['tests'])} test files"},
        {"item": "README or docs updated", "ok": bool(kinds["docs"]) if code else None,
         "note": ", ".join(kinds["docs"][:5]) or "none"},
        {"item": "CHANGELOG.md updated", "ok": bool(kinds["changelog"]) if code else None, "note": ""},
        {"item": "migrations changed (check they are reversible)", "ok": None,
         "note": ", ".join(kinds["migrations"][:5]) or "no data change"},
    ]
    if run is not None:
        out += [
            {"item": "no open blocker or major findings", "ok": not run["open_findings"],
             "note": json.dumps(run["open_findings"]) if run["open_findings"] else "latest reviews are clean"},
            {"item": "every task done", "ok": not run["not_done"], "note": ", ".join(run["not_done"]) or "all done"},
            {"item": "no failed checks in reports", "ok": run["failed_checks"] == 0,
             "note": f"{run['failed_checks']} failed"},
        ]
    if precheck is not None:
        out.append({"item": "precheck has no blocker or major finding", "ok": precheck.get("blocking", 0) == 0,
                    "note": f"{precheck.get('blocking', 0)} blocking; skipped: "
                            + (", ".join(s["name"] for s in precheck.get("skipped", [])) or "none")})
    return out


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="dod_check.py", description="checkable definition-of-done items")
    p.add_argument("--base", required=True)
    p.add_argument("--run")
    args = p.parse_args(argv)
    if args.run and not SLUG.match(args.run):
        print("--run must be a run slug", file=sys.stderr)
        return 2
    try:
        kinds = classify(changed_files(args.base))
    except (ValueError, subprocess.CalledProcessError) as e:
        print(f"dod_check: {e}", file=sys.stderr)
        return 2
    run = precheck = None
    if args.run:
        folder = Path("docs") / "runs" / args.run
        if (folder / "tasks.json").is_file():
            run = summary(json.loads((folder / "tasks.json").read_text(encoding="utf-8")))
        if (folder / "precheck.json").is_file():
            precheck = json.loads((folder / "precheck.json").read_text(encoding="utf-8"))
    result = items(kinds, run, precheck)
    open_items = [i["item"] for i in result if i["ok"] is False]
    print(json.dumps({"items": result, "open": open_items}, separators=(",", ":")))
    return 1 if open_items else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
