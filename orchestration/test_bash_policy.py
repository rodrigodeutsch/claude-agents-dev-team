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


class DenyListTest(unittest.TestCase):
    DANGEROUS = [
        "git commit --no-verify -m wip", "git commit -nm wip", "git commit -m wip -n",
        "git push --no-verify", "git push --force", "git push -f origin main",
        "git push --force-with-lease", "git push origin +main", "git reset --hard HEAD~1",
        "git clean -fd", "git -c core.hooksPath=/dev/null commit -m x", "HUSKY=0 git commit -m x",
        "npm test && git commit --no-verify -m x", "cd apps/api; git push -f",
    ]
    SAFE = [
        "git commit -m 'fix login'", "git commit --amend --no-edit", "git push -u origin feat/x",
        "git push --follow-tags", "git reset --soft HEAD~1", "git clean -n", "npm test && git status",
        "pytest -n 4 apps/api",
    ]

    def test_refused_without_allow_list(self):
        for cmd in self.DANGEROUS:
            self.assertIsNotNone(check(cmd, None), cmd)

    def test_refused_even_when_allow_listed(self):
        self.assertIsNotNone(check("git push --force", ["git push *"]))

    def test_safe_without_allow_list(self):
        for cmd in self.SAFE:
            self.assertIsNone(check(cmd, None), cmd)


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

    def test_sdk_hook_deny_list_only(self):
        hook = sdk_hook({"backend-dev": None})
        def run(command):
            data = {"tool_name": "Bash", "tool_input": {"command": command}, "agent_type": "backend-dev"}
            return asyncio.run(hook(data, "id", None))
        self.assertEqual(run("pytest apps/api && git commit -m x"), {})
        self.assertEqual(run("git commit --no-verify -m x")["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_command_hook(self):
        def run(agent, command):
            payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
            return subprocess.run([sys.executable, str(HERE / "bash_policy.py"), agent],
                                  input=payload, text=True, capture_output=True).returncode
        self.assertEqual(run("code-reviewer", "git diff HEAD~1"), 0)
        self.assertEqual(run("code-reviewer", "git push"), 2)
        self.assertEqual(run("no-such-agent", "git diff"), 2)  # fails closed
        self.assertEqual(run("backend-dev", "pytest apps/api"), 0)  # no allow-list
        self.assertEqual(run("backend-dev", "git push --force"), 2)  # deny-list


class OrchestratorPolicyTest(unittest.TestCase):
    """The orchestrator may run only the scripts in tools/."""

    def setUp(self):
        self.allow = load_all(with_root=False)["orchestrator"]["bash_allow"]

    def test_tools_only(self):
        self.assertEqual(self.allow, ["python3 tools/*"])
        self.assertIsNone(check("python3 tools/run_status.py csv-export", self.allow))
        for cmd in ["python3 orchestration/main.py x", "python3 -c 'print(1)'", "rm -rf docs",
                    "python3 tools/../orchestration/main.py", "python3 tools/x.py ../../etc/passwd",
                    "python3 tools/x.py > out", "python3 tools/x.py; rm -rf ."]:
            self.assertIsNotNone(check(cmd, self.allow), cmd)

    def test_sdk_hook_checks_calls_without_agent_type_as_orchestrator(self):
        hook = sdk_hook({"orchestrator": self.allow})
        def run(command, agent=None):
            data = {"tool_name": "Bash", "tool_input": {"command": command}}
            if agent:
                data["agent_type"] = agent
            return asyncio.run(hook(data, "id", None))
        self.assertEqual(run("python3 tools/run_status.py x"), {})
        self.assertEqual(run("git push")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(run("git push", agent="backend-dev"), {})  # not the orchestrator's policy

    def test_native_hook_skips_subagent_calls(self):
        def run(payload):
            return subprocess.run([sys.executable, str(HERE / "bash_policy.py"), "orchestrator"],
                                  input=json.dumps(payload), text=True, capture_output=True).returncode
        self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": "python3 tools/x.py"}}), 0)
        self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": "pytest"}}), 2)
        self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": "pytest"},
                              "agent_type": "backend-dev"}), 0)


class ConfigTest(unittest.TestCase):
    def test_every_agent_has_limits(self):
        for name, a in load_all(with_root=False).items():
            self.assertIsInstance(a["max_turns"], int, name)

    def test_every_bash_agent_gets_the_native_hook(self):
        from export_native import frontmatter
        for name, a in load_all(with_root=False).items():
            if "Bash" in a["tools"]:
                self.assertIn("hooks", frontmatter(a), name)

    def test_reviewers_have_bash_allow(self):
        agents = load_all(with_root=False)
        for name in ["code-reviewer", "security-reviewer", "debugger"]:
            self.assertTrue(agents[name]["bash_allow"], name)


if __name__ == "__main__":
    unittest.main()
