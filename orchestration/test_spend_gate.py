import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from loader import load_all
from mcp_config import load_mcp, resolve
from spend_gate import check, sdk_hook

HERE = Path(__file__).resolve().parent
SERVERS = {"meta-ads": {"read_tools": ["get_*", "*insights*"], "config": {}},
           "ga4": {"read_tools": ["*"], "config": {}}}
WRITER = {"servers": ["meta-ads"], "write": True}
READER = {"servers": ["meta-ads", "ga4"], "write": False}


class CheckTest(unittest.TestCase):
    def test_reads_allowed(self):
        self.assertIsNone(check("ads-manager", "mcp__meta-ads__get_campaigns", WRITER, SERVERS, False))
        self.assertIsNone(check("growth-analyst", "mcp__meta-ads__get_account_insights", READER, SERVERS, False))
        self.assertIsNone(check("growth-analyst", "mcp__ga4__run_report", READER, SERVERS, False))

    def test_writes_need_allow_spend_and_mcp_write(self):
        tool = "mcp__meta-ads__create_campaign"
        self.assertIn("--allow-spend", check("ads-manager", tool, WRITER, SERVERS, False))
        self.assertIsNone(check("ads-manager", tool, WRITER, SERVERS, True))
        self.assertIn("read-only", check("growth-analyst", tool, READER, SERVERS, True))

    def test_unlisted_server_and_session_denied(self):
        self.assertIsNotNone(check("ads-manager", "mcp__ga4__run_report", WRITER, SERVERS, True))
        self.assertIsNotNone(check(None, "mcp__meta-ads__get_campaigns", None, SERVERS, True))

    def test_other_tools_untouched(self):
        self.assertIsNone(check("ads-manager", "Write", WRITER, SERVERS, False))
        self.assertIsNone(check("ads-manager", "mcp__slack__post_message", WRITER, SERVERS, False))

    def test_sdk_hook(self):
        hook = sdk_hook({"ads-manager": WRITER}, SERVERS, allow_spend=False)
        def run(tool):
            return asyncio.run(hook({"tool_name": tool, "agent_type": "ads-manager"}, "id", None))
        self.assertEqual(run("mcp__meta-ads__get_ads"), {})
        self.assertEqual(run("mcp__meta-ads__update_budget")["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_command_hook(self):
        def run(agent, tool, env=None):
            payload = json.dumps({"tool_name": tool})
            return subprocess.run([sys.executable, str(HERE / "spend_gate.py"), agent], input=payload,
                                  text=True, capture_output=True, env={**(env or {}), "PATH": ""}).returncode
        self.assertEqual(run("ads-manager", "mcp__meta-ads__get_campaigns"), 0)
        self.assertEqual(run("ads-manager", "mcp__meta-ads__create_campaign"), 2)
        self.assertEqual(run("ads-manager", "mcp__meta-ads__create_campaign", {"TEAM_ALLOW_SPEND": "1"}), 0)
        self.assertEqual(run("growth-analyst", "mcp__meta-ads__create_campaign", {"TEAM_ALLOW_SPEND": "1"}), 2)
        self.assertEqual(run("no-such-agent", "mcp__meta-ads__get_campaigns"), 2)  # fails closed


class ConfigTest(unittest.TestCase):
    def test_repo_config(self):
        servers = load_mcp()
        self.assertTrue({"meta-ads", "google-ads", "ga4"} <= set(servers))
        agents = load_all(with_root=False)
        writers = {n for n, a in agents.items() if a["mcp_write"]}
        self.assertEqual(writers, {"ads-manager"})
        self.assertFalse(agents["growth-analyst"]["mcp_write"])

    def test_google_ads_writes_are_not_reads(self):
        servers = {"google-ads": load_mcp()["google-ads"]}
        policy = {"servers": ["google-ads"], "write": True}
        def denied(tool):
            return check("ads-manager", f"mcp__google-ads__{tool}", policy, servers, False) is not None
        self.assertFalse(denied("search_search"))
        self.assertFalse(denied("metadata_get_resource_metadata"))
        self.assertTrue(denied("assets_create_asset"))
        self.assertTrue(denied("labels_manage_labels"))

    def test_rejects_bad_files(self):
        bad = ["servers: {Meta__Ads: {read_tools: ['*'], config: {type: http, url: x}}}",
               "servers: {meta: {read_tools: [], config: {type: http, url: x}}}",
               "servers: {meta: {read_tools: ['*'], config: {type: stdio}}}",
               "servers: {meta: {read_tools: ['*'], config: {type: http}}}"]
        for text in bad:
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "mcp.yaml"
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError, msg=text):
                    load_mcp(path)

    def test_resolve_expands_and_skips_unset(self):
        servers = {"a": {"config": {"type": "http", "url": "u", "headers": {"X": "Bearer ${TOK}"}}},
                   "b": {"config": {"type": "stdio", "command": "c", "env": {"K": "${MISSING}"}}}}
        ready, missing = resolve(["a", "b"], {"TOK": "t"}, servers)
        self.assertEqual(ready["a"]["headers"]["X"], "Bearer t")
        self.assertEqual(missing, {"b": ["MISSING"]})

    def test_native_export_has_servers_and_gate(self):
        from export_native import frontmatter
        fm = frontmatter(load_all(with_root=False)["ads-manager"])
        self.assertIn("mcp__meta-ads__*", fm["tools"])
        self.assertIn("${META_ADS_ACCESS_TOKEN}", json.dumps(fm["mcpServers"]))
        self.assertIn("spend_gate.py", json.dumps(fm["hooks"]))


if __name__ == "__main__":
    unittest.main()
