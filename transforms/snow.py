"""Snow on the ground, from the station reports scrapers/acis_snow.py fetched.

build_conditions keeps each station's latest depth report; build_scores and
build_weekend give each trail the nearest station's. A station a few miles
off is not the snow in the woods: this is the best public reading, no more.
"""

import math
import re
from datetime import date, timedelta

MAX_AGE_DAYS = 1   # a report from today or yesterday; older ones are dropped


def _inches(value: str) -> float | None:
    """ACIS values: a number, "T" for a trace, "M" for missing, "S" for a day
    folded into a later total, and a number with "A" for that later total
    (several days' worth, still a real amount)."""
    if value in ("M", "S"):
        return None
    if value == "T":
        return 0.0
    return float(value.removesuffix("A"))


def _readable(name: str) -> str:
    """"WAUSAU 7.8 ENE" -> "Wausau 7.8 ENE", "MEDFORD TAYLOR COUNTY AP" -> "Medford Taylor County Airport"."""
    name = re.sub(r" AP$", " Airport", name.title(), flags=re.I)
    # A trailing compass bearing ("7.8 Ene", "3Ese", "1.5-Nw") stays in capitals.
    return re.sub(r"(?<=[\d \-])[nsew]{1,3}$", lambda m: m.group().upper(), name, flags=re.I)


def latest_reports(raw: dict, today: date) -> list:
    """One entry per station with a depth report from today or yesterday: its newest."""
    first = date.fromisoformat(raw["sdate"])
    out = []
    for station in raw["stations"]:
        for offset in reversed(range(len(station["data"]))):
            depth_str, new_str = station["data"][offset]
            depth = _inches(depth_str)
            if depth is None:
                continue
            reported = first + timedelta(days=offset)
            if (today - reported).days > MAX_AGE_DAYS:
                break
            lng, lat = station["meta"]["ll"]
            out.append({
                "name": _readable(station["meta"]["name"]),
                "lng": lng,
                "lat": lat,
                "date": reported.isoformat(),
                "depth_in": depth,
                "new_snow_in": _inches(new_str),
            })
            break
    if not out:
        raise RuntimeError("No station has reported a snow depth since yesterday")
    return out


def nearest(stations: list, lng: float, lat: float) -> dict:
    """The station closest to a point (flat-map distance; fine at this scale)."""
    x_scale = math.cos(math.radians(lat))
    return min(
        stations,
        key=lambda s: ((s["lng"] - lng) * x_scale) ** 2 + (s["lat"] - lat) ** 2,
    )
