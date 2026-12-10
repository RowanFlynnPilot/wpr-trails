"""Fetch the NWS gridpoint feed for Wausau: forecast rainfall amounts.

The plain forecast gives a chance of rain; this feed gives how much, in
blocks of a few hours, about three and a half days ahead. The weekend score
uses it for rain due between now and Saturday.
"""

import json
from pathlib import Path

import requests

USER_AGENT = "wpr-trails/0.1 (https://github.com/RowanFlynnPilot/wpr-trails)"
# Same gridpoint as scrapers/nws_forecast.py.
NWS_GRIDPOINT_URL = "https://api.weather.gov/gridpoints/GRB/25,50"
OUTPUT_PATH = Path("data/raw/nws_gridpoint.json")


def fetch() -> dict:
    response = requests.get(
        NWS_GRIDPOINT_URL,
        headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json"},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def main() -> None:
    data = fetch()
    values = data.get("properties", {}).get("quantitativePrecipitation", {}).get("values")
    if not values:
        raise RuntimeError("NWS gridpoint feed missing quantitativePrecipitation")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(data))
    print(f"Wrote gridpoint feed ({len(values)} rainfall blocks) to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
