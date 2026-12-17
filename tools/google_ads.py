"""Google Ads through its REST API, without an MCP server.

Reads print compact output; `apply` creates an approved Search campaign draft, PAUSED.
Unlike the official Google Ads MCP (assets and labels only), the API can create campaigns.

Usage:
  python3 tools/google_ads.py insights --since 2026-12-01 --until 2026-12-07 [--out gtm/reports/data/google.csv]
  python3 tools/google_ads.py campaigns                     # id, name, status, channel
  python3 tools/google_ads.py search "SELECT campaign.name, metrics.clicks FROM campaign WHERE ..."   # any GAQL read
  python3 tools/google_ads.py plan gtm/campaigns/<slug>.yaml   # validate a draft offline, print what apply would create
  python3 tools/google_ads.py apply gtm/campaigns/<slug>.yaml  # create it, paused (needs --allow-spend)

Reads: insights, campaigns, search, plan. Write: apply (config/tools.yaml; the spend gate
and the script itself both refuse it without TEAM_ALLOW_SPEND=1). `search` only reads:
the googleAds:search endpoint cannot change anything.

Env: GOOGLE_ADS_DEVELOPER_TOKEN, GOOGLE_ADS_CUSTOMER_ID (digits, dashes allowed),
GOOGLE_ADS_LOGIN_CUSTOMER_ID (manager account, optional), GOOGLE_ADS_API_VERSION (default
below), and auth: GOOGLE_ACCESS_TOKEN, or GOOGLE_OAUTH_CLIENT_ID + GOOGLE_OAUTH_CLIENT_SECRET
+ GOOGLE_OAUTH_REFRESH_TOKEN (scope https://www.googleapis.com/auth/adwords).

Draft format (gtm/campaigns/<slug>.yaml, written by ads-manager):
  platform: google
  max_total_spend: 600
  campaign:
    name: ...
    daily_budget: 20                   # account currency
    start_date: 2027-01-10
    end_date: 2027-01-31               # required: it bounds the spend
    bidding: maximize_clicks           # maximize_clicks | maximize_conversions | manual_cpc
    locations: [2076]                  # geo target constant ids (2076 = Brazil)
    languages: [1014]                  # language constant ids (1014 = Portuguese)
  ad_groups:
    - name: ...
      cpc_bid: 1.5                     # manual_cpc only
      keywords: [{text: invoicing app, match: PHRASE}]
      ads:
        - final_url: "https://...?utm_source=google&utm_medium=cpc&utm_campaign=..."
          headlines: [...]             # 3 to 15, at most 30 characters each
          descriptions: [...]          # 2 to 4, at most 90 characters each
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ads import DraftError, check_link, date, emit_rows, env, fail, load_draft, positive, require_spend  # noqa: E402
from _google import access_token  # noqa: E402
from _http import HttpError, request  # noqa: E402

API_VERSION = "v24"  # announced April 2026; set GOOGLE_ADS_API_VERSION for a newer one
HOST = "https://googleads.googleapis.com"
BIDDING = {"maximize_clicks": ("targetSpend", {}), "maximize_conversions": ("maximizeConversions", {}),
           "manual_cpc": ("manualCpc", {})}
MATCH_TYPES = {"EXACT", "PHRASE", "BROAD"}
HEADLINE_MAX, DESCRIPTION_MAX = 30, 90


def customer() -> str:
    return env("GOOGLE_ADS_CUSTOMER_ID").replace("-", "")


def call(path: str, body: dict) -> dict:
    version = os.environ.get("GOOGLE_ADS_API_VERSION", API_VERSION)
    headers = {"Authorization": f"Bearer {access_token()}", "developer-token": env("GOOGLE_ADS_DEVELOPER_TOKEN")}
    login = os.environ.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID", "").replace("-", "")
    if login:
        headers["login-customer-id"] = login
    return request("POST", f"{HOST}/{version}/customers/{customer()}/{path}", json_body=body, headers=headers)


def search(query: str) -> list[dict]:
    rows, token = [], None
    while True:
        page = call("googleAds:search", {"query": query, **({"pageToken": token} if token else {})})
        rows.extend(page.get("results", []))
        token = page.get("nextPageToken")
        if not token:
            return rows


def insights_rows(results: list[dict], since: str, until: str) -> list[dict]:
    rows = []
    for r in results:
        m, c = r.get("metrics", {}), r.get("campaign", {})
        rows.append({"source": "google", "date_start": since, "date_stop": until,
                     "campaign_id": c.get("id"), "campaign": c.get("name"),
                     "impressions": m.get("impressions", 0), "clicks": m.get("clicks", 0),
                     "spend": round(int(m.get("costMicros", 0)) / 1_000_000, 2),
                     "conversions": m.get("conversions", 0), "currency": r.get("customer", {}).get("currencyCode", "")})
    return rows


def micros(amount: float) -> int:
    return int(round(amount * 1_000_000))


def validate(draft: dict) -> dict:
    """The mutate operations apply would send, after checking the draft. Raises DraftError."""
    errors: list[str] = []
    cap = positive(draft.get("max_total_spend"), "max_total_spend", errors)
    camp = draft.get("campaign") or {}
    budget = positive(camp.get("daily_budget"), "campaign.daily_budget", errors)
    start, end = date(camp.get("start_date"), "campaign.start_date", errors), date(camp.get("end_date"), "campaign.end_date", errors)
    if start and end and end < start:
        errors.append("campaign: end_date is before start_date")
    days = (end - start).days + 1 if start and end and end >= start else 0
    if cap and budget * days > cap:
        errors.append(f"maximum spend {budget * days:.2f} (daily budget x days) is above max_total_spend {cap:.2f}")
    if not camp.get("name"):
        errors.append("campaign.name is required")
    bidding = camp.get("bidding", "maximize_clicks")
    if bidding not in BIDDING:
        errors.append(f"campaign.bidding must be one of {sorted(BIDDING)}")
    groups = draft.get("ad_groups") or []
    if not groups:
        errors.append("ad_groups: at least one")
    for i, g in enumerate(groups):
        where = f"ad_groups[{i}]"
        if not g.get("name"):
            errors.append(f"{where}.name is required")
        if bidding == "manual_cpc":
            positive(g.get("cpc_bid"), f"{where}.cpc_bid", errors)
        if not g.get("keywords"):
            errors.append(f"{where}.keywords: at least one")
        for k, kw in enumerate(g.get("keywords") or []):
            if not kw.get("text") or kw.get("match") not in MATCH_TYPES:
                errors.append(f"{where}.keywords[{k}]: needs text and match {sorted(MATCH_TYPES)}")
        if not g.get("ads"):
            errors.append(f"{where}.ads: at least one")
        for j, ad in enumerate(g.get("ads") or []):
            w = f"{where}.ads[{j}]"
            check_link(ad.get("final_url"), f"{w}.final_url", errors)
            heads, descs = ad.get("headlines") or [], ad.get("descriptions") or []
            if not 3 <= len(heads) <= 15:
                errors.append(f"{w}.headlines: 3 to 15, got {len(heads)}")
            if not 2 <= len(descs) <= 4:
                errors.append(f"{w}.descriptions: 2 to 4, got {len(descs)}")
            errors += [f"{w}.headlines: {h!r} is {len(h)} characters (max {HEADLINE_MAX})" for h in heads if len(str(h)) > HEADLINE_MAX]
            errors += [f"{w}.descriptions: {d!r} is {len(d)} characters (max {DESCRIPTION_MAX})" for d in descs if len(str(d)) > DESCRIPTION_MAX]
    if errors:
        raise DraftError(errors)
    field, value = BIDDING[bidding]
    campaign = {"name": camp["name"], "status": "PAUSED", "advertisingChannelType": "SEARCH", field: value,
                "networkSettings": {"targetGoogleSearch": True, "targetSearchNetwork": False,
                                    "targetContentNetwork": False},
                # start_date/end_date became start_date_time/end_date_time in v23.
                "startDateTime": f"{start} 00:00:00", "endDateTime": f"{end} 23:59:59",
                "containsEuPoliticalAdvertising": "DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING"}
    return {
        "max_total_spend": round(budget * days, 2),
        "budget": {"name": f"{camp['name']} budget", "amountMicros": str(micros(budget)),
                   "deliveryMethod": "STANDARD", "explicitlyShared": False},
        "campaign": campaign,
        "locations": [str(x) for x in camp.get("locations", [])],
        "languages": [str(x) for x in camp.get("languages", [])],
        "ad_groups": [{
            "group": {"name": g["name"], "status": "ENABLED", "type": "SEARCH_STANDARD",
                      **({"cpcBidMicros": str(micros(g["cpc_bid"]))} if bidding == "manual_cpc" else {})},
            "keywords": [{"text": k["text"], "matchType": k["match"]} for k in g["keywords"]],
            "ads": [{"finalUrls": [a["final_url"]], "responsiveSearchAd": {
                "headlines": [{"text": h} for h in a["headlines"]],
                "descriptions": [{"text": d} for d in a["descriptions"]]}} for a in g["ads"]],
        } for g in groups],
    }


def mutate(resource: str, creates: list[dict]) -> list[str]:
    out = call(f"{resource}:mutate", {"operations": [{"create": c} for c in creates]})
    return [r["resourceName"] for r in out.get("results", [])]


def apply(plan: dict) -> dict:
    """Create the plan with the campaign PAUSED (its ad groups and ads cannot serve while it
    is paused; ads are created paused too). On an error, report what was already created."""
    cid, created = customer(), {"budget": None, "campaign": None, "ad_groups": [], "ads": []}
    try:
        created["budget"] = mutate("campaignBudgets", [plan["budget"]])[0]
        created["campaign"] = mutate("campaigns", [{**plan["campaign"], "campaignBudget": created["budget"]}])[0]
        criteria = [{"campaign": created["campaign"], "location": {"geoTargetConstant": f"geoTargetConstants/{x}"}}
                    for x in plan["locations"]]
        criteria += [{"campaign": created["campaign"], "language": {"languageConstant": f"languageConstants/{x}"}}
                     for x in plan["languages"]]
        if criteria:
            mutate("campaignCriteria", criteria)
        for g in plan["ad_groups"]:
            group = mutate("adGroups", [{**g["group"], "campaign": created["campaign"]}])[0]
            created["ad_groups"].append(group)
            mutate("adGroupCriteria", [{"adGroup": group, "status": "ENABLED", "keyword": k} for k in g["keywords"]])
            created["ads"] += mutate("adGroupAds", [{"adGroup": group, "status": "PAUSED", "ad": a} for a in g["ads"]])
    except HttpError as e:
        return {"ok": False, "customer": cid, "error": str(e), "created_paused": created}
    return {"ok": True, "customer": cid, "status": "PAUSED", "created_paused": created}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="google_ads.py", description="Google Ads API reads and paused campaign creation")
    sub = p.add_subparsers(dest="cmd", required=True)
    ins = sub.add_parser("insights")
    ins.add_argument("--since", required=True)
    ins.add_argument("--until", required=True)
    ins.add_argument("--out")
    sub.add_parser("campaigns")
    sub.add_parser("search").add_argument("query")
    for name in ("plan", "apply"):
        sub.add_parser(name).add_argument("draft")
    args = p.parse_args(argv)
    try:
        if args.cmd == "insights":
            errs: list[str] = []
            date(args.since, "--since", errs)
            date(args.until, "--until", errs)
            if errs:  # also keeps anything but a date out of the GAQL string
                return fail("; ".join(errs), 2)
            q = ("SELECT customer.currency_code, campaign.id, campaign.name, metrics.impressions, metrics.clicks, "
                 "metrics.cost_micros, metrics.conversions FROM campaign "
                 f"WHERE segments.date BETWEEN '{args.since}' AND '{args.until}'")
            emit_rows(insights_rows(search(q), args.since, args.until), args.out)
        elif args.cmd == "campaigns":
            rows = search("SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type FROM campaign")
            print(json.dumps([r.get("campaign", {}) for r in rows], separators=(",", ":")))
        elif args.cmd == "search":
            print(json.dumps(search(args.query), separators=(",", ":")))
        else:
            plan = validate(load_draft(args.draft, "google"))
            if args.cmd == "plan":
                print(json.dumps({"ok": True, **plan}, separators=(",", ":")))
                return 0
            require_spend()
            result = apply(plan)
            print(json.dumps(result, separators=(",", ":")))
            return 0 if result["ok"] else 1
    except DraftError as e:
        print(json.dumps({"ok": False, "errors": e.errors}, separators=(",", ":")))
        return 1
    except HttpError as e:
        return fail(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
