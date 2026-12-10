"""Fetch NWS forecast for the Wausau-area gridpoint."""

import json
from pathlib import Path

from scrapers.nws import get_json

# Gridpoint resolved once from https://api.weather.gov/points/44.9591,-89.6301
NWS_FORECAST_URL = "https://api.weather.gov/gridpoints/GRB/25,50/forecast"
OUTPUT_PATH = Path("data/raw/nws_forecast.json")


def fetch() -> dict:
    return get_json(NWS_FORECAST_URL)


def main() -> None:
    data = fetch()
    periods = data.get("properties", {}).get("periods")
    if not periods:
        raise RuntimeError("NWS forecast missing periods")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(data, indent=2))
    print(f"Wrote forecast ({len(periods)} periods) to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
