"""Pull every OSM parking lot around the built trails for trailhead snapping.

Used by transforms/enrich_trailheads.py, which matches trails to parking
locally. One request for the whole area replaces one request per trail: on
Dec. 8, 2026 the per-trail version needed 7.5 hours of a busy Overpass and
still failed 20 trails from the end.

The area is the box around every trail in data/processed/trails/, so run it
after build_trails. Trails run past the county lines, so a fixed box around
the counties would miss the parking at their far ends.
"""

import json
from pathlib import Path

from scrapers import overpass

TRAILS_DIR = Path("data/processed/trails")
OUTPUT_PATH = Path("data/raw/osm_parking.json")
MARGIN_DEG = 0.01   # ~1 km, wider than the 500 m trailhead search


def trails_bbox() -> tuple:
    """Return (south, west, north, east) around every built trail, plus the margin."""
    boxes = [
        json.loads(tp.read_text())["derived"]["bbox"]   # (west, south, east, north)
        for tp in TRAILS_DIR.glob("*.json")
    ]
    if not boxes:
        raise FileNotFoundError(f"No trails in {TRAILS_DIR} - run build_trails first")
    return (
        min(b[1] for b in boxes) - MARGIN_DEG,
        min(b[0] for b in boxes) - MARGIN_DEG,
        max(b[3] for b in boxes) + MARGIN_DEG,
        max(b[2] for b in boxes) + MARGIN_DEG,
    )


def fetch() -> dict:
    box = ",".join(f"{v:.4f}" for v in trails_bbox())
    query = f"""
[out:json][timeout:240];
(
  node["amenity"="parking"]({box});
  way["amenity"="parking"]({box});
);
out center;
"""
    return overpass.post(query, timeout=300)


def main() -> None:
    payload = fetch()
    elements = payload.get("elements", [])
    if not elements:
        raise RuntimeError("Overpass returned no parking")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload))
    print(f"Wrote {len(elements)} parking lots to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
