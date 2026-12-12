"""Pick five trails for the coming weekend and write the newsletter block.

Runs the same scorer as build_scores, untouched, on the `weekend` block of
conditions.json: Saturday's forecast, a full day of daylight, and the rain
that has fallen or is forecast by then.

Scores tie often, so ties go to the shorter drive from Wausau, as on the
page. A trail picked for any of the last three weekends sits this one out,
so the list is not the same five closest trails every week;
data/weekend_history.json remembers the picks.

A pick is at least a mile long, and no two picks come from one trail system:
trails from OpenStreetMap that run within 300 meters of each other (Rib
Mountain's seven, Levis Mound's 22) count as one place. Ice Age Trail
segments and state trails each stand alone.

The block ends with a sponsor line from data/sponsor.json. Its "newsletter"
slot is null while the placement is open, which prints the "sponsorship
available" line; sell it by filling the slot:
  {"newsletter": {"name": "...", "url": "https://...", "tagline": "..."}}
(tagline optional).

Writes data/processed/weekend.json (for the page) and
data/processed/weekend.html (an email-safe block for the newsletter).
"""

import json
import math
from datetime import date, timedelta
from html import escape
from urllib.parse import quote, urlsplit
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import transform

from transforms.build_scores import (
    EDITORIAL_AUTO_PATH,
    EDITORIAL_PATH,
    TRAILS_DIR,
    load_editorial_for_trail,
    load_yaml,
    trail_area,
)
from transforms.build_conditions import forecast_context
from transforms.score import score_trail
from transforms.snow import nearest

CONDITIONS_PATH = Path("data/processed/conditions.json")
HISTORY_PATH = Path("data/weekend_history.json")
SPONSOR_PATH = Path("data/sponsor.json")
JSON_PATH = Path("data/processed/weekend.json")
HTML_PATH = Path("data/processed/weekend.html")

PICKS = 5
MIN_PICK_LENGTH_M = 1609     # a weekend pick is at least a mile
SYSTEM_GAP_M = 300           # OSM trails this close are one trail system
M_PER_DEG = 111320.0         # meters in a degree of latitude
WEEKS_OUT = 3            # a picked trail sits out this many following weekends
PAGE_URL = "https://rowanflynnpilot.github.io/wpr-trails/"
# Where an open slot sends a prospect: the same address as the page's sponsor strip.
INQUIRY_EMAIL = "rowan.flynn@wausaupilotandreview.com"
INQUIRY_SUBJECT = "Sponsorship inquiry: weekend trail picks"
UTM = "utm_source=wausaupilotandreview&utm_medium=newsletter&utm_campaign=trail-picks"

# The page's bands and colors (web/src/lib/conditions.ts); change both together.
BANDS = ((80, "Good", "#2f7d4f"), (65, "Fair", "#d08b17"), (0, "Poor", "#b3402e"))


def band(score: float) -> tuple:
    return next((label, color) for floor, label, color in BANDS if round(score) >= floor)


def why(result: dict) -> str:
    """The scorer's own notes that say something about the day, in reading order."""
    by = {f["name"]: f for f in result["factors"]}
    notes = [by["mud_risk"]["note"], by["exposure"]["note"]]
    if by["seasonality"]["note"] != "OK time of year":
        notes.append(by["seasonality"]["note"])
    if by["daylight"]["value"] < 1:
        notes.append(by["daylight"]["note"])
    return " · ".join(notes)


def weekend_key(day: str) -> str:
    """The Saturday a weekend day belongs to, so Saturday and Sunday share picks history."""
    d = date.fromisoformat(day)
    return (d - timedelta(days=1) if d.weekday() == 6 else d).isoformat()


def miles(length_m: float) -> str:
    mi = length_m / 1609.34
    return f"{mi:.1f}" if mi < 10 else f"{mi:.0f}"


