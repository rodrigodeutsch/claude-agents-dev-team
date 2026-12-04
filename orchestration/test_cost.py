"""Offline tests for cost control: the agent call cap and POC mode (no SDK calls).

Run: python -m unittest discover orchestration
"""
import asyncio
import tempfile
import unittest
from pathlib import Path

from call_cap import CallCap
from evals import load_cases
from loader import load_poc


class CallCapTest(unittest.TestCase):
    def test_denies_after_limit_and_ignores_other_tools(self):
        cap = CallCap(2)
        self.assertIsNone(cap.check("Agent"))
        self.assertIsNone(cap.check("Read"))
        self.assertIsNone(cap.check("Task"))
        self.assertIn("cap reached", cap.check("Agent"))
        self.assertEqual(cap.calls, 2)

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


class PocConfigTest(unittest.TestCase):
    def test_repo_poc_config(self):
        poc = load_poc()
        self.assertNotIn("Agent", poc["tools"])
        self.assertIn("Workflow: POC", poc["prompt"])
        # None of the team's process is loaded into the POC prompt.
        self.assertNotIn("Definition of Done", poc["prompt"])
        self.assertNotIn("File ownership", poc["prompt"])
        self.assertGreater(poc["max_budget_usd"], 0)

    def _write(self, text: str) -> Path:
        f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        f.write(text)
        f.close()
        return Path(f.name)

    def test_rejects_agent_tool_and_bad_values(self):
        base = "prompt: workflows/poc.md\nmodel: haiku\n"
        with self.assertRaisesRegex(ValueError, "Agent"):
            load_poc(self._write(base + "tools: [Agent, Read]\n"))
        with self.assertRaisesRegex(ValueError, "max_budget_usd"):
            load_poc(self._write(base + "tools: [Read]\nmax_budget_usd: 0\n"))
        with self.assertRaisesRegex(ValueError, "effort"):
            load_poc(self._write(base + "tools: [Read]\neffort: tiny\n"))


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
        with self.assertRaisesRegex(ValueError, "one agent"):
            self._load("- {id: a, request: r, poc: true, must_invoke: [backend-dev]}\n")
        self.assertEqual(len(self._load("- {id: a, request: r, poc: true, max_calls: 0}\n")), 1)

    def test_repo_has_sizing_and_poc_cases(self):
        cases = load_cases()
        self.assertTrue({"answer", "tiny", "small"} <= {c.get("size") for c in cases})
        self.assertTrue(any(c.get("poc") for c in cases))


if __name__ == "__main__":
    unittest.main()
