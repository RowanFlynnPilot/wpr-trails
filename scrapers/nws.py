"""One GET for every National Weather Service fetch, with a short retry.

api.weather.gov drops a connection or answers 5xx now and then (a reset
connection failed an hourly run on Dec. 10, 2026). The hourly job makes four
requests, and one bad answer used to fail the whole run, so each request gets
three tries. Anything else (a 404, a changed address) fails at once.
"""

import time

import requests

USER_AGENT = "wpr-trails/0.1 (https://github.com/RowanFlynnPilot/wpr-trails)"
TRIES = 3
WAIT_SEC = 5.0


def get_json(url: str, params: dict | None = None) -> dict:
    for attempt in range(1, TRIES + 1):
        try:
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json"},
                timeout=30,
            )
            if response.status_code < 500:
                response.raise_for_status()
                return response.json()
            problem = f"HTTP {response.status_code}"
        except (requests.ConnectionError, requests.Timeout) as err:
            problem = repr(err)
        if attempt == TRIES:
            raise RuntimeError(f"{url} failed {TRIES} times; last: {problem}")
        print(f"  {url}: {problem} on try {attempt}/{TRIES}; waiting {WAIT_SEC:.0f}s", flush=True)
        time.sleep(WAIT_SEC)
