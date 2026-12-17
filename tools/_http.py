"""Small HTTP helper for the tools: JSON in, JSON out, standard library only."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 60


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str, body: str):
        self.status, self.url, self.body = status, url, body
        super().__init__(f"HTTP {status} from {url.split('?')[0]}: {body[:500]}")


def request(method: str, url: str, *, params: dict | None = None, json_body: dict | None = None,
            form: dict | None = None, headers: dict | None = None) -> dict:
    """Send one request and return the decoded JSON body. Raises HttpError on 4xx/5xx."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data, hdrs = None, {"Accept": "application/json", **(headers or {})}
    if json_body is not None:
        data, hdrs["Content-Type"] = json.dumps(json_body).encode(), "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode() or "{}"
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, url, e.read().decode(errors="replace")) from None
    return json.loads(body)
