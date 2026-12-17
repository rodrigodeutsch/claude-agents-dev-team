"""Shared pieces of the ads and analytics tools: the common CSV, the spend guard, drafts.

Every `insights` command prints the same columns, so tools/gtm_metrics.py and the
growth-analyst read one shape whatever the platform. Money is in the account currency
(as the platform reports it); `currency` names it when the API gives it.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import os
import sys
import urllib.parse
from pathlib import Path

COLUMNS = ["source", "date_start", "date_stop", "campaign_id", "campaign", "impressions", "clicks",
           "spend", "conversions", "currency"]
OUT_DIR = Path("gtm") / "reports" / "data"
UTM_REQUIRED = ("utm_source", "utm_medium", "utm_campaign")


class DraftError(ValueError):
    """A campaign draft that cannot be applied, with every problem found."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def fail(message: str, code: int = 1) -> int:
    print(message, file=sys.stderr)
    return code


def env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(fail(f"{name} is not set", 2))
    return value


def require_spend() -> None:
    """Writes run only with the human's explicit yes for this run (--allow-spend sets it)."""
    if os.environ.get("TEAM_ALLOW_SPEND") != "1":
        raise SystemExit(fail("refused: this command creates ads (spend). It runs only when the human "
                              "started the run with --allow-spend (TEAM_ALLOW_SPEND=1).", 3))


def emit_rows(rows: list[dict], out: str | None) -> None:
    """Write the common CSV to stdout, or to --out (only under gtm/reports/data/)."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if not out:
        sys.stdout.write(buf.getvalue())
        return
    path = write_out(out, buf.getvalue())
    print(f"{len(rows)} rows -> {path}")


def write_out(out: str, text: str) -> Path:
    """Write a tool's output file; only under gtm/reports/data/, the scripts' only write area."""
    path = Path(out)
    if path.is_absolute() or ".." in path.parts or path.parts[:len(OUT_DIR.parts)] != OUT_DIR.parts:
        raise SystemExit(fail(f"--out must be a file under {OUT_DIR}/", 2))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def date(value, what: str, errors: list[str]) -> dt.date | None:
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        errors.append(f"{what}: expected a date YYYY-MM-DD, got {value!r}")
        return None


def check_link(url, what: str, errors: list[str]) -> None:
    """shared/gtm/tracking.md: every paid link is https and carries the three UTM tags."""
    parsed = urllib.parse.urlparse(str(url or ""))
    if parsed.scheme != "https" or not parsed.netloc:
        errors.append(f"{what}: needs an https URL")
        return
    query = urllib.parse.parse_qs(parsed.query)
    missing = [k for k in UTM_REQUIRED if not query.get(k)]
    if missing:
        errors.append(f"{what}: missing {', '.join(missing)} (shared/gtm/tracking.md)")


def positive(value, what: str, errors: list[str]) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        errors.append(f"{what}: must be a number > 0")
        return 0.0
    return float(value)


def load_draft(path: str, platform: str) -> dict:
    import yaml  # the team's only dependency besides jsonschema (orchestration/requirements.txt)

    p = Path(path)
    if p.suffix not in {".yaml", ".yml"} or not p.is_file():
        raise DraftError([f"{path}: expected an existing .yaml draft (gtm/campaigns/<slug>.yaml)"])
    draft = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(draft, dict) or draft.get("platform") != platform:
        raise DraftError([f"{path}: platform must be {platform!r}"])
    return draft
