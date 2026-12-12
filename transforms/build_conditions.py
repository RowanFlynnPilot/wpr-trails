"""Merge raw NWS forecast + observations into a single conditions record.

Output includes a `scoring_context` block shaped to feed transforms/score.py directly,
and a `weekend` block with the same shape for the coming Saturday (or the
weekend day still ahead), which transforms/build_weekend.py scores.
"""

import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from transforms.snow import latest_reports, nearest

NWS_FORECAST = Path("data/raw/nws_forecast.json")
NWS_OBSERVATIONS = Path("data/raw/nws_observations.json")
NWS_GRIDPOINT = Path("data/raw/nws_gridpoint.json")
NWS_AREA_FORECASTS = Path("data/raw/nws_area_forecasts.json")
FORECAST_AREAS = Path("data/processed/forecast_areas.json")
ACIS_SNOW = Path("data/raw/acis_snow.json")
OUTPUT_PATH = Path("data/processed/conditions.json")

WAUSAU_LAT, WAUSAU_LNG = 44.9591, -89.6301
MM_PER_INCH = 25.4


def parse_wind_mph(wind_str: str) -> tuple:
    """Parse '6 to 10 mph' or '12 mph' into (low, high). Throws on malformed input."""
    nums = re.findall(r"\d+", wind_str or "")
    if not nums:
        raise ValueError(f"Cannot parse wind string: {wind_str!r}")
    if len(nums) == 1:
        v = float(nums[0])
        return (v, v)
    return (float(nums[0]), float(nums[1]))


def normalize_periods(raw_periods: list) -> list:
    """NWS forecast periods in the shape the rest of the pipeline reads."""
    periods = []
    for p in raw_periods:
        wind_low, wind_high = parse_wind_mph(p.get("windSpeed"))
        periods.append({
            "name": p["name"],
            "start_time": p["startTime"],
            "end_time": p["endTime"],
            "is_daytime": p["isDaytime"],
            "temp_f": p["temperature"],
            "wind_mph_low": wind_low,
            "wind_mph_high": wind_high,
            "precip_chance": (p.get("probabilityOfPrecipitation") or {}).get("value") or 0,
            "short_forecast": p["shortForecast"],
        })
    return periods


def today_period(periods: list) -> dict:
    """The daytime period among the next four, or the current one after dark."""
    return next((p for p in periods[:4] if p["is_daytime"]), periods[0])


def weekend_period(periods: list) -> dict:
    """The next weekend day that still has a daytime forecast.

    Monday through Saturday morning that is Saturday; from Saturday evening
    it is Sunday; from Sunday evening it is the Saturday after.
    """
    return next(
        p for p in periods
        if p["is_daytime"] and datetime.fromisoformat(p["start_time"]).weekday() >= 5
    )


def forecast_context(period: dict) -> dict:
    """The scorer's forecast inputs, from one forecast period."""
    return {
        "forecast_temp_f": period["temp_f"],
        "forecast_wind_mph": period["wind_mph_high"],
        "forecast_precip_chance": period["precip_chance"],
    }


def sum_precip_inches(observations: list, hours_back: int, now: datetime) -> float:
    cutoff = now - timedelta(hours=hours_back)
    total_mm = 0.0
    for obs in observations:
        props = obs["properties"]
        ts = datetime.fromisoformat(props["timestamp"].replace("Z", "+00:00"))
        if ts < cutoff:
            continue
        mm = (props.get("precipitationLastHour") or {}).get("value")
        if mm is not None:
            total_mm += mm
    return round(total_mm / MM_PER_INCH, 2)


def half_day_degrees(day_of_year: int) -> float:
    """Degrees the sun travels between solar noon and sunset at Wausau."""
    decl_rad = math.radians(23.45 * math.sin(math.radians(360 / 365 * (day_of_year - 81))))
    lat_rad = math.radians(WAUSAU_LAT)
    cos_h = -math.tan(lat_rad) * math.tan(decl_rad)
    return math.degrees(math.acos(cos_h))


