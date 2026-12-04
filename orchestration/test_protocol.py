"""Offline tests for the agent message protocol (no SDK calls, no API key).

Run: python -m unittest discover orchestration
"""
import io
import json
import re
import unittest

from protocol import (BASE, ProtocolError, check_delegation, check_report,
                      check_round_trip, in_scope, parse_brief, parse_report, run_command_hook)

BRIEF = {"v": 1, "run": "csv-export", "task": "T3", "to": "backend-dev",
         "goal": "Export orders as CSV", "outputs": [{"path": "apps/api/export.py"}],
         "write": ["apps/api/"], "done_when": ["pytest passes"], "budget": 40}
REPORT = {"v": 1, "task": "T3", "status": "done", "summary": "Done.",
          "artifacts": ["apps/api/export.py"], "next": "qa-tester"}


def dumps(obj, **changes):
    return json.dumps({**obj, **changes})


def doc_example(name):
    text = (BASE / "shared" / name).read_text(encoding="utf-8")
    return re.search(r"```json\n(.*?)```", text, re.S).group(1)


class ParseTests(unittest.TestCase):
    def test_doc_examples_are_valid(self):
        parse_brief(doc_example("delegation-brief.md"), "backend-dev")
        parse_report(doc_example("output-formats.md"))

    def test_minimal_messages(self):
        self.assertEqual(parse_brief(dumps(BRIEF))["task"], "T3")
        self.assertEqual(parse_report(dumps(REPORT))["status"], "done")

    def test_rejects_prose_and_fences(self):
        for text in ["Here is my report: " + dumps(REPORT), "```json\n" + dumps(REPORT) + "\n```", "[]"]:
            with self.assertRaises(ProtocolError):
                parse_report(text)

    def test_rejects_unknown_and_missing_fields(self):
        with self.assertRaises(ProtocolError) as cm:
            parse_report(dumps({k: v for k, v in REPORT.items() if k != "next"}, extra=1))
        self.assertEqual(len(cm.exception.errors), 2)

    def test_needs_input_requires_questions(self):
        with self.assertRaises(ProtocolError):
            parse_report(dumps(REPORT, status="needs_input"))
        parse_report(dumps(REPORT, status="needs_input", open_questions=["Which date format?"]))

    def test_finding_needs_file_line(self):
        finding = {"severity": "major", "where": "apps/api/export.py", "note": "x"}
        with self.assertRaises(ProtocolError):
            parse_report(dumps(REPORT, findings=[finding]))
        parse_report(dumps(REPORT, findings=[{**finding, "where": "apps/api/export.py:12-14"}]))

    def test_brief_findings_reuse_report_definition(self):
        parse_brief(dumps(BRIEF, findings=[{"severity": "minor", "where": "a.py:1", "note": "n"}]))
        with self.assertRaises(ProtocolError):
            parse_brief(dumps(BRIEF, findings=[{"severity": "huge", "where": "a.py:1", "note": "n"}]))

    def test_brief_rejects_absolute_and_parent_paths(self):
        for bad in ["/etc", "../x"]:
            with self.assertRaises(ProtocolError):
                parse_brief(dumps(BRIEF, write=[bad]))

    def test_brief_target_must_match_subagent(self):
        with self.assertRaises(ProtocolError):
            parse_brief(dumps(BRIEF), "frontend-dev")


class RoundTripTests(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(in_scope("apps/api/x.py", ["apps/api/"]))
        self.assertTrue(in_scope("./.github/ci.yml", [".github/"]))
        self.assertFalse(in_scope("apps/apix/x.py", ["apps/api"]))
        self.assertFalse(in_scope("apps/api/../web/x.ts", ["apps/api/"]))

    def test_consistent(self):
        self.assertEqual(check_round_trip(BRIEF, REPORT), [])

    def test_wrong_task_and_out_of_scope(self):
        problems = check_round_trip(BRIEF, {**REPORT, "task": "T4", "artifacts": ["apps/web/a.ts"]})
        self.assertEqual(len(problems), 2)

    def test_read_only_agent_writes_nothing(self):
        self.assertTrue(check_round_trip({**BRIEF, "write": []}, REPORT))


class HookTests(unittest.TestCase):
    def pre(self, prompt, tool="Agent", agent="backend-dev"):
        return check_delegation({"hook_event_name": "PreToolUse", "tool_name": tool,
                                 "tool_input": {"prompt": prompt, "subagent_type": agent}})

    def test_valid_brief_allowed(self):
        self.assertEqual(self.pre(dumps(BRIEF)), {})
        self.assertEqual(self.pre(dumps(BRIEF), tool="Task"), {})

    def test_free_text_brief_denied(self):
        out = self.pre("GOAL: export CSV")["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("delegation-brief.md", out["permissionDecisionReason"])

    def test_other_tools_ignored(self):
        self.assertEqual(self.pre("anything", tool="Read"), {})

    def test_invalid_report_blocked_once(self):
        event = {"hook_event_name": "SubagentStop", "stop_hook_active": False,
                 "last_assistant_message": "All done!"}
        self.assertEqual(check_report(event)["decision"], "block")
        self.assertEqual(check_report({**event, "stop_hook_active": True}), {})
        self.assertEqual(check_report({**event, "last_assistant_message": dumps(REPORT)}), {})

    def test_command_hook(self):
        out = io.StringIO()
        event = {"hook_event_name": "PreToolUse", "tool_name": "Agent",
                 "tool_input": {"prompt": "do it", "subagent_type": "qa-tester"}}
        run_command_hook(io.StringIO(json.dumps(event)), out)
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
