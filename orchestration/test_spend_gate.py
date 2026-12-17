"""Run with: python -m unittest discover orchestration"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bash_policy import check as bash_check
from loader import load_all
from spend_gate import calls, check, load_tools, sdk_hook

HERE = Path(__file__).resolve().parent
TOOLS = load_tools()


class SpendGateTest(unittest.TestCase):
    def test_reads_are_allowed_for_everyone(self):
        for agent in (None, "ads-manager", "backend-dev"):
            self.assertIsNone(check(agent, "python3 tools/meta_ads.py insights --since 2026-12-01 --until 2026-12-07", TOOLS, False))
            self.assertIsNone(check(agent, "python3 tools/google_ads.py plan gtm/campaigns/x.yaml", TOOLS, False))
            self.assertIsNone(check(agent, "python3 tools/ga4.py report --since a --until b --metric sessions", TOOLS, False))
            self.assertIsNone(check(agent, "python3 tools/meta_ads.py --help", TOOLS, False))

    def test_writes_need_the_orchestrator_and_allow_spend(self):
        cmd = "python3 tools/meta_ads.py apply gtm/campaigns/x.yaml"
        self.assertIn("--allow-spend", check(None, cmd, TOOLS, False))
        self.assertIsNone(check(None, cmd, TOOLS, True))
        self.assertIsNone(check("orchestrator", cmd, TOOLS, True))
        self.assertIn("only the orchestrator", check("ads-manager", cmd, TOOLS, True))

    def test_unknown_subcommands_and_disguises_fail_closed(self):
        for cmd in ["python3 tools/meta_ads.py delete 123", "python3 tools/google_ads.py mutate x",
                    "TEAM_ALLOW_SPEND=1 python3 tools/meta_ads.py apply x.yaml",
                    "cd . && python3 ./tools/google_ads.py apply x.yaml",
                    "python3 /repo/tools/meta_ads.py apply x.yaml"]:
            self.assertIsNotNone(check("backend-dev", cmd, TOOLS, True), cmd)
        self.assertEqual(calls("python3 tools/run_status.py x", TOOLS), [])  # not gated
        self.assertIsNone(check("backend-dev", "pytest apps/api", TOOLS, False))

    def test_sdk_hook(self):
        hook = sdk_hook(TOOLS, allow_spend=False)
        def run(command, agent=None):
            data = {"tool_name": "Bash", "tool_input": {"command": command}}
            if agent:
                data["agent_type"] = agent
            return asyncio.run(hook(data, "id", None))
        self.assertEqual(run("python3 tools/meta_ads.py campaigns"), {})
        self.assertEqual(run("python3 tools/meta_ads.py apply x.yaml")["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_command_hook(self):
        def run(command, agent=None, extra_env=None, argv=()):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            if agent:
                payload["agent_type"] = agent
            env = {**os.environ, "TEAM_ALLOW_SPEND": "0", **(extra_env or {})}
            return subprocess.run([sys.executable, str(HERE / "spend_gate.py"), *argv], input=json.dumps(payload),
                                  text=True, capture_output=True, env=env).returncode
        apply = "python3 tools/google_ads.py apply gtm/campaigns/x.yaml"
        self.assertEqual(run("python3 tools/google_ads.py campaigns"), 0)
        self.assertEqual(run(apply), 2)
        self.assertEqual(run(apply, extra_env={"TEAM_ALLOW_SPEND": "1"}), 0)
        self.assertEqual(run(apply, agent="ads-manager", extra_env={"TEAM_ALLOW_SPEND": "1"}), 2)
        self.assertEqual(run(apply, extra_env={"TEAM_ALLOW_SPEND": "1"}, argv=["ads-manager"]), 2)

    def test_tools_config_validation(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ["tools: {meta_ads.py: {reads: []}}", "tools: {nope.py: {reads: [x]}}",
                        "tools: {tools/meta_ads.py: {reads: [x]}}"]:
                path = Path(d) / "tools.yaml"
                path.write_text(bad)
                with self.assertRaises(ValueError, msg=bad):
                    load_tools(path)


class AgentWiringTest(unittest.TestCase):
    def test_subagents_may_only_read_with_the_ads_scripts(self):
        agents = load_all(with_root=False)
        allow = agents["ads-manager"]["bash_allow"]
        self.assertIsNone(bash_check("python3 tools/meta_ads.py plan gtm/campaigns/launch.yaml", allow))
        self.assertIsNotNone(bash_check("python3 tools/meta_ads.py apply gtm/campaigns/launch.yaml", allow))
        self.assertNotIn("Bash", agents["growth-analyst"]["tools"])  # numbers come in the brief's inputs

    def test_mcp_keys_are_rejected(self):
        import loader
        with self.assertRaisesRegex(ValueError, "mcp_servers"):
            loader._limits("x", {"tools": [], "mcp_servers": ["meta-ads"]})

    def test_native_export_adds_the_gate(self):
        from export_native import frontmatter
        fm = frontmatter(load_all(with_root=False)["ads-manager"])
        self.assertIn("spend_gate.py", json.dumps(fm["hooks"]))
        self.assertNotIn("mcp", json.dumps(fm))

    def test_runner_sets_the_second_lock(self):
        try:
            from runner import build_options
            import claude_agent_sdk  # noqa: F401
        except ImportError:
            self.skipTest("claude_agent_sdk not installed")
        self.assertEqual(build_options().env["TEAM_ALLOW_SPEND"], "0")
        self.assertEqual(build_options(allow_spend=True).env["TEAM_ALLOW_SPEND"], "1")


if __name__ == "__main__":
    unittest.main()