def daylight_remaining_minutes(now: datetime) -> int:
    """Approximate sunset for Wausau lat/lng using simple solar ephemeris.

    Good enough for filtering "is there time for this hike" - within a few minutes.
    """
    # Work in Wausau's solar time, where the sun is highest at 12:00, so the
    # day in question is Wausau's own. On the UTC date, 6 p.m. Central is
    # already tomorrow, and the evening counted tomorrow's sunset as still ahead.
    solar_now = now.astimezone(timezone.utc) + timedelta(hours=WAUSAU_LNG / 15)
    h_deg = half_day_degrees(solar_now.timetuple().tm_yday)
    solar_midnight = solar_now.replace(hour=0, minute=0, second=0, microsecond=0)
    sunset = solar_midnight + timedelta(hours=12 + h_deg / 15)
    remaining = (sunset - solar_now).total_seconds() / 60
    return max(0, int(remaining))


def forecast_precip_inches(
    gridpoint: dict, start: datetime, end: datetime, field: str = "quantitativePrecipitation"
) -> tuple:
    """Rain (or, with field="snowfallAmount", snow) the gridpoint feed
    forecasts between start and end, in inches.

    Each block covers a few hours; a block that straddles an edge counts in
    proportion. Returns (inches, when the feed's coverage ends): the feed
    reaches about three and a half days ahead, so early in the week it stops
    short of Saturday and the total is what is known so far.
    """
    total_mm = 0.0
    covered_to = start
    for block in gridpoint["properties"][field]["values"]:
        begins_str, length = block["validTime"].split("/")
        begins = datetime.fromisoformat(begins_str)
        m = re.fullmatch(r"P(?:(\d+)D)?(?:T(\d+)H)?", length)
        if not m:
            raise ValueError(f"Cannot parse rainfall block length: {length!r}")
        ends = begins + timedelta(days=int(m.group(1) or 0), hours=int(m.group(2) or 0))
        overlap = (min(ends, end) - max(begins, start)).total_seconds()
        if overlap > 0:
            total_mm += (block["value"] or 0) * overlap / (ends - begins).total_seconds()
        covered_to = max(covered_to, min(ends, end))
    return round(total_mm / MM_PER_INCH, 2), covered_to


def weekend_block(
    periods: list, observations: list, gridpoint: dict, now: datetime, snow_depth_in: float
) -> dict:
    """Conditions for the next weekend day that still has a daytime forecast."""
    period = weekend_period(periods)
    starts = datetime.fromisoformat(period["start_time"])
    # Midday on the day itself: the moment the rain totals are measured back from.
    midday = starts.replace(hour=12, minute=0, second=0, microsecond=0)
    reference = max(midday, now)

    def precip(hours_back: int) -> float:
        window_start = reference - timedelta(hours=hours_back)
        fallen = sum_precip_inches(observations, 0, window_start)
        due, _ = forecast_precip_inches(gridpoint, max(now, window_start), reference)
        return round(fallen + due, 2)

    due_by_then, covered_to = forecast_precip_inches(gridpoint, now, reference)
    snow_due, _ = forecast_precip_inches(gridpoint, now, reference, "snowfallAmount")
    return {
        "day": starts.strftime("%A"),
        "date": starts.date().isoformat(),
        "period": period,
        "forecast_precip_in": due_by_then,
        "forecast_snow_in": snow_due,
        "rain_forecast_through": covered_to.isoformat(),
        "as_of": reference.isoformat(),
        # Same shape as the hourly scoring_context, for the same scorer.
        "scoring_context": {
            "recent_precip_in_24h": precip(24),
            "recent_precip_in_72h": precip(72),
            **forecast_context(period),
            # A whole day to work with: sunrise to sunset.
            "daylight_remaining_minutes": int(2 * half_day_degrees(starts.timetuple().tm_yday) / 15 * 60),
            # Today's depth plus the snow forecast by then. Melt is not
            # modeled, so a thaw before the weekend makes this too high.
            "snow_depth_in": round(snow_depth_in + snow_due, 1),
            "active_closure_ids": [],
        },
    }


