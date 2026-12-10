"""Linters, type checks, secret and dependency scans on the changed files, run once by code.

The orchestrator runs it after the implementers and before the reviewers: lint and type
errors go back to the owner without spending a reviewer, and the reviewers skip what
these tools already cover. Checks and severities live in config/precheck.yaml.

Usage:
  python3 tools/precheck.py --base main [--run SLUG]

Prints one JSON object: the checks that ran and their exit codes, the ones skipped and why,
and `findings` in the report schema's shape (severity, where file:line, note), ready to
copy verbatim into a fix brief. With --run it also writes docs/runs/<slug>/precheck.json
for the reviewers' `inputs`. Exit code 1 when a blocker or major finding was found.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _git import changed_files  # noqa: E402

CONFIG = Path("config") / "precheck.yaml"
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SEVERITIES = ("blocker", "major", "minor", "info")
LOCATION = re.compile(r"^(?P<file>[^\s:]+):(?P<line>\d+)(?::\d+)?:?\s*(?P<msg>.*)$")
MAX_PER_CHECK = 20
TIMEOUT = 600


def load_checks(path: Path = CONFIG) -> list[dict]:
    import yaml

    checks = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("checks") or []
    for c in checks:
        name = c.get("name")
        if not name or c.get("severity") not in SEVERITIES:
            raise ValueError(f"precheck.yaml {name}: needs a name and a severity in {SEVERITIES}")
        if not isinstance(c.get("cmd"), list) or not c["cmd"] or not all(isinstance(a, str) for a in c["cmd"]):
            raise ValueError(f"precheck.yaml {name}: cmd must be a list of strings (no shell)")
        if not isinstance(c.get("when"), list) or not c["when"]:
            raise ValueError(f"precheck.yaml {name}: when must be a non-empty list of patterns")
    return checks


def matching(files: list[str], patterns: list[str]) -> list[str]:
    return [f for f in files if any(fnmatch.fnmatch(f, p) for p in patterns)]


def expand(cmd: list[str], files: list[str], file: str | None = None) -> list[str]:
    out = []
    for arg in cmd:
        if arg == "{files}":
            out.extend(files)
        else:
            out.append(arg.replace("{file}", file or "").replace("{dir}", str(Path(file).parent) if file else "."))
    return out


def findings_from(output: str, check: dict, fallback: str) -> list[dict]:
    found = []
    for line in output.splitlines():
        m = LOCATION.match(line.strip())
        if m and m.group("msg") and not m.group("msg").startswith("note:"):
            found.append({"severity": check["severity"], "where": f"{m.group('file')}:{m.group('line')}",
                          "note": f"{check['name']} ({check.get('category', 'check')}): {m.group('msg')}"[:400]})
        if len(found) >= MAX_PER_CHECK:
            break
    if not found:
        tail = " | ".join(line.strip() for line in output.strip().splitlines()[-5:] if line.strip())
        found.append({"severity": check["severity"], "where": f"{fallback}:1",
                      "note": f"{check['name']} ({check.get('category', 'check')}) failed: {tail or 'no output'}"[:400]})
    return found


def run_check(check: dict, files: list[str]) -> tuple[dict, list[dict]]:
    if check.get("per_file"):
        runs = [(expand(check["cmd"], files, f), str(Path(f).parent) if check.get("cwd") == "{dir}" else ".", f)
                for f in files]
    else:
        runs = [(expand(check["cmd"], files), ".", files[0])]
    worst, findings = 0, []
    for argv, cwd, fallback in runs:
        try:
            proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            findings.append({"severity": check["severity"], "where": f"{fallback}:1",
                             "note": f"{check['name']} timed out after {TIMEOUT}s"})
            worst = worst or 124
            continue
        if proc.returncode != 0:
            worst = worst or proc.returncode
            findings += findings_from(proc.stdout + "\n" + proc.stderr, check, fallback)
    return {"name": check["name"], "category": check.get("category"), "ok": worst == 0, "exit": worst,
            "files": len(files)}, findings


def precheck(base: str, checks: list[dict], files: list[str] | None = None) -> dict:
    files = changed_files(base) if files is None else files
    ran, skipped, findings = [], [], []
    for check in checks:
        hits = matching(files, check["when"])
        if not hits:
            skipped.append({"name": check["name"], "reason": "no matching changed file"})
            continue
        if shutil.which(check["cmd"][0]) is None:
            skipped.append({"name": check["name"], "reason": f"{check['cmd'][0]} is not installed"})
            continue
        result, found = run_check(check, hits)
        ran.append(result)
        findings += found
    blocking = sum(f["severity"] in ("blocker", "major") for f in findings)
    return {"base": base, "changed_files": len(files), "ran": ran, "skipped": skipped,
            "blocking": blocking, "findings": findings}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="precheck.py", description="deterministic checks on the changed files")
    p.add_argument("--base", required=True, help="git revision the work started from, e.g. main")
    p.add_argument("--run", help="run slug: also write docs/runs/<slug>/precheck.json")
    args = p.parse_args(argv)
    if args.run and not SLUG.match(args.run):
        print("--run must be a run slug (lowercase letters, digits, hyphens)", file=sys.stderr)
        return 2
    try:
        result = precheck(args.base, load_checks())
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"precheck: {e}", file=sys.stderr)
        return 2
    text = json.dumps(result, separators=(",", ":"))
    if args.run:
        out = Path("docs") / "runs" / args.run / "precheck.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(text)
    return 1 if result["blocking"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
