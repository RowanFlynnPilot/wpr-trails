"""Fetch the NWS forecast for each area the trails fall in.

scrapers/nws_forecast.py is Wausau's, for the banner. These are for scoring:
a trail near Minocqua is scored on Minocqua's temperature and wind, not
Wausau's. One request per area in data/processed/forecast_areas.json.
"""

import json
from pathlib import Path

from scrapers.nws import get_json

AREAS_PATH = Path("data/processed/forecast_areas.json")
OUTPUT_PATH = Path("data/raw/nws_area_forecasts.json")


def main() -> None:
    if not AREAS_PATH.exists():
        raise FileNotFoundError(f"{AREAS_PATH} missing - run scrapers/nws_points.py")
    areas = json.loads(AREAS_PATH.read_text())
    out = {}
    for key, area in areas.items():
        url = f"https://api.weather.gov/gridpoints/{area['office']}/{area['grid_x']},{area['grid_y']}/forecast"
        periods = get_json(url).get("properties", {}).get("periods")
        if not periods:
            raise RuntimeError(f"NWS forecast for area {key} ({area['place']}) missing periods")
        out[key] = periods
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(out))
    print(f"Wrote forecasts for {len(out)} areas to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