def main() -> None:
    if not NWS_FORECAST.exists():
        raise FileNotFoundError(f"{NWS_FORECAST} missing - run scrapers/nws_forecast.py")
    if not NWS_OBSERVATIONS.exists():
        raise FileNotFoundError(f"{NWS_OBSERVATIONS} missing - run scrapers/nws_observations.py")

    if not NWS_GRIDPOINT.exists():
        raise FileNotFoundError(f"{NWS_GRIDPOINT} missing - run scrapers/nws_gridpoint.py")

    if not NWS_AREA_FORECASTS.exists():
        raise FileNotFoundError(f"{NWS_AREA_FORECASTS} missing - run scrapers/nws_area_forecasts.py")

    if not ACIS_SNOW.exists():
        raise FileNotFoundError(f"{ACIS_SNOW} missing - run scrapers/acis_snow.py")

    forecast = json.loads(NWS_FORECAST.read_text())
    gridpoint = json.loads(NWS_GRIDPOINT.read_text())
    obs_data = json.loads(NWS_OBSERVATIONS.read_text())
    observations = obs_data["features"]
    now = datetime.now(timezone.utc)
    # Stations date their reports by the local day; Wausau's solar day is close enough.
    local_today = (now + timedelta(hours=WAUSAU_LNG / 15)).date()
    stations = latest_reports(json.loads(ACIS_SNOW.read_text()), local_today)
    wausau_snow = nearest(stations, WAUSAU_LNG, WAUSAU_LAT)

    all_periods = normalize_periods(forecast["properties"]["periods"])
    periods_out = all_periods[:4]
    daytime = today_period(all_periods)

    # Each forecast area's own periods for today and the weekend day, which
    # build_scores and build_weekend score that area's trails on.
    area_places = json.loads(FORECAST_AREAS.read_text())
    areas = {}
    for key, raw_periods in json.loads(NWS_AREA_FORECASTS.read_text()).items():
        area_periods = normalize_periods(raw_periods)
        areas[key] = {
            "place": area_places[key]["place"],
            "today": today_period(area_periods),
            "weekend": weekend_period(area_periods),
        }
    precip_24h = sum_precip_inches(observations, 24, now)
    precip_72h = sum_precip_inches(observations, 72, now)

    output = {
        "fetched_at": now.isoformat(),
        "location": {
            "name": "Wausau, WI",
            "lat": WAUSAU_LAT,
            "lng": WAUSAU_LNG,
            "nws_office": "GRB",
            "nws_grid": [25, 50],
            "observation_station": "KCWA",
        },
        "precipitation": {
            "last_24h_in": precip_24h,
            "last_72h_in": precip_72h,
        },
        "forecast": {
            "periods": periods_out,
            # Keyed as scrapers/nws_points.py area_key() names them.
            "areas": areas,
        },
        # Each station's latest snow report; "wausau" is the one nearest town.
        "snow": {"wausau": wausau_snow, "stations": stations},
        # Pre-shaped for transforms/score.py - one place to change if scoring inputs change.
        "scoring_context": {
            "recent_precip_in_24h": precip_24h,
            "recent_precip_in_72h": precip_72h,
            # Wausau's; build_scores gives each trail its own area's.
            **forecast_context(daytime),
            "daylight_remaining_minutes": daylight_remaining_minutes(now),
            # Wausau's; build_scores gives each trail its own nearest station's.
            "snow_depth_in": wausau_snow["depth_in"],
            "active_closure_ids": [],
        },
        "weekend": weekend_block(all_periods, observations, gridpoint, now, wausau_snow["depth_in"]),
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(output, indent=2))
    print(f"Wrote conditions to {OUTPUT_PATH}")
    print(f"  Precip 24h: {precip_24h}\"")
    print(f"  Precip 72h: {precip_72h}\"")
    print(f"  Today: {daytime['name']} {daytime['temp_f']}F, "
          f"wind {daytime['wind_mph_high']}mph, {daytime['precip_chance']}% precip - "
          f"{daytime['short_forecast']}")
    temps = sorted(a["today"]["temp_f"] for a in areas.values())
    print(f"  Forecast areas: {len(areas)}, {temps[0]}F to {temps[-1]}F")
    print(f"  Daylight remaining: {output['scoring_context']['daylight_remaining_minutes']}min")
    print(f"  Snow on the ground: {wausau_snow['depth_in']}\" at {wausau_snow['name']} "
          f"({wausau_snow['date']}), {len(stations)} stations reporting")
    wk = output["weekend"]
    print(f"  Weekend: {wk['day']} {wk['date']} {wk['period']['temp_f']}F, "
          f"{wk['forecast_precip_in']}\" of rain and {wk['forecast_snow_in']}\" of snow forecast before then")


if __name__ == "__main__":
    main()
