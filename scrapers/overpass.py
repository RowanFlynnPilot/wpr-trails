"""One way to ask Overpass: every scraper and transform that queries OSM calls post().

The public server answers 429, 502, 503 and 504 when it is busy, and now and
then a runner can't reach it at all. Each of those is worth waiting out; from
September 2026 the weekly pipeline failed whenever a single request hit one.
A busy stretch can outlast five minutes (it did on Dec. 8, 2026), so each wait
is twice the last: 1, 2, 4 and 8 minutes.
"""

import time

import requests

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "wpr-trails/0.1 (https://github.com/RowanFlynnPilot/wpr-trails)"

MAX_RETRIES = 5
BACKOFF_SEC = 60.0
TRANSIENT = (429, 502, 503, 504)


def post(query: str, timeout: int = 180) -> dict:
    """Run one Overpass query and return its JSON, waiting out busy answers."""
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.post(
                OVERPASS_URL,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
                timeout=timeout,
            )
            if response.status_code in TRANSIENT:
                last_err = f"HTTP {response.status_code}"
            else:
                response.raise_for_status()
                return response.json()
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            last_err = str(exc)
        if attempt < MAX_RETRIES:
            wait = BACKOFF_SEC * 2 ** (attempt - 1)
            print(
                f"    (Overpass attempt {attempt}/{MAX_RETRIES} failed: {last_err}; "
                f"waiting {wait:.0f}s)",
                flush=True,
            )
            time.sleep(wait)
    raise RuntimeError(f"Overpass failed after {MAX_RETRIES} attempts: {last_err}")
