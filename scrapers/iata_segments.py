"""Pull Ice Age Trail segments for the coverage area from the Ice Age Trail Alliance.

The Alliance and the National Park Service publish the trail's existing
sections as an official ArcGIS layer, one row per piece of a named segment.
WI DNR's own Ice Age Trail layer was the source until fall 2026, when the
DNR replaced it with a single unnamed statewide line.
"""

import json
import time
from pathlib import Path

import requests

IATA_URL = (
    "https://services.arcgis.com/EeCmkqXss9GYEKIZ/arcgis/rest/services/"
    "IAT_Segments1/FeatureServer/0/query"
)
USER_AGENT = "wpr-trails/0.1 (https://github.com/RowanFlynnPilot/wpr-trails)"

# (west, south, east, north) - ArcGIS envelope order in EPSG:4326.
# 11-county bbox; see scrapers/county_boundaries.py for the full list.
BBOX = (-91.00, 44.25, -88.00, 46.00)

PARAMS = {
    "geometry": ",".join(str(v) for v in BBOX),
    "geometryType": "esriGeometryEnvelope",
    "inSR": "4326",
    "spatialRel": "esriSpatialRelIntersects",
    "outFields": "OBJECTID,Segment,length_mi",
    "returnGeometry": "true",
    "outSR": "4326",
    "f": "geojson",
}

OUTPUT_PATH = Path("data/raw/iata_segments.geojson")

MAX_RETRIES = 4
BACKOFF_SEC = 15.0


def fetch() -> dict:
    """GET with retry on server errors and dropped connections."""
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(
                IATA_URL,
                params=PARAMS,
                headers={"User-Agent": USER_AGENT},
                timeout=90,
            )
            if response.status_code in (500, 502, 503, 504):
                last_err = f"HTTP {response.status_code}"
            else:
                response.raise_for_status()
                return response.json()
        except requests.exceptions.RequestException as exc:
            last_err = str(exc)
        if attempt < MAX_RETRIES:
            print(
                f"  IATA request failed on attempt {attempt}/{MAX_RETRIES}: "
                f"{last_err}; sleeping {BACKOFF_SEC:.0f}s",
                flush=True,
            )
            time.sleep(BACKOFF_SEC)
    raise RuntimeError(
        f"IATA segments endpoint failed after {MAX_RETRIES} attempts: {last_err}"
    )


def main() -> None:
    fc = fetch()
    if "error" in fc:
        raise RuntimeError(f"IATA segments query was refused: {fc['error']}")
    features = fc.get("features", [])
    if not features:
        raise RuntimeError("IATA returned no segments - bbox or service issue")
    # The service returns at most 1,000 rows a request; the area has about 40.
    if fc.get("exceededTransferLimit") or fc.get("properties", {}).get("exceededTransferLimit"):
        raise RuntimeError("IATA returned a partial page - the scraper needs paging")
    if not any((f["properties"].get("Segment") or "").strip() for f in features):
        raise RuntimeError("IATA segments have no names - the layer's fields changed")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(fc, indent=2))
    print(f"Wrote {len(features)} IAT segment features to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
