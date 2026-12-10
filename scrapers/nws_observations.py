"""Fetch recent observations from KCWA (Central WI Airport) for precip totals.

KCWA is the nearest ASOS station to Wausau with reliable hourly precip reporting.
80 records = roughly 3+ days of hourly data, enough for 72h totals with margin.
"""

import json
from pathlib import Path

from scrapers.nws import get_json

STATION = "KCWA"
OBSERVATIONS_URL = f"https://api.weather.gov/stations/{STATION}/observations"
OUTPUT_PATH = Path("data/raw/nws_observations.json")


def fetch() -> dict:
    return get_json(OBSERVATIONS_URL, {"limit": 80})


def main() -> None:
    data = fetch()
    features = data.get("features", [])
    if not features:
        raise RuntimeError(f"No observations returned for {STATION}")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(data, indent=2))
    print(f"Wrote {len(features)} observations from {STATION} to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
