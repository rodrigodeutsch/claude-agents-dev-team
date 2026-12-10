"""Google Analytics 4 reports through the Data API, without an MCP server. Read-only.

Usage:
  python3 tools/ga4.py campaigns --since 2026-12-01 --until 2026-12-07 [--out gtm/reports/data/ga4.csv]
  python3 tools/ga4.py report --since 2026-12-01 --until 2026-12-07 --dimension sessionSource --metric sessions [--metric keyEvents]

`campaigns` prints the common ads CSV (tools/_ads.py) with source ga4: sessions as clicks
and key events as conversions per session campaign, so platform numbers can be checked
against analytics (shared/gtm/tracking.md). `report` prints any dimensions and metrics as JSON rows.

Env: GA4_PROPERTY_ID (numeric) and Google auth (tools/_google.py; scope analytics.readonly).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ads import date, emit_rows, env, fail  # noqa: E402
from _google import access_token  # noqa: E402
from _http import HttpError, request  # noqa: E402

API = "https://analyticsdata.googleapis.com/v1beta"


def run_report(since: str, until: str, dimensions: list[str], metrics: list[str]) -> list[dict]:
    body = {"dateRanges": [{"startDate": since, "endDate": until}],
            "dimensions": [{"name": d} for d in dimensions], "metrics": [{"name": m} for m in metrics],
            "limit": 10000}
    out = request("POST", f"{API}/properties/{env('GA4_PROPERTY_ID')}:runReport", json_body=body,
                  headers={"Authorization": f"Bearer {access_token()}"})
    rows = []
    for r in out.get("rows", []):
        row = {d: v.get("value") for d, v in zip(dimensions, r.get("dimensionValues", []))}
        row.update({m: v.get("value") for m, v in zip(metrics, r.get("metricValues", []))})
        rows.append(row)
    return rows


def campaign_rows(rows: list[dict], since: str, until: str) -> list[dict]:
    return [{"source": "ga4", "date_start": since, "date_stop": until, "campaign_id": "",
             "campaign": r.get("sessionCampaignName"), "impressions": "", "clicks": r.get("sessions", 0),
             "spend": "", "conversions": r.get("keyEvents", 0), "currency": ""} for r in rows]


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="ga4.py", description="GA4 Data API reports (read-only)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("campaigns", "report"):
        s = sub.add_parser(name)
        s.add_argument("--since", required=True)
        s.add_argument("--until", required=True)
        if name == "campaigns":
            s.add_argument("--out")
        else:
            s.add_argument("--dimension", action="append", default=[])
            s.add_argument("--metric", action="append", required=True)
    args = p.parse_args(argv)
    errs: list[str] = []
    date(args.since, "--since", errs)
    date(args.until, "--until", errs)
    if errs:
        return fail("; ".join(errs), 2)
    try:
        if args.cmd == "campaigns":
            rows = run_report(args.since, args.until, ["sessionCampaignName"], ["sessions", "keyEvents"])
            emit_rows(campaign_rows(rows, args.since, args.until), args.out)
        else:
            print(json.dumps(run_report(args.since, args.until, args.dimension, args.metric), separators=(",", ":")))
    except HttpError as e:
        return fail(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
