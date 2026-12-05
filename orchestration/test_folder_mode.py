import unittest

from export_folder_mode import RULE_AGENTS, SKILL_AGENTS, SUBAGENTS, build
from loader import agent_names


class FolderModeTest(unittest.TestCase):
    def setUp(self):
        self.files = build()

    def test_every_specialist_is_placed_exactly_once(self):
        placed = RULE_AGENTS + SKILL_AGENTS + SUBAGENTS
        self.assertEqual(sorted(placed), sorted(agent_names() - {"orchestrator"}))

    def test_only_read_only_agents_stay_subagents(self):
        agents = [p for p in self.files if p.startswith(".claude/agents/")]
        self.assertEqual(len(agents), 3)
        for path in agents:
            tools = self.files[path].split("tools:")[1].split("\n")[0]
            self.assertNotIn("Write", tools)
            self.assertNotIn("Edit", tools)

    def test_rules_are_path_scoped(self):
        self.assertIn("apps/web/**", self.files[".claude/rules/frontend-dev.md"])

    def test_root_is_short_and_has_no_imports(self):
        root = self.files["CLAUDE.md"]
        self.assertLess(len(root.splitlines()), 60)
        self.assertNotIn("\n@", root)

    def test_vendored_skills_ship_with_license(self):
        for name in ("grill-me", "grilling", "writing-for-agents", "tdd",
                     "diagnosing-bugs", "retro"):
            self.assertIn(f".claude/skills/{name}/SKILL.md", self.files)
        self.assertIn("MIT", self.files[".claude/skills/MATTPOCOCK-LICENSE"])


if __name__ == "__main__":
    unittest.main()
