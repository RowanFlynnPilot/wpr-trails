"""Pull State Trail segments for the 6-county area from WI DNR ArcGIS REST.

State trails are multi-use recreational corridors (often rail-to-trail conversions).
Each trail's permitted activities are encoded in per-activity Y/N/U flag fields.
"""

import json
import time
from pathlib import Path

import requests

DNR_URL = (
    "https://dnrmaps.wi.gov/arcgis/rest/services/LF_DML/"
    "LF_DNR_REC_OPPS_WTM_Ext/MapServer/1/query"
)
USER_AGENT = "wpr-trails/0.1 (https://github.com/RowanFlynnPilot/wpr-trails)"
# (west, south, east, north) - 11-county bbox.
BBOX = (-91.00, 44.25, -88.00, 46.00)

PARAMS = {
    "geometry": ",".join(str(v) for v in BBOX),
    "geometryType": "esriGeometryEnvelope",
    "inSR": "4326",
    "spatialRel": "esriSpatialRelIntersects",
    "outFields": ",".join([
        "OBJECTID",
        "TRAIL_NAME",
        "TRAIL_SEGMENT_NAME",
        "COUNTY_NAME",
        "GIS_MILES",
        "SURFACE_TYPE",
        "HIKE_WALK",
        "SNOWMOBILE",
        "SNOWSHOE",
        "XC_SKI_GROOMED_CLASSIC",
        "XC_SKI_GROOMED_SKATE",
        "XC_SKI_UNGROOMED",
        "BIKE_OFFROAD",
        "HORSE",
        "ATV_WINTER",
    ]),
    "returnGeometry": "true",
    "outSR": "4326",
    "f": "geojson",
}

OUTPUT_PATH = Path("data/raw/dnr_state_trails.geojson")


MAX_RETRIES = 6
BACKOFF_SEC = 15.0


def fetch() -> dict:
    """GET with retry. WI DNR's ArcGIS endpoint returns transient 500s
    under load. It also answers HTTP 200 with an error body, both for a query
    it can't run (a renamed field, a retired layer) and when one of its
    servers has lost its database: on Dec. 9, 2026 about half the answers to
    this same query were refusals. So an error body is retried too, and the
    last one is reported if it never clears.
    """
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(
                DNR_URL,
                params=PARAMS,
                headers={"User-Agent": USER_AGENT},
                timeout=90,
            )
            if response.status_code in (500, 502, 503, 504):
                last_err = f"HTTP {response.status_code}"
                print(
                    f"  WI DNR returned {response.status_code} on attempt "
                    f"{attempt}/{MAX_RETRIES}; sleeping {BACKOFF_SEC:.0f}s",
                    flush=True,
                )
                time.sleep(BACKOFF_SEC)
                continue
            response.raise_for_status()
            fc = response.json()
            if "error" not in fc:
                return fc
            last_err = f"query refused: {fc['error']}"
            print(
                f"  WI DNR refused the query on attempt {attempt}/{MAX_RETRIES}; "
                f"sleeping {BACKOFF_SEC:.0f}s",
                flush=True,
            )
            time.sleep(BACKOFF_SEC)
        except requests.exceptions.RequestException as exc:
            last_err = str(exc)
            if attempt == MAX_RETRIES:
                break
            print(
                f"  WI DNR request errored on attempt {attempt}/{MAX_RETRIES}: "
                f"{exc}; sleeping {BACKOFF_SEC:.0f}s",
                flush=True,
            )
            time.sleep(BACKOFF_SEC)
    raise RuntimeError(
        f"WI DNR State Trails endpoint failed after {MAX_RETRIES} attempts: {last_err}"
    )


def main() -> None:
    fc = fetch()
    features = fc.get("features", [])
    if not features:
        raise RuntimeError("DNR returned no State Trail features")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(fc, indent=2))
    print(f"Wrote {len(features)} State Trail features to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
