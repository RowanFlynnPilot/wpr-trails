"""Fetch the USGS Annual National Land Cover Database for the trail area.

One request to the MRLC coverage service returns a grid over every built
trail, each square about 30 meters across and holding a land cover class
(forest, crops, developed and so on). transforms/land_cover.py reads it to
say how much of a trail runs under trees. Public domain; no account needed.

The service's newer request form (WCS 2.0.1) fails with a server error, so
this uses 1.0.0, the version https://www.mrlc.gov/data-services-page names.
"""

import json
import math
from pathlib import Path

import requests

from scrapers.nws import USER_AGENT
from scrapers.osm_parking import trails_bbox

WCS_URL = "https://www.mrlc.gov/geoserver/mrlc_Land-Cover_conus_year_data/wcs"
COVERAGE = "Land-Cover_conus_year_data"
YEAR = 2024                       # newest edition as of Dec. 2026; one is added each year
PIXEL_M = 38.10677761878473       # the layer's own pixel, in Web Mercator meters
EARTH_RADIUS_M = 6378137.0

GRID_PATH = Path("data/raw/nlcd_landcover.tif")
FRAME_PATH = Path("data/raw/nlcd_landcover.json")


def mercator(lng: float, lat: float) -> tuple:
    """Web Mercator (EPSG:3857) meters, the grid's coordinates."""
    x = math.radians(lng) * EARTH_RADIUS_M
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * EARTH_RADIUS_M
    return x, y


def main() -> None:
    south, west, north, east = trails_bbox()
    x0, y0 = mercator(west, south)
    x1, y1 = mercator(east, north)
    width = round((x1 - x0) / PIXEL_M)
    height = round((y1 - y0) / PIXEL_M)
    response = requests.get(
        WCS_URL,
        params={
            "service": "WCS",
            "version": "1.0.0",
            "request": "GetCoverage",
            "coverage": COVERAGE,
            "crs": "EPSG:3857",
            "bbox": f"{x0},{y0},{x1},{y1}",
            "width": width,
            "height": height,
            "format": "GeoTIFF",
            "time": f"{YEAR}-01-01T00:00:00.000Z",
        },
        headers={"User-Agent": USER_AGENT},
        timeout=600,
    )
    response.raise_for_status()
    # The service answers errors with status 200 and an XML body.
    if "tiff" not in response.headers.get("content-type", ""):
        raise RuntimeError(f"MRLC land cover request failed: {response.text[:400]}")

    GRID_PATH.parent.mkdir(parents=True, exist_ok=True)
    GRID_PATH.write_bytes(response.content)
    # Where the grid sits, so a point can be turned into a row and column.
    FRAME_PATH.write_text(json.dumps({
        "year": YEAR,
        "x_min": x0,
        "y_max": y1,
        "pixel_x": (x1 - x0) / width,
        "pixel_y": (y1 - y0) / height,
        "width": width,
        "height": height,
    }, indent=2))
    print(f"Wrote {YEAR} land cover, {width} x {height} squares "
          f"({len(response.content) / 1024 / 1024:.0f}MB) to {GRID_PATH}")


if __name__ == "__main__":
    main()
