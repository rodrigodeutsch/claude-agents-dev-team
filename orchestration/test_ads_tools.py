"""Offline tests for tools/meta_ads.py, tools/google_ads.py and tools/ga4.py (no API calls).

Run with: python -m unittest discover orchestration
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tools"))
import _ads  # noqa: E402
import ga4  # noqa: E402
import google_ads  # noqa: E402
import meta_ads  # noqa: E402

LINK = "https://example.com/?utm_source=meta&utm_medium=paid&utm_campaign=launch"
META = """platform: meta
max_total_spend: 600
campaign: {name: Launch, objective: OUTCOME_LEADS}
ad_sets:
  - name: Owners BR
    daily_budget: 20
    start_date: 2027-01-01
    end_date: 2027-01-30
    optimization_goal: OFFSITE_CONVERSIONS
    billing_event: IMPRESSIONS
    targeting: {geo_locations: {countries: [BR]}}
    ads:
      - {name: A1, page_id: "42", link: "%s", message: Hi, headline: Invoices in 1 minute, call_to_action: SIGN_UP}
""" % LINK
GOOGLE = """platform: google
max_total_spend: 300
campaign: {name: Search BR, daily_budget: 10, start_date: 2027-01-01, end_date: 2027-01-30,
           bidding: manual_cpc, locations: [2076], languages: [1014]}
ad_groups:
  - name: Invoicing
    cpc_bid: 1.5
    keywords: [{text: invoicing app, match: PHRASE}]
    ads:
      - final_url: "https://example.com/?utm_source=google&utm_medium=cpc&utm_campaign=launch"
        headlines: [Invoices in 1 minute, Free for 30 days, Made for freelancers]
        descriptions: [Send invoices from your phone., Get paid faster with reminders.]
