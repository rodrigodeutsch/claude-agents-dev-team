import re
import unittest

from loader import BASE, load_all

GTM = ["gtm-strategist", "market-researcher", "copywriter", "growth-analyst", "ads-manager"]


class GtmTeamTest(unittest.TestCase):
    def test_gtm_agents_are_on_demand_and_lean(self):
        agents = load_all(with_root=False)
        for name in GTM:
            self.assertTrue(agents[name]["on_demand"], name)
            self.assertLess(len(agents[name]["prompt"].split()), 300, name)
            self.assertIn(agents[name]["model"], {"haiku", "sonnet"}, name)

    def test_playbooks_exist_and_stay_short(self):
        agents = load_all(with_root=False)
        named = {p for n in GTM for p in re.findall(r"shared/gtm/[\w-]+\.md", agents[n]["prompt"])}
        self.assertTrue(named)
        for path in named:
            self.assertTrue((BASE / path).is_file(), path)
            self.assertLess(len((BASE / path).read_text(encoding="utf-8").split()), 320, path)

    def test_borrowed_playbooks_ship_with_license(self):
        self.assertIn("MIT License", (BASE / "vendor/marketingskills/LICENSE").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
