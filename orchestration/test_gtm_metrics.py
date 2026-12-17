"""Offline tests for tools/gtm_metrics.py. Run with: python -m unittest discover orchestration"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tools"))
import gtm_metrics  # noqa: E402

HEADER = "source,date_start,date_stop,campaign_id,campaign,impressions,clicks,spend,conversions,currency\n"


class GtmMetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def file(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_json(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gtm_metrics.main([*args, "--json"])
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())

    def test_rates_significance_targets_and_cross_check(self):
        meta = self.file("meta.csv", HEADER + "meta,a,b,1,Launch,10000,250,300,24,BRL\nmeta,a,b,2,Small,1000,40,50,3,BRL\n")
        google = self.file("google.csv", HEADER + "google,a,b,9,Search,500,50,50,5,BRL\n")
        ga4 = self.file("ga4.csv", HEADER + "ga4,a,b,,launch,,230,,18,\n")
        plan = self.file("plan.md", "---\ntargets: {cpa_max: 13, ctr_min: 0.05, spend_max: 400}\n---\n# Plan\n")
        r = self.run_json(meta, google, ga4, "--plan", plan)
        launch = r["campaigns"][0]
        self.assertAlmostEqual(launch["ctr"], 0.025)
        self.assertAlmostEqual(launch["cpa"], 12.5)
        self.assertTrue(launch["significant"])
        self.assertFalse(r["campaigns"][1]["significant"])  # 40 clicks, 3 conversions
        self.assertEqual(r["paid_total"]["spend"], 400)
        self.assertEqual(r["paid_total"]["conversions"], 32)
        verdicts = {t["target"]: t["verdict"] for t in r["targets"]}
        self.assertEqual(verdicts, {"cpa_max": "met", "ctr_min": "missed", "spend_max": "met"})  # paid CPA 400/32 = 12.5
        self.assertEqual(r["platform_vs_analytics"]["campaigns_matched"], 1)
        self.assertAlmostEqual(r["platform_vs_analytics"]["platform_over_analytics"], 24 / 18)

    def test_missing_numbers_stay_missing(self):
        meta = self.file("meta.csv", HEADER + "meta,a,b,1,Launch,1000,10,20,,BRL\n")
        plan = self.file("plan.md", "---\ntargets: {cpa_max: 5}\n---\n")
        r = self.run_json(meta, "--plan", plan)
        self.assertIsNone(r["campaigns"][0]["cpa"])
        self.assertEqual(r["targets"][0]["verdict"], "no data")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            gtm_metrics.main([meta])
        self.assertIn("Missing data: conversions", out.getvalue())

    def test_unknown_target_and_bad_out(self):
        meta = self.file("meta.csv", HEADER)
        plan = self.file("plan.md", "---\ntargets: {roas_min: 2}\n---\n")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gtm_metrics.main([meta, "--plan", plan]), 2)
            with self.assertRaises(SystemExit):
                gtm_metrics.main([meta, "--out", "gtm/plans/x.md"])


if __name__ == "__main__":
    unittest.main()