def sponsor_row(sponsor: dict | None) -> str:
    """The block's last row: who presents the picks, or that the placement is open."""
    label = "font-family:Arial,Helvetica,sans-serif;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;color:#78716c;"
    text = "font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:20px;color:#44403c;"
    if sponsor is None:
        href = f"mailto:{INQUIRY_EMAIL}?subject={quote(INQUIRY_SUBJECT)}"
        body = (
            f'<div style="{label}">Sponsorship available</div>'
            f'<div style="{text}">Put your business in front of local trail users each week. '
            f'<a href="{href}" style="color:#0d7377;font-weight:bold;text-decoration:none;">Reach out &rarr;</a></div>'
        )
    else:
        url = sponsor["url"]
        if urlsplit(url).scheme != "https":
            raise ValueError(f"Sponsor url must start with https://: {url!r}")
        url += ("&" if urlsplit(url).query else "?") + UTM
        tagline = f'<div style="{text}">{escape(sponsor["tagline"])}</div>' if sponsor.get("tagline") else ""
        body = (
            f'<div style="{label}">Presented by</div>'
            f'<a href="{escape(url)}" rel="noopener noreferrer sponsored" style="font-family:Georgia,serif;font-size:17px;font-weight:bold;color:#1c1917;text-decoration:none;">{escape(sponsor["name"])}</a>'
            f'{tagline}'
        )
    return f"""
  <tr>
    <td colspan="2" style="padding:12px 0 0 0;">
      <div style="padding:10px 12px;background:#f5f0e8;border-top:3px solid #0d7377;">{body}</div>
    </td>
  </tr>"""


def snow_sentence(conditions: dict) -> str:
    """What is on the ground in Wausau and what is forecast before the weekend."""
    depth = conditions["snow"]["wausau"]["depth_in"]
    due = conditions["weekend"]["forecast_snow_in"]
    ground = f"About {depth:.0f} in. of snow on the ground" if depth >= 1 else "No snow on the ground"
    more = f", with about {due:.0f} in. more forecast by {conditions['weekend']['day']}" if due >= 1 else ""
    return f"{ground} in Wausau{more}."


def render_html(conditions: dict, picks: list, sponsor: dict | None) -> str:
    weekend = conditions["weekend"]
    period = weekend["period"]
    rows = "".join(
        f"""
  <tr>
    <td width="52" valign="top" style="padding:12px 0;border-top:1px solid #d6d0c4;">
      <div style="width:40px;height:40px;line-height:40px;border-radius:20px;background:{p['band_color']};color:#ffffff;font-family:Georgia,serif;font-size:16px;font-weight:bold;text-align:center;">{round(p['score'])}</div>
    </td>
    <td valign="top" style="padding:12px 0;border-top:1px solid #d6d0c4;font-family:Arial,Helvetica,sans-serif;">
      <a href="{PAGE_URL}?trail={escape(p['trail_id'])}" style="color:#1c1917;font-size:16px;font-weight:bold;text-decoration:none;">{escape(p['name'])}</a>
      <div style="color:#44403c;font-size:13px;line-height:18px;">{miles(p['length_m'])} miles &middot; {p['drive_minutes_from_wausau']} minutes from Wausau</div>
      <div style="color:#78716c;font-size:13px;line-height:18px;">{escape(p['why'])}</div>
    </td>
  </tr>"""
        for p in picks
    )
    return f"""<!-- Weekend trail picks, Wausau Pilot & Review. Rewritten hourly; paste as an HTML block. -->
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;background:#ffffff;">
  <tr>
    <td colspan="2" style="padding:0 0 10px 0;border-top:4px solid #0d7377;">
      <div style="padding-top:10px;font-family:Georgia,serif;font-size:22px;font-weight:bold;color:#1c1917;">Trail picks for {escape(weekend['day'])}</div>
      <div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:20px;color:#44403c;">{escape(period['short_forecast'])}, {period['temp_f']}&deg; in Wausau, wind to {period['wind_mph_high']:.0f} mph. {snow_sentence(conditions)} Scored out of 100 from the forecast.</div>
    </td>
  </tr>{rows}
  <tr>
    <td colspan="2" style="padding:12px 0 0 0;border-top:1px solid #d6d0c4;font-family:Arial,Helvetica,sans-serif;font-size:14px;">
      <a href="{PAGE_URL}" style="color:#0d7377;font-weight:bold;text-decoration:none;">See today&rsquo;s conditions on every trail &rarr;</a>
    </td>
  </tr>{sponsor_row(sponsor)}
</table>
"""


def trail_systems(trails: list) -> dict:
    """Map each trail id to its trail system: a group of trails in one place.

    Trails from OpenStreetMap (ids osm-, osmway-) whose lines come within
    SYSTEM_GAP_M of each other are one system, linked in chains. Ice Age
    Trail segments and state trails are each their own: a state trail runs
    for miles past every park it touches and would tie them all together.
    """
    # One scale for every trail, so distances between them are in meters:
    # a degree of longitude at the middle latitude of the whole list.
    mid_lat = sum(t["derived"]["centroid"][1] for t in trails) / len(trails)
    kx = M_PER_DEG * math.cos(math.radians(mid_lat))
    lines = {
        trail["id"]: transform(lambda x, y, z=None: (x * kx, y * M_PER_DEG), shape(trail["geometry"]))
        for trail in trails
    }
    system = {trail_id: trail_id for trail_id in lines}

    def root(trail_id: str) -> str:
        while system[trail_id] != trail_id:
            trail_id = system[trail_id]
        return trail_id

    grouped = sorted(trail_id for trail_id in lines if trail_id.startswith("osm"))
    for i, a in enumerate(grouped):
        for b in grouped[i + 1:]:
            if root(a) != root(b) and lines[a].distance(lines[b]) <= SYSTEM_GAP_M:
                system[root(b)] = root(a)
    return {trail_id: root(trail_id) for trail_id in lines}


