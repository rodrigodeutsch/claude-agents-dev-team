"""Offline tests for model profiles and overrides (config/models.yaml), and for the
subagent report stats used to compare profiles. No API calls.

Run: python -m unittest discover orchestration
"""
import tempfile
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from unittest import mock

from evals import compare_table, summarize
from loader import apply_profile, load_profiles, model_overrides, profile_name
from runner import RunRecord, apply_message, run_settings


def write(text: str) -> Path:
    f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
    f.write(text)
    f.close()
    return Path(f.name)


class ProfilesFileTest(unittest.TestCase):
    def test_repo_profiles(self):
        cfg = load_profiles()
        self.assertEqual(cfg["default"], "balanced")
        self.assertTrue({"economy", "balanced", "max-quality"} <= set(cfg["profiles"]))

    def test_rejects_bad_values(self):
        cases = {
            "default": "default: nope\nprofiles: {a: {}}\n",
            "unknown agent": "default: a\nprofiles: {a: {nobody: {model: haiku}}}\n",
            "set only": "default: a\nprofiles: {a: {architect: {max_turns: 3}}}\n",
            "model must": "default: a\nprofiles: {a: {architect: {model: gpt}}}\n",
            "effort": "default: a\nprofiles: {a: {architect: {effort: tiny}}}\n",
        }
        for msg, text in cases.items():
            with self.subTest(msg), self.assertRaisesRegex(ValueError, msg):
                load_profiles(write(text))

    def test_star_then_agent_entry(self):
        path = write("default: a\nprofiles:\n  a:\n    '*': {model: haiku, effort: null}\n"
                     "    architect: {model: claude-opus-5-5}\n")
        out = apply_profile({"architect": {"model": "opus", "effort": "high"},
                             "qa-tester": {"model": "sonnet", "effort": "medium"}}, "a", path)
        self.assertEqual(out["architect"], {"model": "claude-opus-5-5", "effort": None})
        self.assertEqual(out["qa-tester"], {"model": "haiku", "effort": None})


class SelectionTest(unittest.TestCase):
    def test_profile_precedence(self):
        with mock.patch.dict("os.environ", {"TEAM_PROFILE": "economy"}):
            self.assertEqual(profile_name(), "economy")
            self.assertEqual(profile_name("max-quality"), "max-quality")
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(profile_name(), "balanced")
        with self.assertRaisesRegex(ValueError, "unknown profile"):
            profile_name("cheapest")

    def test_model_overrides(self):
        env = {"TEAM_MODEL_CODE_REVIEWER": "opus", "TEAM_MODEL_ARCHITECT": "sonnet"}
        out = model_overrides(["architect=haiku"], env)
        self.assertEqual(out, {"code-reviewer": "opus", "architect": "haiku"})
        for bad in (["architect"], ["nobody=opus"], ["architect=gpt-4"]):
            with self.subTest(bad), self.assertRaises(ValueError):
                model_overrides(bad, {})


class RunSettingsTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict("os.environ", {}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_default_orchestrator_is_not_opus(self):
        self.assertEqual(run_settings("autonomous")["orchestrator"]["model"], "sonnet")

    def test_profiles_change_models(self):
        eco = run_settings("autonomous", profile="economy")
        self.assertEqual(eco["orchestrator"]["model"], "haiku")
        self.assertEqual(eco["subagents"]["architect"]["model"], "sonnet")
        top = run_settings("autonomous", profile="max-quality")
        self.assertEqual(top["orchestrator"]["model"], "opus")
        self.assertEqual(top["subagents"]["code-reviewer"]["model"], "opus")

    def test_overrides_win_over_profile_and_poc(self):
        s = run_settings("poc", profile="max-quality", models=["orchestrator=sonnet"])
        self.assertEqual(s["orchestrator"]["model"], "sonnet")
        self.assertEqual(run_settings("poc", profile="max-quality")["orchestrator"]["model"], "haiku")
        # An override for an agent POC mode does not offer is ignored, not added.
        self.assertNotIn("architect", run_settings("poc", models=["architect=opus"])["subagents"])


@dataclass
class ToolUseBlock:
    name: str
    input: dict
    id: str


@dataclass
class ToolResultBlock:
    tool_use_id: str
    content: list = field(default_factory=list)


@dataclass
class AssistantMessage:
    content: list


@dataclass
class UserMessage:
    content: list


class ReportStatsTest(unittest.TestCase):
    def test_reads_status_and_failed_checks(self):
        ok = '{"v":1,"task":"T1","status":"done","summary":"x","next":"done","checks":[{"cmd":"pytest","ok":false,"out":"1 failed"}]}'
        rec = RunRecord()
        apply_message(rec, AssistantMessage([ToolUseBlock("Agent", {"subagent_type": "backend-dev"}, "a"),
                                             ToolUseBlock("Agent", {"subagent_type": "qa-tester"}, "b")]))
        apply_message(rec, UserMessage([ToolResultBlock("a", [{"type": "text", "text": ok},
                                                              {"type": "text", "text": "agentId: 1"}]),
                                         ToolResultBlock("b", [{"type": "text", "text": "prose"}]),
                                         ToolResultBlock("zz", [{"type": "text", "text": ok}])]))
        self.assertEqual(rec.reports, [
            {"agent": "backend-dev", "status": "done", "failed_checks": 1},
            {"agent": "qa-tester", "status": "invalid", "failed_checks": 0},
        ])
        d = rec.to_dict()
        self.assertEqual(d["report_stats"], {"reports": 2, "not_done": 1, "failed_checks": 1})
        self.assertNotIn("agent_call_ids", d)

    def test_compare_table(self):
        run = {"total_cost_usd": 0.5, "total_tokens": {},
               "report_stats": {"reports": 2, "not_done": 1, "failed_checks": 0}}
        s = summarize([{"passed": True, "run": run}])
        self.assertEqual(s["report_stats"]["not_done"], 1)
        table = compare_table({"economy": s})
        self.assertIn("economy", table)
        self.assertIn("1/1", table)


if __name__ == "__main__":
    unittest.main()


class OnDemandTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict("os.environ", {}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def names(self, request=None, **kw):
        return set(run_settings("autonomous", request=request, **kw)["subagents"])

    def test_left_out_unless_needed(self):
        core = self.names("Let users export their order history as CSV")
        self.assertFalse({"ios-developer", "mobile-dev"} & core)
        self.assertIn("frontend-dev", core)
        self.assertIn("ios-developer", self.names("Build an iOS app where users log workouts"))
        self.assertIn("mobile-dev", self.names("Build an app for iPhone and Android in React Native"))

    def test_gtm_agents_join_only_marketing_requests(self):
        gtm = {"gtm-strategist", "market-researcher", "copywriter", "growth-analyst"}
        self.assertFalse(gtm & self.names("Let users export their order history as CSV"))
        self.assertFalse(gtm & self.names("Add a sales report endpoint"))
        self.assertTrue(gtm <= self.names("Plan the marketing for our invoicing app"))
        self.assertIn("copywriter", self.names("Write Google Ads headlines for the app"))

    def test_whole_words_only(self):
        # "swiftly" must not pull in the iOS agent.
        self.assertNotIn("ios-developer", self.names("Fix the report swiftly"))

    def test_with_flag_and_env(self):
        self.assertIn("mobile-dev", self.names("Fix the login crash", with_agents=["mobile-dev"]))
        with mock.patch.dict("os.environ", {"TEAM_WITH": "ios-developer"}):
            self.assertIn("ios-developer", self.names("Fix the login crash"))
        with self.assertRaises(ValueError):
            self.names("x", with_agents=["nobody"])

    def test_spec_named_in_request_counts(self):
        from loader import active_agents
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "docs" / "specs" / "workouts.md"
            spec.parent.mkdir(parents=True)
            spec.write_text("**Scope:** [x] iOS (native)\n", encoding="utf-8")
            agents = {"a": {}, "ios-developer": {"on_demand": ["ios"]}}
            out = active_agents(agents, "Implement docs/specs/workouts.md", base=Path(d))
            self.assertIn("ios-developer", out)
            self.assertNotIn("ios-developer", active_agents(agents, "Implement it", base=Path(d)))

    def test_poc_skips_absent_specialists(self):
        s = run_settings("poc", request="QR code endpoint for any URL")
        self.assertNotIn("mobile-dev", s["subagents"])
        self.assertIn("backend-dev", s["subagents"])
