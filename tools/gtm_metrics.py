"""Campaign metrics against the plan's targets, computed by code instead of by a model.

Reads the shared CSV printed by `meta_ads.py insights`, `google_ads.py insights` and
`ga4.py campaigns` (tools/_ads.py COLUMNS), computes the rates from the counts
(shared/gtm/tracking.md), flags results too small to trust, compares the paid totals with
the plan's targets and checks platform conversions against analytics. The growth-analyst
then writes only the recommendations; a request for the numbers alone needs no agent.

Usage:
  python3 tools/gtm_metrics.py gtm/reports/data/meta.csv [gtm/reports/data/google.csv ...]
      [--plan gtm/plans/<slug>.md] [--min-clicks 100] [--min-conversions 20]
      [--json] [--out gtm/reports/data/<yyyy-mm-dd>-<slug>-metrics.md]

Plan targets live in the plan's YAML front matter (gtm-strategist writes them):
  ---
  targets: {cpa_max: 25, cpc_max: 2, ctr_min: 0.01, cvr_min: 0.05, conversions_min: 40, spend_max: 600}
  ---
Rates are fractions (0.01 = 1%). Money is in the account currency of the CSV.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ads import fail, write_out  # noqa: E402

PAID = ("meta", "google")
TARGETS = {  # key: (metric, "max" or "min")
    "cpa_max": ("cpa", "max"), "cpc_max": ("cpc", "max"), "spend_max": ("spend", "max"),
    "ctr_min": ("ctr", "min"), "cvr_min": ("cvr", "min"), "conversions_min": ("conversions", "min"),
}


def number(value) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def ratio(a: float | None, b: float | None) -> float | None:
    return None if a is None or not b else a / b


def metrics(impressions, clicks, spend, conversions) -> dict:
    return {"impressions": impressions, "clicks": clicks, "spend": spend, "conversions": conversions,
            "ctr": ratio(clicks, impressions), "cpc": ratio(spend, clicks),
            "cvr": ratio(conversions, clicks), "cpa": ratio(spend, conversions)}


def total(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def read_rows(paths: list[str]) -> list[dict]:
    rows = []
    for path in paths:
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                rows.append({**r, **{k: number(r.get(k)) for k in ("impressions", "clicks", "spend", "conversions")}})
    return rows


def plan_targets(path: str | None) -> dict:
    if not path:
        return {}
    import yaml

    text = Path(path).read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    front = yaml.safe_load(text.split("---", 2)[1]) or {}
    targets = front.get("targets") or {}
    unknown = set(targets) - set(TARGETS)
    if unknown:
        raise ValueError(f"{path}: unknown targets {sorted(unknown)}; use {sorted(TARGETS)}")
    return targets


def compute(rows: list[dict], targets: dict, min_clicks: int, min_conversions: int) -> dict:
    def significant(m: dict) -> bool:
        return (m["clicks"] or 0) >= min_clicks and (m["conversions"] or 0) >= min_conversions

    campaigns = []
    for r in rows:
        m = metrics(r["impressions"], r["clicks"], r["spend"], r["conversions"])
        campaigns.append({"source": r.get("source"), "campaign": r.get("campaign"), "period": f"{r.get('date_start')} to {r.get('date_stop')}",
                          "currency": r.get("currency") or "", **m, "significant": significant(m)})
    by_source = {}
    for source in sorted({c["source"] for c in campaigns}):
        cs = [c for c in campaigns if c["source"] == source]
        m = metrics(*(total([c[k] for c in cs]) for k in ("impressions", "clicks", "spend", "conversions")))
        by_source[source] = {**m, "significant": significant(m)}
    paid = [c for c in campaigns if c["source"] in PAID]
    paid_total = metrics(*(total([c[k] for c in paid]) for k in ("impressions", "clicks", "spend", "conversions"))) if paid else None
    checks = []
    for key, goal in targets.items():
        metric, kind = TARGETS[key]
        actual = paid_total.get(metric) if paid_total else None
        verdict = "no data" if actual is None else ("met" if (actual <= goal if kind == "max" else actual >= goal) else "missed")
        checks.append({"target": key, "goal": goal, "actual": actual, "verdict": verdict})
    cross = None
    if paid and "ga4" in by_source:
        ga4 = {(c["campaign"] or "").lower(): c["conversions"] for c in campaigns if c["source"] == "ga4"}
        matched = [(c["conversions"], ga4[(c["campaign"] or "").lower()]) for c in paid if (c["campaign"] or "").lower() in ga4]
        if matched:
            platform, analytics = total([m[0] for m in matched]), total([m[1] for m in matched])
            cross = {"campaigns_matched": len(matched), "platform_conversions": platform,
                     "analytics_conversions": analytics, "platform_over_analytics": ratio(platform, analytics)}
    return {"campaigns": campaigns, "by_source": by_source, "paid_total": paid_total, "targets": checks,
            "platform_vs_analytics": cross, "thresholds": {"min_clicks": min_clicks, "min_conversions": min_conversions}}


def fmt(value, kind: str) -> str:
    if value is None:
        return "-"
    if kind == "rate":
        return f"{value * 100:.2f}%"
    if kind == "money":
        return f"{value:,.2f}"
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def markdown(result: dict, sources: list[str]) -> str:
    head = "| Source | Campaign | Period | Impr. | Clicks | CTR | Spend | CPC | Conv. | CVR | CPA | Significant |"
    lines = [f"Sources: {', '.join(sources)}. Rates computed from the counts by tools/gtm_metrics.py.", "", head,
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in result["campaigns"]:
        lines.append(f"| {c['source']} | {c['campaign']} | {c['period']} | {fmt(c['impressions'], 'n')} | {fmt(c['clicks'], 'n')} | "
                     f"{fmt(c['ctr'], 'rate')} | {fmt(c['spend'], 'money')} {c['currency']} | {fmt(c['cpc'], 'money')} | "
                     f"{fmt(c['conversions'], 'n')} | {fmt(c['cvr'], 'rate')} | {fmt(c['cpa'], 'money')} | "
                     f"{'yes' if c['significant'] else 'not yet'} |")
    t = result["thresholds"]
    lines += ["", f"Significant: at least {t['min_clicks']} clicks and {t['min_conversions']} conversions."]
    if "ga4" in result["by_source"]:
        lines.append("GA4 rows: clicks are sessions and conversions are key events.")
    lines.append("")
    if result["paid_total"]:
        p = result["paid_total"]
        lines.append(f"Paid total: spend {fmt(p['spend'], 'money')}, clicks {fmt(p['clicks'], 'n')}, CTR {fmt(p['ctr'], 'rate')}, "
                     f"conversions {fmt(p['conversions'], 'n')}, CVR {fmt(p['cvr'], 'rate')}, CPA {fmt(p['cpa'], 'money')}.")
    if result["targets"]:
        lines += ["", "| Target | Goal | Actual | Verdict |", "|---|---|---|---|"]
        for c in result["targets"]:
            kind = "rate" if c["target"].startswith(("ctr", "cvr")) else "n" if c["target"].startswith("conversions") else "money"
            lines.append(f"| {c['target']} | {fmt(c['goal'], kind)} | {fmt(c['actual'], kind)} | {c['verdict']} |")
    x = result["platform_vs_analytics"]
    if x:
        lines += ["", f"Platform vs analytics ({x['campaigns_matched']} campaigns matched by name): platform "
                  f"{fmt(x['platform_conversions'], 'n')} conversions, GA4 {fmt(x['analytics_conversions'], 'n')} key events "
                  f"(ratio {fmt(x['platform_over_analytics'], 'n')})."]
    missing = sorted({k for c in result["campaigns"] for k in ("impressions", "clicks", "spend", "conversions")
                      if c[k] is None and c["source"] in PAID})
    if missing:
        lines += ["", f"Missing data: {', '.join(missing)} not reported for some paid campaigns."]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="gtm_metrics.py", description=__doc__.split("\n\n")[0])
    p.add_argument("csv", nargs="+")
    p.add_argument("--plan")
    p.add_argument("--min-clicks", type=int, default=100)
    p.add_argument("--min-conversions", type=int, default=20)
    p.add_argument("--json", action="store_true")
    p.add_argument("--out")
    args = p.parse_args(argv)
    try:
        result = compute(read_rows(args.csv), plan_targets(args.plan), args.min_clicks, args.min_conversions)
    except (OSError, ValueError) as e:
        return fail(str(e), 2)
    text = json.dumps(result, separators=(",", ":")) + "\n" if args.json else markdown(result, args.csv)
    if not args.out:
        sys.stdout.write(text)
        return 0
    print(f"metrics -> {write_out(args.out, text)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