def main() -> None:
    conditions = json.loads(CONDITIONS_PATH.read_text())
    weekend = conditions["weekend"]
    editorial = load_yaml(EDITORIAL_PATH)
    editorial_auto = load_yaml(EDITORIAL_AUTO_PATH)

    history = json.loads(HISTORY_PATH.read_text()) if HISTORY_PATH.exists() else {}
    key = weekend_key(weekend["date"])
    earlier = sorted(k for k in history if k < key)[-WEEKS_OUT:]
    sitting_out = {trail_id for k in earlier for trail_id in history[k]}

    scored = []
    for tp in sorted(TRAILS_DIR.glob("*.json")):
        trail = json.loads(tp.read_text())
        trail["editorial"] = load_editorial_for_trail(trail["id"], editorial, editorial_auto)
        # The trail's own snow today plus what is forecast before the weekend.
        station = nearest(conditions["snow"]["stations"], *trail["derived"]["centroid"])
        ctx = {
            **weekend["scoring_context"],
            # The weekend day's forecast where the trail is.
            **forecast_context(trail_area(trail, conditions)["weekend"]),
            "snow_depth_in": round(station["depth_in"] + weekend["forecast_snow_in"], 1),
        }
        result = score_trail(trail, {"scoring_context": ctx, "fetched_at": weekend["as_of"]}, {})
        if result["hard_filters_failed"] or trail["id"] in sitting_out:
            continue
        scored.append((trail, result))
    if len(scored) < PICKS:
        raise RuntimeError(f"Only {len(scored)} trails could be scored for the weekend")

    scored.sort(key=lambda tr: (
        -round(tr[1]["score"]),
        tr[0]["derived"]["drive_minutes_from_wausau"],
        tr[0]["name"],
    ))
    systems = trail_systems([trail for trail, _ in scored])
    picks = []
    picked_systems = set()
    for trail, result in scored:
        if len(picks) == PICKS:
            break
        if trail["attributes"]["length_m"] < MIN_PICK_LENGTH_M:
            continue
        if systems[trail["id"]] in picked_systems:
            continue
        picked_systems.add(systems[trail["id"]])
        label, color = band(result["score"])
        picks.append({
            "trail_id": trail["id"],
            "name": trail["name"],
            "score": result["score"],
            "band": label,
            "band_color": color,
            "length_m": trail["attributes"]["length_m"],
            "drive_minutes_from_wausau": trail["derived"]["drive_minutes_from_wausau"],
            "why": why(result),
        })

    if len(picks) < PICKS:
        raise RuntimeError(f"Only {len(picks)} weekend picks a mile long in separate trail systems")

    history[key] = [p["trail_id"] for p in picks]
    # This weekend plus the three before it are all the rule ever reads.
    history = {k: history[k] for k in sorted(history)[-(WEEKS_OUT + 1):]}
    HISTORY_PATH.write_text(json.dumps(history, indent=2))

    JSON_PATH.write_text(json.dumps({
        "computed_at": conditions["fetched_at"],
        "day": weekend["day"],
        "date": weekend["date"],
        "forecast": weekend["period"],
        "forecast_precip_in": weekend["forecast_precip_in"],
        "forecast_snow_in": weekend["forecast_snow_in"],
        "snow_note": snow_sentence(conditions),
        "rain_forecast_through": weekend["rain_forecast_through"],
        "picks": picks,
    }, indent=2))
    # Pasted into an email, the block has no charset of its own: keep it ASCII,
    # with anything else as a numbered entity.
    sponsor = json.loads(SPONSOR_PATH.read_text(encoding="utf-8"))["newsletter"]
    html = render_html(conditions, picks, sponsor).encode("ascii", "xmlcharrefreplace").decode("ascii")
    HTML_PATH.write_text(html, encoding="ascii")

    print(f"Weekend picks for {weekend['day']} {weekend['date']} "
          f"({len(sitting_out)} trails sitting out):")
    for p in picks:
        print(f"  {round(p['score'])}  {p['name']}")


if __name__ == "__main__":
    main()