"""


def draft(text: str, platform: str) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        f.write(text)
    try:
        return _ads.load_draft(f.name, platform)
    finally:
        os.unlink(f.name)


class MetaTest(unittest.TestCase):
    def test_plan_is_paused_and_within_the_cap(self):
        plan = meta_ads.validate(draft(META, "meta"))
        self.assertEqual(plan["max_total_spend"], 600.0)  # 20 x 30 days
        self.assertEqual(plan["campaign"]["status"], "PAUSED")
        self.assertIs(plan["campaign"]["is_adset_budget_sharing_enabled"], False)
        adset = plan["ad_sets"][0]["adset"]
        self.assertEqual((adset["status"], adset["daily_budget"]), ("PAUSED", 2000))
        self.assertEqual(plan["ad_sets"][0]["ads"][0]["ad"]["status"], "PAUSED")

    def test_plan_errors(self):
        bad = META.replace("max_total_spend: 600", "max_total_spend: 100").replace("utm_source=meta&", "")
        bad = bad.replace("end_date: 2027-01-30", "end_date: 2026-12-01").replace("OUTCOME_LEADS", "LEADS")
        with self.assertRaises(_ads.DraftError) as e:
            meta_ads.validate(draft(bad, "meta"))
        text = " ".join(e.exception.errors)
        for part in ("utm_source", "before start_date", "OUTCOME_"):
            self.assertIn(part, text)
        with self.assertRaises(_ads.DraftError):
            meta_ads.validate(draft(META.replace("max_total_spend: 600", "max_total_spend: 599"), "meta"))
        with self.assertRaises(_ads.DraftError):
            draft(META, "google")

    def test_apply_sends_paused_objects_in_order(self):
        sent = []
        def fake(method, url, **kw):
            sent.append((url.rsplit("/", 1)[-1], kw["form"]))
            return {"id": str(len(sent))}
        with mock.patch.dict(os.environ, {"META_ACCESS_TOKEN": "t", "META_AD_ACCOUNT_ID": "1"}), \
                mock.patch.object(meta_ads, "request", fake):
            out = meta_ads.apply(meta_ads.validate(draft(META, "meta")))
        self.assertTrue(out["ok"])
        self.assertEqual([s[0] for s in sent], ["campaigns", "adsets", "adcreatives", "ads"])
        for name, form in sent:
            if name != "adcreatives":
                self.assertEqual(form["status"], "PAUSED", name)
        self.assertEqual(sent[1][1]["campaign_id"], "1")
        self.assertIn('"creative_id": "3"', sent[3][1]["creative"])

    def test_apply_refused_without_allow_spend(self):
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
            f.write(META)
        try:
            with mock.patch.dict(os.environ, {"TEAM_ALLOW_SPEND": "0"}), \
                    mock.patch.object(meta_ads, "request", side_effect=AssertionError("no call")):
                with self.assertRaises(SystemExit) as e:
                    meta_ads.main(["apply", f.name])
            self.assertEqual(e.exception.code, 3)
        finally:
            os.unlink(f.name)

    def test_insights_rows(self):
        rows = meta_ads.insights_rows([{"campaign_id": "1", "campaign_name": "Launch", "impressions": "1000",
                                        "clicks": "50", "spend": "12.5", "date_start": "2026-12-01",
                                        "date_stop": "2026-12-07", "account_currency": "BRL",
                                        "actions": [{"action_type": "lead", "value": "4"}]}], "lead")
        self.assertEqual((rows[0]["source"], rows[0]["conversions"], rows[0]["currency"]), ("meta", 4.0, "BRL"))


class GoogleTest(unittest.TestCase):
    def test_plan(self):
        plan = google_ads.validate(draft(GOOGLE, "google"))
        self.assertEqual(plan["max_total_spend"], 300.0)
        self.assertEqual(plan["campaign"]["status"], "PAUSED")
        self.assertEqual(plan["campaign"]["endDateTime"], "2027-01-30 23:59:59")
        self.assertEqual(plan["budget"]["amountMicros"], "10000000")
        self.assertEqual(plan["ad_groups"][0]["group"]["cpcBidMicros"], "1500000")

    def test_character_limits_and_counts(self):
        long = GOOGLE.replace("Free for 30 days", "Free for thirty days and no card needed")
        with self.assertRaises(_ads.DraftError) as e:
            google_ads.validate(draft(long, "google"))
        self.assertIn("max 30", " ".join(e.exception.errors))
        two = GOOGLE.replace(", Made for freelancers", "")
        with self.assertRaises(_ads.DraftError):
            google_ads.validate(draft(two, "google"))

    def test_apply_mutates_in_order(self):
        sent = []
        def fake(method, url, **kw):
            sent.append(url.rsplit("/", 1)[-1])
            ops = kw["json_body"]["operations"]
            return {"results": [{"resourceName": f"r{len(sent)}-{i}"} for i in range(len(ops))]}
        env = {"GOOGLE_ACCESS_TOKEN": "t", "GOOGLE_ADS_DEVELOPER_TOKEN": "d", "GOOGLE_ADS_CUSTOMER_ID": "123-456-7890"}
        with mock.patch.dict(os.environ, env), mock.patch.object(google_ads, "request", fake):
            out = google_ads.apply(google_ads.validate(draft(GOOGLE, "google")))
        self.assertTrue(out["ok"])
        self.assertEqual(out["customer"], "1234567890")
        self.assertEqual(sent, ["campaignBudgets:mutate", "campaigns:mutate", "campaignCriteria:mutate",
                                "adGroups:mutate", "adGroupCriteria:mutate", "adGroupAds:mutate"])

    def test_insights_rejects_non_dates(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(google_ads.main(["insights", "--since", "2026-12-01' OR 1=1", "--until", "2026-12-07"]), 2)

    def test_insights_rows(self):
        rows = google_ads.insights_rows([{"campaign": {"id": "9", "name": "S"}, "customer": {"currencyCode": "BRL"},
                                          "metrics": {"impressions": "100", "clicks": "7", "costMicros": "2500000",
                                                      "conversions": 1.0}}], "2026-12-01", "2026-12-07")
        self.assertEqual((rows[0]["spend"], rows[0]["clicks"]), (2.5, "7"))


class SharedTest(unittest.TestCase):
    def test_out_only_under_reports_data(self):
        with tempfile.TemporaryDirectory() as d, contextlib.chdir(d):
            for bad in ("x.csv", "gtm/reports/x.csv", "gtm/reports/data/../../x.csv", "/tmp/x.csv"):
                with self.assertRaises(SystemExit, msg=bad), contextlib.redirect_stderr(io.StringIO()):
                    _ads.emit_rows([], bad)
            with contextlib.redirect_stdout(io.StringIO()):
                _ads.emit_rows([{"source": "ga4", "campaign": "x"}], "gtm/reports/data/ga4.csv")
            self.assertTrue(Path("gtm/reports/data/ga4.csv").read_text().startswith(",".join(_ads.COLUMNS)))

    def test_ga4_rows(self):
        rows = ga4.campaign_rows([{"sessionCampaignName": "launch", "sessions": "80", "keyEvents": "6"}], "a", "b")
        self.assertEqual((rows[0]["clicks"], rows[0]["conversions"], rows[0]["source"]), ("80", "6", "ga4"))


if __name__ == "__main__":
    unittest.main()
