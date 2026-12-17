"""Run with: python -m unittest discover orchestration"""
import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from run_state import TABLE_END, TABLE_START, RunLog, entry, write

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE / "tools"))
import run_status  # noqa: E402


def brief(task="T1", to="backend-dev", run="csv-export", **extra):
    b = {"v": 1, "run": run, "task": task, "to": to, "goal": "GET /orders/export streams CSV",
         "outputs": [{"path": "apps/api/x.py", "format": "endpoint"}], "write": ["apps/api/"],
         "done_when": ["pytest passes"], "budget": 40, **extra}
    return {"subagent_type": to, "prompt": json.dumps(b)}


def report(task="T1", **extra):
    return json.dumps({"v": 1, "task": task, "status": "done", "summary": "ok", "next": "none", **extra})


FINDING = {"severity": "major", "where": "apps/api/x.py:3", "note": "n", "suggestion": "s"}


class RunStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.tmp.name)
        self.folder = self.cwd / "docs" / "runs" / "csv-export"

    def tearDown(self):
        self.tmp.cleanup()

    def make_status(self, text=None):
        self.folder.mkdir(parents=True)
        template = (BASE / "docs" / "runs" / "_template-status.md").read_text(encoding="utf-8")
        (self.folder / "status.md").write_text(text if text is not None else template, encoding="utf-8")

    def test_entry_from_brief_and_report(self):
        row = entry(brief(), [{"type": "text", "text": report(artifacts=["apps/api/x.py"],
                    checks=[{"cmd": "pytest", "ok": False, "out": "1 failed"}])}])
        self.assertEqual(row["agent"], "backend-dev")
        self.assertEqual(row["status"], "done")
        self.assertEqual(row["failed_checks"], 1)
        self.assertFalse(row["fix"])
        rev = entry(brief(task="T2", to="code-reviewer", write=[]), report(task="T2", findings=[FINDING]))
        self.assertEqual(rev["findings"], {"major": 1})
        self.assertEqual(entry(brief(), "not json")["status"], "invalid")
        self.assertIsNone(entry({"subagent_type": "x", "prompt": "hello"}, report()))

    def test_nothing_written_without_status_md(self):
        self.assertIsNone(write(entry(brief(), report()), self.cwd))
        self.assertFalse((self.cwd / "docs").exists())

    def test_table_and_log_written(self):
        self.make_status()
        log = RunLog(self.cwd)
        log.record(brief(), {"content": [{"type": "text", "text": report()}]})
        log.record(brief(task="T2", to="code-reviewer", write=[]), report(task="T2", findings=[FINDING]))
        log.record(brief(task="T3", findings=[FINDING]), report(task="T3"))
        rows = json.loads((self.folder / "tasks.json").read_text())
        self.assertEqual([r["task"] for r in rows], ["T1", "T2", "T3"])
        status = (self.folder / "status.md").read_text()
        self.assertEqual(status.count(TABLE_START), 1)
        self.assertIn("| 3 | T3 | backend-dev |", status)
        self.assertIn("1 major", status)
        self.assertIn("## Rulings", status)  # the rest of the file is kept
        state = run_status.summary(rows)
        self.assertEqual(state["fix_cycles"], 1)
        self.assertEqual(state["open_findings"], {"code-reviewer": {"major": 1}})

    def test_status_without_markers_gets_a_section(self):
        self.make_status("# Run: csv-export\n")
        write(entry(brief(), report()), self.cwd)
        text = (self.folder / "status.md").read_text()
        self.assertIn("## Agents invoked", text)
        self.assertIn(TABLE_END, text)

    def test_sdk_hook(self):
        try:
            import claude_agent_sdk  # noqa: F401
        except ImportError:
            self.skipTest("claude_agent_sdk not installed")
        self.make_status()
        log = RunLog(self.cwd)
        hook = log.sdk_hooks()["PostToolUse"][0].hooks[0]
        data = {"tool_name": "Agent", "tool_input": brief(), "tool_response": report()}
        self.assertEqual(asyncio.run(hook(data, "id", None)), {})
        self.assertEqual(len(log.rows), 1)

    def test_command_hook(self):
        self.make_status()
        event = {"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_input": brief(),
                 "tool_response": report(), "cwd": str(self.cwd)}
        out = subprocess.run([sys.executable, str(HERE / "run_state.py"), "hook"], input=json.dumps(event),
                             text=True, capture_output=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue((self.folder / "tasks.json").is_file())

    def test_run_status_cli(self):
        self.make_status()
        write(entry(brief(), report()), self.cwd)
        out = subprocess.run([sys.executable, str(BASE / "tools" / "run_status.py"), "csv-export"],
                             cwd=self.cwd, text=True, capture_output=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["tasks"], {"T1": {"agent": "backend-dev", "status": "done"}})
        bad = subprocess.run([sys.executable, str(BASE / "tools" / "run_status.py"), "../x"],
                             cwd=self.cwd, text=True, capture_output=True)
        self.assertEqual(bad.returncode, 2)


class RunnerWiringTest(unittest.TestCase):
    def test_options_carry_run_state_and_orchestrator_bash_policy(self):
        try:
            from runner import build_options
            import claude_agent_sdk  # noqa: F401
        except ImportError:
            self.skipTest("claude_agent_sdk not installed")
        opts = build_options()
        self.assertIn("PostToolUse", opts.hooks)
        self.assertIn("Bash", opts.allowed_tools)
        poc = build_options(mode="poc")
        self.assertNotIn("Bash", poc.allowed_tools)  # POC orchestrator only delegates


if __name__ == "__main__":
    unittest.main()
