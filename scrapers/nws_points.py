"""Work out which forecast areas the trails fall in, and each area's NWS gridpoint.

A forecast for every trail would be 346 requests an hour. Trails are grouped
instead into areas a quarter of a degree across (about 17 miles north to
south, 12 east to west); each area gets one forecast, taken at the middle of
its trails. Run weekly, after the trails are built: the areas change only
when the trail list does.
"""

import json
from pathlib import Path

from scrapers.nws import get_json

TRAILS_DIR = Path("data/processed/trails")
OUTPUT_PATH = Path("data/processed/forecast_areas.json")
AREA_DEG = 0.25


def area_key(lng: float, lat: float) -> str:
    """The forecast area a point falls in."""
    return f"{round(lat / AREA_DEG)},{round(lng / AREA_DEG)}"


def main() -> None:
    members: dict = {}
    for path in sorted(TRAILS_DIR.glob("*.json")):
        lng, lat = json.loads(path.read_text(encoding="utf-8"))["derived"]["centroid"]
        members.setdefault(area_key(lng, lat), []).append((lng, lat))
    if not members:
        raise RuntimeError(f"No trails in {TRAILS_DIR} - run transforms/build_trails.py")

    areas = {}
    for key, points in sorted(members.items()):
        lng = round(sum(p[0] for p in points) / len(points), 4)
        lat = round(sum(p[1] for p in points) / len(points), 4)
        props = get_json(f"https://api.weather.gov/points/{lat},{lng}")["properties"]
        areas[key] = {
            "lat": lat,
            "lng": lng,
            "trails": len(points),
            "office": props["gridId"],
            "grid_x": props["gridX"],
            "grid_y": props["gridY"],
            "place": props["relativeLocation"]["properties"]["city"],
        }
    OUTPUT_PATH.write_text(json.dumps(areas, indent=2) + "\n")
    print(f"Wrote {len(areas)} forecast areas for {sum(a['trails'] for a in areas.values())} trails to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
