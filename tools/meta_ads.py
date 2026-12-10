"""Meta (Facebook and Instagram) ads through the Marketing API, without an MCP server.

Reads print compact output; `apply` creates an approved draft, everything PAUSED.

Usage:
  python3 tools/meta_ads.py insights --since 2026-12-01 --until 2026-12-07 [--conversion ACTION_TYPE] [--out gtm/reports/data/meta.csv]
  python3 tools/meta_ads.py campaigns                     # id, name, status, objective
  python3 tools/meta_ads.py plan gtm/campaigns/<slug>.yaml   # validate a draft offline, print what apply would create
  python3 tools/meta_ads.py apply gtm/campaigns/<slug>.yaml  # create it, paused (needs --allow-spend)

Reads: insights, campaigns, plan. Write: apply (config/tools.yaml; the spend gate and the
script itself both refuse it without TEAM_ALLOW_SPEND=1). No command activates anything.

Env: META_ACCESS_TOKEN (system user token with ads_management or ads_read),
META_AD_ACCOUNT_ID (act_<id>), META_API_VERSION (default below).

Draft format (gtm/campaigns/<slug>.yaml, written by ads-manager):
  platform: meta
  max_total_spend: 600            # the plan's cap, account currency
  campaign: {name: ..., objective: OUTCOME_LEADS, special_ad_categories: []}
  ad_sets:
    - name: ...
      daily_budget: 20            # account currency; minor units are computed
      start_date: 2027-01-10
      end_date: 2027-01-31        # required: it bounds the spend
      optimization_goal: OFFSITE_CONVERSIONS
      billing_event: IMPRESSIONS
      targeting: {geo_locations: {countries: [BR]}, age_min: 25, age_max: 55}
      promoted_object: {pixel_id: "123", custom_event_type: LEAD}   # optional
      ads:
        - {name: ..., page_id: "123", link: "https://...?utm_source=meta&utm_medium=paid&utm_campaign=...",
           message: ..., headline: ..., description: ..., call_to_action: SIGN_UP, image_hash: ...}
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ads import DraftError, check_link, date, emit_rows, env, fail, load_draft, positive, require_spend  # noqa: E402
from _http import HttpError, request  # noqa: E402

API_VERSION = "v25.0"  # newest Marketing API version listed in Meta's changelog (Feb 2026)
GRAPH = "https://graph.facebook.com"
MINOR_UNITS = 100  # cents; set currency_minor_units in the draft for currencies without them


def url(path: str) -> str:
    return f"{GRAPH}/{os.environ.get('META_API_VERSION', API_VERSION)}/{path}"


def account() -> str:
    acc = env("META_AD_ACCOUNT_ID")
    return acc if acc.startswith("act_") else f"act_{acc}"


def get(path: str, params: dict) -> dict:
    return request("GET", url(path), params={**params, "access_token": env("META_ACCESS_TOKEN")})


def post(path: str, fields: dict) -> dict:
    form = {k: json.dumps(v) if isinstance(v, (dict, list)) else str(v) for k, v in fields.items()}
    return request("POST", url(path), form={**form, "access_token": env("META_ACCESS_TOKEN")})


def paged(path: str, params: dict) -> list[dict]:
    out, page = [], get(path, params)
    while True:
        out.extend(page.get("data", []))
        nxt = (page.get("paging") or {}).get("next")
        if not nxt:
            return out
        page = request("GET", nxt)


def insights_rows(data: list[dict], conversion: str | None) -> list[dict]:
    rows = []
    for d in data:
        conv: float | str = ""
        if conversion:
            conv = sum(float(a.get("value", 0)) for a in d.get("actions", []) if a.get("action_type") == conversion)
        rows.append({"source": "meta", "date_start": d.get("date_start"), "date_stop": d.get("date_stop"),
                     "campaign_id": d.get("campaign_id"), "campaign": d.get("campaign_name"),
                     "impressions": d.get("impressions", 0), "clicks": d.get("clicks", 0),
                     "spend": d.get("spend", 0), "conversions": conv, "currency": d.get("account_currency", "")})
    return rows


def validate(draft: dict) -> dict:
    """The requests apply would send, after checking the draft. Raises DraftError."""
    errors: list[str] = []
    minor = draft.get("currency_minor_units", MINOR_UNITS)
    cap = positive(draft.get("max_total_spend"), "max_total_spend", errors)
    camp = draft.get("campaign") or {}
    if not camp.get("name"):
        errors.append("campaign.name is required")
    if not str(camp.get("objective", "")).startswith("OUTCOME_"):
        errors.append("campaign.objective must be an OUTCOME_* objective")
    sets = draft.get("ad_sets") or []
    if not sets:
        errors.append("ad_sets: at least one")
    total, plan_sets = 0.0, []
    for i, s in enumerate(sets):
        where = f"ad_sets[{i}]"
        budget = positive(s.get("daily_budget"), f"{where}.daily_budget", errors)
        start, end = date(s.get("start_date"), f"{where}.start_date", errors), date(s.get("end_date"), f"{where}.end_date", errors)
        if start and end and end < start:
            errors.append(f"{where}: end_date is before start_date")
        days = (end - start).days + 1 if start and end and end >= start else 0
        total += budget * days
        for key in ("name", "optimization_goal", "billing_event", "targeting"):
            if not s.get(key):
                errors.append(f"{where}.{key} is required")
        ads = s.get("ads") or []
        if not ads:
            errors.append(f"{where}.ads: at least one")
        plan_ads = []
        for j, ad in enumerate(ads):
            w = f"{where}.ads[{j}]"
            for key in ("name", "page_id", "link", "message", "headline", "call_to_action"):
                if not ad.get(key):
                    errors.append(f"{w}.{key} is required")
            check_link(ad.get("link"), f"{w}.link", errors)
            link_data = {"link": ad.get("link"), "message": ad.get("message"), "name": ad.get("headline"),
                         "call_to_action": {"type": ad.get("call_to_action"), "value": {"link": ad.get("link")}}}
            for key, field in (("description", "description"), ("image_hash", "image_hash")):
                if ad.get(key):
                    link_data[field] = ad[key]
            plan_ads.append({
                "creative": {"name": f"{ad.get('name')} creative",
                             "object_story_spec": {"page_id": str(ad.get("page_id")), "link_data": link_data}},
                "ad": {"name": ad.get("name"), "status": "PAUSED"},
            })
        adset = {"name": s.get("name"), "status": "PAUSED", "daily_budget": round(budget * minor),
                 "start_time": f"{start}T00:00:00" if start else None,
                 "end_time": f"{end}T23:59:59" if end else None,
                 "optimization_goal": s.get("optimization_goal"), "billing_event": s.get("billing_event"),
                 "bid_strategy": s.get("bid_strategy", "LOWEST_COST_WITHOUT_CAP"), "targeting": s.get("targeting")}
        if s.get("promoted_object"):
            adset["promoted_object"] = s["promoted_object"]
        plan_sets.append({"adset": adset, "ads": plan_ads})
    if cap and total > cap:
        errors.append(f"maximum spend {total:.2f} (daily budgets x days) is above max_total_spend {cap:.2f}")
    if errors:
        raise DraftError(errors)
    campaign = {"name": camp["name"], "objective": camp["objective"], "status": "PAUSED",
                "special_ad_categories": camp.get("special_ad_categories", []),
                # Required since v24.0 when the budget is on the ad sets (error 4834011 otherwise).
                "is_adset_budget_sharing_enabled": False}
    return {"max_total_spend": round(total, 2), "campaign": campaign, "ad_sets": plan_sets}


def apply(plan: dict) -> dict:
    """Create the plan, all PAUSED. On an error, report what was already created."""
    acc = account()
    created: dict = {"campaign": None, "ad_sets": [], "creatives": [], "ads": []}
    try:
        created["campaign"] = post(f"{acc}/campaigns", plan["campaign"])["id"]
        for s in plan["ad_sets"]:
            adset_id = post(f"{acc}/adsets", {**s["adset"], "campaign_id": created["campaign"]})["id"]
            created["ad_sets"].append(adset_id)
            for a in s["ads"]:
                creative_id = post(f"{acc}/adcreatives", a["creative"])["id"]
                created["creatives"].append(creative_id)
                created["ads"].append(post(f"{acc}/ads", {**a["ad"], "adset_id": adset_id,
                                                          "creative": {"creative_id": creative_id}})["id"])
    except HttpError as e:
        return {"ok": False, "error": str(e), "created_paused": created}
    return {"ok": True, "status": "PAUSED", "created_paused": created}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="meta_ads.py", description="Meta Marketing API reads and paused campaign creation")
    sub = p.add_subparsers(dest="cmd", required=True)
    ins = sub.add_parser("insights")
    ins.add_argument("--since", required=True)
    ins.add_argument("--until", required=True)
    ins.add_argument("--conversion", help="action_type counted as a conversion, e.g. offsite_conversion.fb_pixel_lead")
    ins.add_argument("--out")
    sub.add_parser("campaigns")
    for name in ("plan", "apply"):
        sub.add_parser(name).add_argument("draft")
    args = p.parse_args(argv)
    try:
        if args.cmd == "insights":
            fields = "campaign_id,campaign_name,impressions,clicks,spend,actions,account_currency"
            data = paged(f"{account()}/insights", {"level": "campaign", "fields": fields,
                         "time_range": json.dumps({"since": args.since, "until": args.until})})
            emit_rows(insights_rows(data, args.conversion), args.out)
        elif args.cmd == "campaigns":
            data = paged(f"{account()}/campaigns", {"fields": "id,name,status,effective_status,objective,daily_budget"})
            print(json.dumps(data, separators=(",", ":")))
        else:
            plan = validate(load_draft(args.draft, "meta"))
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
