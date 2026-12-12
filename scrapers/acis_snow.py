"""Fetch daily snow depth and snowfall from weather stations around the trails.

Source: the Regional Climate Centers' ACIS service (free, no key), which
carries the airport, co-op observer and CoCoRaHS volunteer stations. Stations
report once a day, mostly in the morning, and some skip days, so this asks
for the last few days and transforms/snow.py takes each station's latest.
"""

import json
from datetime import date, timedelta
from pathlib import Path

from scrapers.nws import get_json   # the shared GET with three tries
from scrapers.osm_parking import trails_bbox

ACIS_URL = "https://data.rcc-acis.org/MultiStnData"
OUTPUT_PATH = Path("data/raw/acis_snow.json")

DAYS = 4            # today and the three days before
MARGIN_DEG = 0.25   # stations a little outside the trails still count


def fetch() -> dict:
    south, west, north, east = trails_bbox()
    start = date.today() - timedelta(days=DAYS - 1)
    query = {
        "bbox": f"{west - MARGIN_DEG:.2f},{south - MARGIN_DEG:.2f},{east + MARGIN_DEG:.2f},{north + MARGIN_DEG:.2f}",
        "elems": [{"name": "snwd"}, {"name": "snow"}],   # depth and new snow, inches
        "sdate": start.isoformat(),
        "edate": date.today().isoformat(),
        "meta": "name,ll",
    }
    payload = get_json(ACIS_URL, {"params": json.dumps(query)})
    return {"sdate": query["sdate"], "stations": payload["data"]}


def main() -> None:
    data = fetch()
    if not data["stations"]:
        raise RuntimeError("ACIS returned no stations around the trails")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(data))
    print(f"Wrote {len(data['stations'])} stations' snow reports to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
