"""Offline tests for cost control and routing: the agent call cap, POC mode and the
orchestrator as the only entry point (no API calls).

Run: python -m unittest discover orchestration
"""
import asyncio
import tempfile
import unittest
from pathlib import Path

from call_cap import CallCap
from evals import load_cases
from loader import load_orchestrator, load_poc
from runner import MODES, run_settings


class CallCapTest(unittest.TestCase):
    def test_denies_after_limit_and_ignores_other_tools(self):
        cap = CallCap(2)
        self.assertIsNone(cap.check("Agent"))
        self.assertIsNone(cap.check("Read"))
        self.assertIsNone(cap.check("Task"))
        self.assertIn("cap reached", cap.check("Agent"))
        self.assertEqual(cap.calls, 2)

    def test_reserved_call_is_outside_the_cap_and_used_once(self):
        cap = CallCap(1, {"tech-writer": 1})
        self.assertIsNone(cap.check("Agent", "backend-dev"))
        self.assertIn("cap reached", cap.check("Agent", "frontend-dev"))
        self.assertIsNone(cap.check("Agent", "tech-writer"))
        self.assertIn("reserved", cap.check("Agent", "tech-writer"))
        # The writer first does not take the specialist's slot either.
        cap = CallCap(1, {"tech-writer": 1})
        self.assertIsNone(cap.check("Agent", "tech-writer"))
        self.assertIsNone(cap.check("Agent", "backend-dev"))
        with self.assertRaises(ValueError):
            CallCap(1, {"tech-writer": -1})

    def test_zero_denies_every_agent_call(self):
        self.assertIsNotNone(CallCap(0).check("Agent"))

    def test_invalid_limit(self):
        for bad in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                CallCap(bad)

    def test_sdk_hook_output(self):
        hook = CallCap(0).sdk_hook()
        out = asyncio.run(hook({"tool_name": "Agent"}, "t1", None))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(asyncio.run(hook({"tool_name": "Bash"}, "t2", None)), {})
        hook = CallCap(0, {"tech-writer": 1}).sdk_hook()
        writer = {"tool_name": "Agent", "tool_input": {"subagent_type": "tech-writer"}}
        self.assertEqual(asyncio.run(hook(writer, "t3", None)), {})
        self.assertEqual(asyncio.run(hook(writer, "t4", None))["hookSpecificOutput"]["permissionDecision"], "deny")


class PocConfigTest(unittest.TestCase):
    def test_repo_poc_config(self):
        poc = load_poc()
        self.assertIn("Agent", poc["orchestrator"]["tools"])
        self.assertNotIn("Write", poc["orchestrator"]["tools"])
        self.assertEqual(poc["max_agent_calls"], 2)
        self.assertGreater(poc["max_budget_usd"], 0)
        # Only implementers build: no spec, review or test agents in POC mode.
        self.assertTrue({"frontend-dev", "backend-dev"} <= set(poc["specialists"]))
        for name in ("product-manager", "architect", "code-reviewer", "qa-tester", "tech-writer"):
            self.assertNotIn(name, poc["specialists"])
        # The tech-writer records every POC, cheaply.
        self.assertEqual(poc["writer_agent"], "tech-writer")
        self.assertEqual(poc["writer"]["model"], "haiku")
        self.assertLessEqual(poc["writer"]["max_turns"], 10)
        self.assertNotIn("Bash", poc["writer"]["tools"])

    def _write(self, text: str) -> Path:
        f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        f.write(text)
        f.close()
        return Path(f.name)

    def test_rejects_bad_values(self):
        base = "specialists: [backend-dev]\nmax_agent_calls: 2\nwriter: {agent: tech-writer}\n"
        with self.assertRaisesRegex(ValueError, "Agent tool"):
            load_poc(self._write(base + "orchestrator: {tools: [Read]}\n"))
        with self.assertRaisesRegex(ValueError, "specialists"):
            load_poc(self._write("specialists: [nobody]\nmax_agent_calls: 2\nwriter: {agent: tech-writer}\n"))
        with self.assertRaisesRegex(ValueError, "max_agent_calls"):
            load_poc(self._write("specialists: [backend-dev]\nmax_agent_calls: 0\nwriter: {agent: tech-writer}\n"))
        with self.assertRaisesRegex(ValueError, "writer.agent"):
            load_poc(self._write("specialists: [backend-dev]\nmax_agent_calls: 2\n"))
        with self.assertRaisesRegex(ValueError, "also be a specialist"):
            load_poc(self._write("specialists: [backend-dev]\nmax_agent_calls: 2\nwriter: {agent: backend-dev}\n"))
        with self.assertRaisesRegex(ValueError, "Write tool"):
            load_poc(self._write(base.replace("{agent: tech-writer}", "{agent: tech-writer, tools: [Read]}")))
        with self.assertRaisesRegex(ValueError, "max_budget_usd"):
            load_poc(self._write(base + "max_budget_usd: 0\n"))
        with self.assertRaisesRegex(ValueError, "effort"):
            load_poc(self._write(base + "specialist: {effort: tiny}\n"))
        self.assertEqual(load_poc(self._write(base))["specialists"], ["backend-dev"])

    def test_poc_run_goes_through_the_orchestrator(self):
        s = run_settings("poc", with_agents=["ios-developer", "mobile-dev"])
        orch = load_orchestrator()
        self.assertEqual(s["orchestrator"]["prompt"], orch["prompt"])
        self.assertIn("Mode: poc", s["orchestrator"]["prompt"])
        self.assertEqual(s["orchestrator"]["model"], "haiku")
        poc = load_poc()
        self.assertEqual(set(s["subagents"]), set(poc["specialists"]) | {"tech-writer"})
        for a in s["subagents"].values():
            self.assertEqual(a["model"], "haiku")
            self.assertIn("POC mode (overrides", a["prompt"])
        self.assertIn("poc/<slug>/README.md", s["subagents"]["tech-writer"]["prompt"])
        self.assertNotIn("No test suite", s["subagents"]["tech-writer"]["prompt"])
        self.assertEqual(s["max_agent_calls"], 2)
        self.assertEqual(s["reserved_calls"], {"tech-writer": 1})
        self.assertEqual(run_settings("with-approval")["reserved_calls"], {})
        self.assertEqual(run_settings("poc", max_agent_calls=1)["max_agent_calls"], 1)
        self.assertEqual(run_settings("poc", max_agent_calls=9)["max_agent_calls"], 2)
        self.assertEqual(run_settings("poc", max_budget_usd=0.3)["max_budget_usd"], 0.3)


