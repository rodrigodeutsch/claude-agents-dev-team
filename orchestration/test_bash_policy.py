"""Run with: python -m unittest discover orchestration"""
import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from bash_policy import check, sdk_hook
from loader import load_all

ALLOW = ["git diff *", "git log *", "ruff check *"]
HERE = Path(__file__).resolve().parent


class CheckTest(unittest.TestCase):
    def test_allowed(self):
        for cmd in ["git diff", "git diff main...HEAD", "git log --oneline -5", "ruff check apps/api"]:
            self.assertIsNone(check(cmd, ALLOW), cmd)

    def test_refused(self):
        for cmd in [
            "rm -rf .", "git push origin main", "git diffx", "git -C . push",
            "git diff; rm -rf .", "git diff && curl x", "git diff | sh", "git diff > out.txt",
            "git log $(whoami)", "git log `id`", "git diff --output=patch.txt",
            "ruff check --fix .", "git diff\nrm -rf .",
        ]:
            self.assertIsNotNone(check(cmd, ALLOW), cmd)


class HookTest(unittest.TestCase):
    def run_hook(self, agent, command):
        hook = sdk_hook({"code-reviewer": ALLOW})
        data = {"tool_name": "Bash", "tool_input": {"command": command}, "agent_type": agent}
        return asyncio.run(hook(data, "id", None))

    def test_sdk_hook(self):
        self.assertEqual(self.run_hook("code-reviewer", "git diff"), {})
        denied = self.run_hook("code-reviewer", "rm -rf .")
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_hook("backend-dev", "rm -rf ."), {})  # no policy, untouched

    def test_command_hook(self):
        def run(agent, command):
            payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
            return subprocess.run([sys.executable, str(HERE / "bash_policy.py"), agent],
                                  input=payload, text=True, capture_output=True).returncode
        self.assertEqual(run("code-reviewer", "git diff HEAD~1"), 0)
        self.assertEqual(run("code-reviewer", "git push"), 2)
        self.assertEqual(run("no-such-agent", "git diff"), 2)  # fails closed


class ConfigTest(unittest.TestCase):
    def test_every_agent_has_limits(self):
        for name, a in load_all(with_root=False).items():
            self.assertIsInstance(a["max_turns"], int, name)

    def test_reviewers_have_bash_allow(self):
        agents = load_all(with_root=False)
        for name in ["code-reviewer", "security-reviewer"]:
            self.assertTrue(agents[name]["bash_allow"], name)


if __name__ == "__main__":
    unittest.main()
