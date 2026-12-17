"""Offline tests for tools/precheck.py and tools/dod_check.py. Run with: python -m unittest discover orchestration"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tools"))
import dod_check  # noqa: E402
import precheck  # noqa: E402
from _git import changed_files  # noqa: E402

PY = sys.executable


class PrecheckTest(unittest.TestCase):
    def test_config_is_valid(self):
        checks = precheck.load_checks(BASE / "config" / "precheck.yaml")
        self.assertTrue({"ruff", "gitleaks", "pip-audit"} <= {c["name"] for c in checks})

    def test_runs_matching_installed_checks_and_parses_locations(self):
        checks = [
            {"name": "fake-lint", "category": "lint", "severity": "minor", "when": ["*.py"],
             "cmd": [PY, "-c", "import sys; print(sys.argv[1] + ':3:1: E1 bad'); sys.exit(1)", "{files}"]},
            {"name": "fake-ok", "category": "types", "severity": "major", "when": ["*.py"], "cmd": [PY, "-c", "pass"]},
            {"name": "fake-secrets", "category": "secrets", "severity": "blocker", "when": ["*"], "per_file": True,
             "cmd": [PY, "-c", "import sys; print('leak found'); sys.exit(1)", "{file}"]},
            {"name": "js", "category": "lint", "severity": "minor", "when": ["*.ts"], "cmd": [PY, "-c", "pass"]},
            {"name": "missing", "category": "lint", "severity": "minor", "when": ["*"], "cmd": ["no-such-tool-xyz"]},
        ]
        r = precheck.precheck("main", checks, files=["apps/api/x.py"])
        self.assertEqual([c["name"] for c in r["ran"]], ["fake-lint", "fake-ok", "fake-secrets"])
        self.assertEqual({s["name"] for s in r["skipped"]}, {"js", "missing"})
        self.assertIn({"severity": "minor", "where": "apps/api/x.py:3", "note": "fake-lint (lint): E1 bad"}, r["findings"])
        secret = [f for f in r["findings"] if f["severity"] == "blocker"][0]
        self.assertEqual(secret["where"], "apps/api/x.py:1")
        self.assertIn("leak found", secret["note"])
        self.assertEqual(r["blocking"], 1)

    def test_findings_fit_the_report_schema(self):
        from protocol import parse_report
        r = precheck.precheck("main", [{"name": "x", "severity": "major", "when": ["*"],
                                         "cmd": [PY, "-c", "print('a.py:1: boom'); exit(1)"]}], files=["a.py"])
        report = {"v": 1, "task": "T1", "status": "done", "summary": "s", "next": "n", "findings": r["findings"]}
        parse_report(json.dumps(report))

    def test_rejects_option_like_base(self):
        with self.assertRaises(ValueError):
            changed_files("--output=x")


class DodCheckTest(unittest.TestCase):
    def test_classify_and_items(self):
        kinds = dod_check.classify(["apps/api/x.py", "apps/api/test_x.py", "docs/runs/r/status.md", "README.md", "db/0001.sql"])
        self.assertEqual(kinds["code"], ["apps/api/x.py", "db/0001.sql"])
        self.assertEqual(kinds["tests"], ["apps/api/test_x.py"])
        self.assertEqual(kinds["docs"], ["README.md"])
        run = {"open_findings": {"code-reviewer": {"major": 1}}, "not_done": [], "failed_checks": 0}
        items = {i["item"]: i["ok"] for i in dod_check.items(kinds, run, {"blocking": 0, "skipped": []})}
        self.assertFalse(items["CHANGELOG.md updated"])
        self.assertFalse(items["no open blocker or major findings"])
        self.assertTrue(items["precheck has no blocker or major finding"])
        docs_only = {i["item"]: i["ok"] for i in dod_check.items(dod_check.classify(["docs/x.md"]), None, None)}
        self.assertIsNone(docs_only["tests changed with the code"])  # nothing to test

    def test_cli_in_a_git_repo(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", *a], cwd=d, check=True, capture_output=True)
            git("init", "-q", "-b", "main")
            git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
            Path(d, "apps/api").mkdir(parents=True)
            Path(d, "apps/api/x.py").write_text("x = 1\n")
            Path(d, "CHANGELOG.md").write_text("# Changelog\n")
            out = subprocess.run([PY, str(BASE / "tools" / "dod_check.py"), "--base", "main"], cwd=d,
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 1, out.stderr)
            self.assertEqual(json.loads(out.stdout)["open"], ["tests changed with the code", "README or docs updated"])


if __name__ == "__main__":
    unittest.main()
