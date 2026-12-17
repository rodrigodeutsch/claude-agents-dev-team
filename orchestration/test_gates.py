"""Run with: python -m unittest discover orchestration"""
import asyncio
import json
import unittest

from gates import Gates, fix_cycles, open_findings, unreviewed
from run_state import RunLog


def row(agent, task, status="done", artifacts=(), findings=None, fix=False, run="r"):
    return {"run": run, "task": task, "agent": agent, "goal": "g", "fix": fix, "status": status,
            "artifacts": list(artifacts), "findings": findings or {}, "failed_checks": 0}


def brief(to, findings=False, run="r"):
    b = {"v": 1, "run": run, "task": "T9", "to": to, "goal": "fix", "outputs": [{"path": "apps/api/x.py", "format": "fix"}],
         "write": ["apps/api/"], "done_when": ["tests pass"], "budget": 10}
    if findings:
        b["findings"] = [{"severity": "major", "where": "apps/api/x.py:1", "note": "n"}]
    return {"subagent_type": to, "prompt": json.dumps(b)}


class GateRulesTest(unittest.TestCase):
    def test_unreviewed_code(self):
        self.assertEqual(unreviewed([row("backend-dev", "T1", artifacts=["apps/api/x.py"])]), ["backend-dev:T1"])
        self.assertEqual(unreviewed([row("backend-dev", "T1", artifacts=["apps/api/x.py"]), row("code-reviewer", "T2")]), [])
        self.assertEqual(unreviewed([row("database-engineer", "T1", artifacts=["docs/design/x-data.md"])]), [])
        self.assertEqual(unreviewed([row("backend-dev", "T1", status="needs_input", artifacts=["apps/api/x.py"])]), [])
        self.assertEqual(unreviewed([row("qa-tester", "T1", artifacts=["tests/e2e/x.py"])]), [])
        rows = [row("backend-dev", "T1", artifacts=["apps/api/x.py"]), row("code-reviewer", "T2"),
                row("backend-dev", "T3", artifacts=["apps/api/x.py"], fix=True)]
        self.assertEqual(unreviewed(rows), ["backend-dev:T3"])  # the fix needs its re-review

    def test_open_findings_use_the_latest_review(self):
        rows = [row("code-reviewer", "T2", findings={"major": 1, "minor": 2})]
        self.assertEqual(open_findings(rows), {"code-reviewer": {"major": 1}})
        rows.append(row("code-reviewer", "T4", findings={"minor": 1}))
        self.assertEqual(open_findings(rows), {})
        self.assertEqual(fix_cycles([row("backend-dev", "T3", fix=True), row("code-reviewer", "T4", fix=True)]), 1)


class GatesTest(unittest.TestCase):
    def gates(self, rows):
        log = RunLog()
        log.rows = rows
        return Gates(log)

    def test_stop_blocks_once_then_warns(self):
        g = self.gates([row("backend-dev", "T1", artifacts=["apps/api/x.py"])])
        self.assertIn("review gate", g.on_stop(False))
        self.assertIsNone(g.on_stop(True))
        self.assertTrue(g.warnings)
        self.assertIsNone(self.gates([]).on_stop(False))

    def test_open_findings_pass_after_the_last_cycle(self):
        found = row("code-reviewer", "T2", findings={"blocker": 1})
        self.assertIn("open findings", self.gates([found]).on_stop(False))
        cycles = [row("backend-dev", "T3", fix=True), row("backend-dev", "T5", fix=True)]
        last = row("code-reviewer", "T6", findings={"blocker": 1}, fix=True)
        self.assertIsNone(self.gates([found, *cycles, last]).on_stop(False))  # escalation is the rule now

    def test_fix_loop_cap(self):
        g = self.gates([row("backend-dev", "T3", fix=True), row("frontend-dev", "T4", fix=True)])
        self.assertIn("Escalate", g.check_delegation(brief("backend-dev", findings=True)))
        self.assertIsNone(g.check_delegation(brief("backend-dev")))  # not a fix brief
        self.assertIsNone(g.check_delegation(brief("backend-dev", findings=True, run="other")))
        self.assertIsNone(self.gates([row("backend-dev", "T3", fix=True)]).check_delegation(brief("backend-dev", findings=True)))

    def test_sdk_hooks(self):
        try:
            import claude_agent_sdk  # noqa: F401
        except ImportError:
            self.skipTest("claude_agent_sdk not installed")
        g = self.gates([row("backend-dev", "T1", artifacts=["apps/api/x.py"])])
        hooks = g.sdk_hooks()
        stop = hooks["Stop"][0].hooks[0]
        self.assertEqual(asyncio.run(stop({"stop_hook_active": False}, None, None))["decision"], "block")

    def test_runner_wires_gates_except_in_poc(self):
        try:
            from runner import build_options
            import claude_agent_sdk  # noqa: F401
        except ImportError:
            self.skipTest("claude_agent_sdk not installed")
        state = {}
        opts = build_options(state=state)
        self.assertIn("Stop", opts.hooks)
        self.assertIsInstance(state["gates"], Gates)
        poc_state = {}
        self.assertNotIn("Stop", build_options(mode="poc", state=poc_state).hooks)
        self.assertIsNone(poc_state["gates"])


if __name__ == "__main__":
    unittest.main()
