"""OAuth access token for the Google APIs (Ads, Analytics), standard library only.

GOOGLE_ACCESS_TOKEN wins (for example `gcloud auth application-default print-access-token`).
Otherwise a refresh token is exchanged: GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET,
GOOGLE_OAUTH_REFRESH_TOKEN, minted with the scopes the tool needs
(adwords, analytics.readonly).
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ads import env  # noqa: E402
from _http import request  # noqa: E402

TOKEN_URL = "https://oauth2.googleapis.com/token"


@lru_cache(maxsize=1)
def access_token() -> str:
    token = os.environ.get("GOOGLE_ACCESS_TOKEN", "").strip()
    if token:
        return token
    out = request("POST", TOKEN_URL, form={
        "grant_type": "refresh_token", "client_id": env("GOOGLE_OAUTH_CLIENT_ID"),
        "client_secret": env("GOOGLE_OAUTH_CLIENT_SECRET"), "refresh_token": env("GOOGLE_OAUTH_REFRESH_TOKEN")})
    return out["access_token"]