class OrchestratorOnlyTest(unittest.TestCase):
    """No flow may bypass the orchestrator: every run starts at it and only it delegates."""

    def test_every_mode_starts_at_the_orchestrator(self):
        orch_prompt = load_orchestrator()["prompt"]
        for mode in MODES:
            s = run_settings(mode)
            self.assertEqual(s["orchestrator"]["prompt"], orch_prompt, mode)
            self.assertIn("Agent", s["orchestrator"]["tools"], mode)
            self.assertNotIn("orchestrator", s["subagents"], mode)
            for name, a in s["subagents"].items():
                self.assertNotIn("Agent", a["tools"], f"{mode}: {name} could delegate")
                self.assertNotIn("Task", a["tools"], f"{mode}: {name} could delegate")
        with self.assertRaises(ValueError):
            run_settings("single-agent")

    def test_single_place_builds_sdk_options(self):
        sources = {p.name: p.read_text(encoding="utf-8")
                   for p in Path(__file__).parent.glob("*.py") if not p.name.startswith("test_")}
        builders = [n for n, src in sources.items() if "return ClaudeAgentOptions(" in src]
        callers = [n for n, src in sources.items() if "query(prompt" in src]
        self.assertEqual(builders, ["runner.py"])
        self.assertEqual(sources["runner.py"].count("ClaudeAgentOptions("), 1)
        self.assertEqual(callers, ["runner.py"])

    def test_sdk_options_use_the_orchestrator(self):
        try:
            from runner import build_options
            import claude_agent_sdk  # noqa: F401
        except ImportError:
            self.skipTest("claude_agent_sdk not installed")
        for mode in MODES:
            opts = build_options(mode=mode)
            self.assertEqual(opts.system_prompt, load_orchestrator()["prompt"])
            self.assertIn("Agent", opts.allowed_tools)
        self.assertEqual(set(build_options(mode="poc", with_agents=["ios-developer", "mobile-dev"]).agents), set(load_poc()["specialists"]) | {"tech-writer"})


class CostCasesTest(unittest.TestCase):
    def _load(self, text: str):
        f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        f.write(text)
        f.close()
        return load_cases(Path(f.name))

    def test_size_and_poc_validation(self):
        with self.assertRaisesRegex(ValueError, "size"):
            self._load("- {id: a, request: r, size: huge}\n")
        with self.assertRaisesRegex(ValueError, "poc"):
            self._load("- {id: a, request: r, poc: yes-please}\n")
        with self.assertRaisesRegex(ValueError, "sizing"):
            self._load("- {id: a, request: r, poc: true, size: small}\n")
        self.assertEqual(len(self._load("- {id: a, request: r, poc: true, must_invoke: [backend-dev], max_calls: 1}\n")), 1)

    def test_repo_has_sizing_and_poc_cases(self):
        cases = load_cases()
        self.assertTrue({"answer", "tiny", "small"} <= {c.get("size") for c in cases})
        poc = [c for c in cases if c.get("poc")]
        self.assertTrue(poc)
        # POC cases check routing: each idea must reach a specialist through the orchestrator.
        self.assertTrue(all(c.get("max_calls", 0) >= 1 for c in poc))
        self.assertIn("frontend-dev", {a for c in poc for a in c.get("must_invoke", [])})
        # Every POC ends with a record by the tech-writer.
        self.assertTrue(all("tech-writer" in c.get("must_invoke", []) for c in poc))


if __name__ == "__main__":
    unittest.main()
