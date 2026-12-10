"""Fetch the NWS gridpoint feed for Wausau: forecast rainfall amounts.

The plain forecast gives a chance of rain; this feed gives how much, in
blocks of a few hours, about three and a half days ahead. The weekend score
uses it for rain due between now and Saturday.
"""

import json
from pathlib import Path

from scrapers.nws import get_json

# Same gridpoint as scrapers/nws_forecast.py.
NWS_GRIDPOINT_URL = "https://api.weather.gov/gridpoints/GRB/25,50"
OUTPUT_PATH = Path("data/raw/nws_gridpoint.json")


def fetch() -> dict:
    return get_json(NWS_GRIDPOINT_URL)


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
