"""Build schema-shaped Trail records from raw OSM + DNR sources.

Source precedence: DNR State Trails > IATA Ice Age Trail segments > OSM hiking routes.
OSM relations that duplicate DNR-authoritative trails are dropped.

Outputs one JSON per trail to data/processed/trails/{id}.json
plus a slim index at data/processed/index.json.
"""

import json
import math
import re
from pathlib import Path
from typing import Iterable

from shapely.geometry import LineString, MultiLineString, mapping, shape
from shapely.ops import linemerge, unary_union

from transforms.county_filter import TARGET_COUNTIES, counties_for
from transforms.build_index import write_index

OSM_RAW = Path("data/raw/osm_hiking_routes.json")
IATA_RAW = Path("data/raw/iata_segments.geojson")
DNR_STATE_RAW = Path("data/raw/dnr_state_trails.geojson")
TRAILS_DIR = Path("data/processed/trails")
INDEX_PATH = Path("data/processed/index.json")

WAUSAU_LAT, WAUSAU_LNG = 44.9591, -89.6301
SINUOSITY = 1.3
AVG_SPEED_MPH = 50


# --- helpers ---------------------------------------------------------------

def slugify(name: str) -> str:
    s = re.sub(r"[^\w\s-]", "", name.lower())
    s = re.sub(r"[\s_]+", "-", s).strip("-")
    return s


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def drive_minutes(lng: float, lat: float) -> int:
    miles = haversine_miles(WAUSAU_LAT, WAUSAU_LNG, lat, lng) * SINUOSITY
    return round(miles / AVG_SPEED_MPH * 60)


def length_m(geom) -> float:
    if geom.geom_type == "LineString":
        parts = [list(geom.coords)]
    elif geom.geom_type == "MultiLineString":
        parts = [list(part.coords) for part in geom.geoms]
    else:
        raise ValueError(f"Unexpected geometry type: {geom.geom_type}")

    total = 0.0
    for line in parts:
        for (x1, y1), (x2, y2) in zip(line, line[1:]):
            mid_lat = (y1 + y2) / 2
            dx_m = (x2 - x1) * 111000 * math.cos(math.radians(mid_lat))
            dy_m = (y2 - y1) * 111000
            total += math.hypot(dx_m, dy_m)
    return total


def merge_lines(lines: list):
    """Union + linemerge that handles the single-line case shapely chokes on."""
    unioned = unary_union(lines)
    merged = linemerge(unioned) if unioned.geom_type == "MultiLineString" else unioned
    return walking_order(merged)


MAX_STARTS = 40   # past this many pieces, only the first piece is tried as the start


def walking_order(geom):
    """Put the pieces of a trail in the order, and facing the way, you'd walk them.

    linemerge hands back the pieces it could not join in no useful order: the
    Mountain-Bay State Trail's three came out 83 miles of jumps apart, and an
    elevation chart drawn along them leapt from one end of a trail to the
    other. Each next piece is the one whose end is nearest where the last one
    stopped, turned round if its far end is the near one; every piece is tried
    as the start, either way round, and the chain with the least jumping wins.
    """
    if geom.geom_type != "MultiLineString":
        return geom
    pieces = [list(line.coords) for line in geom.geoms]
    kx = math.cos(math.radians(geom.centroid.y))

    def gap(a, b):
        return math.hypot((a[0] - b[0]) * kx, a[1] - b[1])

    def chain(first: int, turned: bool):
        order = [pieces[first][::-1] if turned else pieces[first]]
        left = [i for i in range(len(pieces)) if i != first]
        jumped = 0.0
        while left:
            here = order[-1][-1]
            dist, i, flip = min(
                (gap(here, pieces[i][-1] if flip else pieces[i][0]), i, flip)
                for i in left for flip in (False, True)
            )
            jumped += dist
            order.append(pieces[i][::-1] if flip else pieces[i])
            left.remove(i)
        return jumped, order

    starts = range(len(pieces)) if len(pieces) <= MAX_STARTS else [0]
    # On a tie the earliest start, unturned, wins: min() keeps the first it sees.
    _, best = min(
        (chain(first, turned) for first in starts for turned in (False, True)),
        key=lambda found: found[0],
    )
    # A chain walked backwards jumps just as little, so which end is the start
    # is ours to choose: the trail faces the way its longest piece was drawn.
    longest = max(pieces, key=lambda piece: LineString(piece).length)
    if longest not in best:
        best = [piece[::-1] for piece in reversed(best)]
    return MultiLineString(best)


def derive_state_trail_activities(feats: list) -> list:
    """Map DNR Y/N/U activity flags to our canonical activities list.

    DNR flags each stretch of a trail on its own (the Tuscobia allows winter
    ATVs in Sawyer County but not in Price), so an activity counts when any
    stretch inside the coverage counties allows it.
    """
    props = {}
    for feat in feats:
        p = feat["properties"]
        if (p.get("COUNTY_NAME") or "").strip().lower() not in TARGET_COUNTIES:
            continue
        for field, value in p.items():
            if value == "Y":
                props[field] = "Y"
    activities = []
    if props.get("HIKE_WALK") == "Y":
        activities.append("hiking")
    if props.get("SNOWSHOE") == "Y":
        activities.append("snowshoe")
    if any(props.get(f) == "Y" for f in
           ("XC_SKI_GROOMED_CLASSIC", "XC_SKI_GROOMED_SKATE", "XC_SKI_UNGROOMED")):
        activities.append("xc_ski")
    if props.get("SNOWMOBILE") == "Y":
        activities.append("snowmobile")
    if props.get("BIKE_OFFROAD") == "Y":
        activities.append("biking")
    if props.get("HORSE") == "Y":
        activities.append("horseback")
    # ATV access on a state trail also permits UTVs by WI 2014 statute
    # (the legal definitions overlap — most trails open to one open to both).
    if props.get("ATV_WINTER") == "Y":
        activities.extend(["atv", "utv"])
    return activities


def is_osm_duplicate(osm_name: str, state_trail_names: set) -> bool:
    """Drop OSM relations that duplicate DNR-authoritative records.

    - Exact (case-insensitive) match against State Trail TRAIL_NAMEs
    - IAT 'Segment' relations duplicate the Alliance's segment layer
    - IAT 'connector' relations are kept (that layer leaves out between-segment gaps)
    """
    n = osm_name.lower()
    if n in {s.lower() for s in state_trail_names}:
        return True
    if ("ice age" in n or n.startswith("iat -") or n.startswith("iat-")) and "segment" in n:
        return True
    return False


# --- DNR State Trail -> Trail (group by TRAIL_NAME) ------------------------

def build_from_dnr_state_trails(fc: dict) -> Iterable[dict]:
    by_trail: dict = {}
    for feat in fc["features"]:
        name = (feat["properties"].get("TRAIL_NAME") or "").strip()
        if not name:
            continue
        by_trail.setdefault(name, []).append(feat)

    for name, feats in by_trail.items():
        lines = [shape(f["geometry"]) for f in feats]
        merged = merge_lines(lines)
        centroid = merged.centroid
        geom_mapping = mapping(merged)

        activities = derive_state_trail_activities(feats)
        if not activities:
            continue  # if no activity is 'Y', this trail isn't relevant to our app

        yield {
            "id": f"state-{slugify(name)}",
            "name": name,
            "activities": activities,
            "sources": {
                "dnr": {
                    "object_ids": [f["properties"]["OBJECTID"] for f in feats],
                    "layer": "state_trail",
                    "last_fetched": "",
                }
            },
            "geometry": geom_mapping,
            "attributes": {
                "length_m": round(length_m(merged), 1),
                "elevation_gain_m": None,
                "elevation_max_m": None,
                "elevation_min_m": None,
                "elevation_profile": None,
                "difficulty_estimated": None,
                "surface": [],   # editorial fills; DNR's SURFACE_TYPE is free text, not our surface terms
                "is_loop": False,  # state trails are linear rail-to-trails
                "osm_network_class": None,
                "blaze_color": None,
                "counties": counties_for(geom_mapping),
                "park": None,
                "managing_authority": "WI DNR",
            },
            "editorial": {},
            "derived": {
                "centroid": [centroid.x, centroid.y],
                "bbox": list(merged.bounds),
                "drive_minutes_from_wausau": drive_minutes(centroid.x, centroid.y),
                "trailhead_coords": None,
            },
        }


# --- IATA segments -> Trail (group by Segment) -----------------------------

def build_from_iata(fc: dict) -> Iterable[dict]:
    by_segment: dict = {}
    for feat in fc["features"]:
        name = (feat["properties"].get("Segment") or "").strip()
        if not name:
            continue
        by_segment.setdefault(name, []).append(feat)

    for name, feats in by_segment.items():
        lines = [shape(f["geometry"]) for f in feats]
        merged = merge_lines(lines)
        centroid = merged.centroid
        geom_mapping = mapping(merged)

        yield {
            "id": f"iat-{slugify(name)}",
            "name": f"Ice Age Trail - {name}",
            "activities": ["hiking", "snowshoe"],
            "sources": {
                "iata": {
                    "object_ids": [f["properties"]["OBJECTID"] for f in feats],
                    "layer": "segments",
                    "last_fetched": "",
                }
            },
            "geometry": geom_mapping,
            "attributes": {
                # The Alliance's published mileage for each piece, to a tenth of a mile
                "length_m": round(
                    sum(f["properties"]["length_mi"] for f in feats) * 1609.344, 1
                ),
                "elevation_gain_m": None,
                "elevation_max_m": None,
                "elevation_min_m": None,
                "elevation_profile": None,
                "difficulty_estimated": None,
                "surface": [],
                "is_loop": False,
                "osm_network_class": "nwn",
                "blaze_color": "yellow",
                "counties": counties_for(geom_mapping),
                "park": None,
                "managing_authority": "IATA / WI DNR",
            },
            "editorial": {},
            "derived": {
                "centroid": [centroid.x, centroid.y],
                "bbox": list(merged.bounds),
                "drive_minutes_from_wausau": drive_minutes(centroid.x, centroid.y),
                "trailhead_coords": None,
            },
        }


# --- OSM relations -> Trail (after dedup against DNR sources) --------------

def build_from_osm(elements: list, state_trail_names: set) -> Iterable[dict]:
    for rel in (e for e in elements if e["type"] == "relation"):
        tags = rel.get("tags", {})
        name = tags.get("name")
        if not name:
            continue
        if is_osm_duplicate(name, state_trail_names):
            continue

        lines = []
        for member in rel.get("members", []):
            if member.get("type") != "way":
                continue
            geom = member.get("geometry") or []
            if len(geom) >= 2:
                lines.append(LineString([(pt["lon"], pt["lat"]) for pt in geom]))
        if not lines:
            continue

        merged = merge_lines(lines)
        centroid = merged.centroid
        geom_mapping = mapping(merged)

        yield {
            "id": f"osm-{slugify(name)}",
            "name": name,
            "activities": ["hiking"],
            "sources": {
                "osm": {"relation_id": rel["id"], "last_fetched": ""}
            },
            "geometry": geom_mapping,
            "attributes": {
                "length_m": round(length_m(merged), 1),
                "elevation_gain_m": None,
                "elevation_max_m": None,
                "elevation_min_m": None,
                "elevation_profile": None,
                "difficulty_estimated": None,
                "surface": [],
                "is_loop": tags.get("roundtrip") == "yes",
                "osm_network_class": tags.get("network"),
                "blaze_color": tags.get("colour") or tags.get("color"),
                "counties": counties_for(geom_mapping),
                "park": None,
                "managing_authority": tags.get("operator") or "Unknown",
            },
            "editorial": {},
            "derived": {
                "centroid": [centroid.x, centroid.y],
                "bbox": list(merged.bounds),
                "drive_minutes_from_wausau": drive_minutes(centroid.x, centroid.y),
                "trailhead_coords": None,
            },
        }


# --- OSM named ways -> Trail -----------------------------------------------
# Catches trails that are mapped in OSM as individual named ways rather than
# as a `route=hiking` relation. Common pattern in county forests (Clark,
# Wood, Northwoods) where local mappers tag the way with a name but never
# bundled it into a route relation.

OSM_NAMED_PATHS_RAW = Path("data/raw/osm_named_paths.json")

# Names ending in any of these strings are road segments tagged
# highway=track, not hiking trails.
ROAD_NAME_SUFFIXES = (
    " road", " rd", " rd.",
    " street", " st", " st.",
    " avenue", " ave", " ave.",
    " boulevard", " blvd",
    " lane", " ln", " ln.",
    " drive", " dr", " dr.",
    " highway", " hwy",
    " court", " ct", " ct.",
    " way",   # avenues-and-ways pattern; "trail" / "loop" still pass
)

# OSM names every track in a national forest and every old rail grade, and
# the named-way pass took them all: 96 of 346 "trails" were numbered forest
# roads (Dec. 12, 2026). A name with any of these in it is a road or a rail
# line, not a trail.
NOT_A_TRAIL_WORDS = (
    "forest road", "forest rd",
    "railroad", "subdivision", "transportation company",
)
NOT_A_TRAIL_ENDINGS = (" line",)   # "Shawano - Crandon Line", a rail line
# "Old County Road B", "Nf Road 2133", "Old Highway 18 alignment": a road by
# its own name, wherever the word falls. "NF-2387" is a national forest road.
ROAD_WORDS = frozenset({"road", "highway"})
ROAD_PREFIXES = ("nf-",)
# Names that say what kind of way it is, not which one.
GENERIC_NAMES = frozenset({"snowmobile trail", "jeep trail", "atv route"})

# From any source: a quarter mile is the least worth listing. OSM has a
# 50-yard "trail" or two.
MIN_TRAIL_LENGTH_M = 400

MIN_WAY_LENGTH_M = 1000  # below this, more likely a sidewalk / connector than a trail

# Ways that share a name are one trail only when they sit near each other.
# "Cliffhanger" is a bike trail in two county forests 160 miles apart; merged,
# it was one pin in between. Long linear trails do break for a few km where
# they follow a road, so the gap allowed is generous.
SAME_TRAIL_GAP_M = 5000


def split_by_place(lines: list) -> list:
    """Group line indexes so that pieces within SAME_TRAIL_GAP_M chain together.

    Returns lists of indexes, the longest group first.
    """
    squash = math.cos(math.radians(45))  # a degree of longitude at this latitude
    flat = [LineString([(x * squash, y) for x, y in line.coords]) for line in lines]
    parent = list(range(len(lines)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            if flat[i].distance(flat[j]) * 111000 <= SAME_TRAIL_GAP_M:
                parent[root(i)] = root(j)

    groups: dict = {}
    for i in range(len(lines)):
        groups.setdefault(root(i), []).append(i)
    return sorted(
        groups.values(),
        key=lambda idxs: -sum(length_m(lines[i]) for i in idxs),
    )


def _looks_like_road(name: str) -> bool:
    """Quick heuristic: name suffixed with a road-class word."""
    n = name.lower().rstrip()
    return any(n.endswith(suf) for suf in ROAD_NAME_SUFFIXES)


def _not_a_trail(name: str) -> bool:
    """A named way that is a forest road, a rail line or only a kind of way."""
    n = name.lower().strip()
    return (
        n in GENERIC_NAMES
        or any(word in n for word in NOT_A_TRAIL_WORDS)
        or any(n.endswith(ending) for ending in NOT_A_TRAIL_ENDINGS)
        or not ROAD_WORDS.isdisjoint(n.split())
        or n.startswith(ROAD_PREFIXES)
    )


def derive_named_way_activities(tags: dict) -> list:
    """Activity list for a single OSM way based on access tags + name patterns.

    Motorized detection (ATV/UTV/snowmobile) comes from BOTH tags and name
    because OSM mappers in central WI often mark vehicle access only in the
    way name (e.g. "Flambeau ATV Trail 101", "Bakerville Snow Rovers
    Snowmobile Trail") rather than via the formal atv= / snowmobile= tags.
    """
    activities = []
    highway = tags.get("highway")
    name_upper = (tags.get("name") or "").upper()

    # Motorized first — these trump the highway=track hiking fallback below.
    is_atv = (
        tags.get("atv") in ("yes", "designated")
        or "ATV TRAIL" in name_upper
        or " ATV " in f" {name_upper} "
    )
    is_snowmobile = (
        tags.get("snowmobile") in ("yes", "designated")
        or "SNOWMOBILE" in name_upper
    )
    is_utv = "UTV" in name_upper  # OSM has no utv tag; name-only signal

    if is_atv:
        # WI 2014 statute: ATV trails legally permit UTVs (and vice versa),
        # so we tag both for filter completeness even when only one side is
        # mentioned.
        activities.extend(["atv", "utv"])
    elif is_utv:
        activities.extend(["utv", "atv"])
    if is_snowmobile:
        activities.append("snowmobile")

    # Non-motorized
    if highway in ("path", "footway") or tags.get("foot") in ("yes", "designated"):
        activities.append("hiking")
    if tags.get("bicycle") in ("yes", "designated"):
        activities.append("biking")
    if tags.get("horse") in ("yes", "designated"):
        activities.append("horseback")
    if tags.get("ski") in ("yes", "designated") or tags.get("piste:type") == "nordic":
        activities.append("xc_ski")

    # Fallback: generic tracks default to hiking ONLY when no motorized
    # indicator was found and foot isn't explicitly excluded. Previously
    # this fired even for ATV-named tracks, which mistakenly surfaced
    # motorized routes in the hiking filter.
    if (
        not activities
        and highway == "track"
        and tags.get("foot") != "no"
    ):
        activities.append("hiking")

    return sorted(set(activities))


def _named_way_groups(by_name: dict) -> Iterable[tuple]:
    """Yield (name, ways, trail_id) for each place a name is used.

    trail_id(name, counties) hands out the id when the caller decides to keep
    the group: the first one kept gets osmway-<name>, a later one with the
    same slug (another place, or a name that differs only in capitals)
    osmway-<name>-<county>, numbered if that is taken too.
    """
    taken: set = set()

    def trail_id(name: str, counties: list) -> str:
        base = f"osmway-{slugify(name)}"
        if base in taken:
            base = f"{base}-{counties[0]}"
        candidate, n = base, 2
        while candidate in taken:
            candidate = f"{base}-{n}"
            n += 1
        taken.add(candidate)
        return candidate

    for name, all_ways in by_name.items():
        lines = [
            LineString([(pt["lon"], pt["lat"]) for pt in w["geometry"]])
            for w in all_ways
        ]
        for idxs in split_by_place(lines):
            yield name, [all_ways[i] for i in idxs], trail_id


def build_from_osm_named_ways(
    elements: list,
    excluded_names: set,
) -> Iterable[dict]:
    """Group ways by name and place, merge geometry, yield trail records.

    The longest group under a name keeps the plain id (osmway-<name>); any
    other place with the same name gets its county added.

    excluded_names: lowercased names already covered by State Trail or OSM
    relation sources, to avoid double-counting popular trails that exist in
    both forms.
    """
    by_name: dict = {}
    for el in elements:
        if el.get("type") != "way":
            continue
        tags = el.get("tags") or {}
        name = tags.get("name")
        if not name:
            continue
        if name.lower() in excluded_names:
            continue
        if _looks_like_road(name) or _not_a_trail(name):
            continue
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        by_name.setdefault(name, []).append(el)

    for name, ways, trail_id in _named_way_groups(by_name):
        lines = [
            LineString([(pt["lon"], pt["lat"]) for pt in w["geometry"]])
            for w in ways
        ]
        merged = merge_lines(lines)
        total_len = length_m(merged)
        if total_len < MIN_WAY_LENGTH_M:
            continue
        centroid = merged.centroid
        geom_mapping = mapping(merged)

        # Sample tags from the first way for activity derivation. Multiple
        # ways with the same name nearly always share access tags.
        sample_tags = ways[0].get("tags") or {}
        activities = derive_named_way_activities(sample_tags)
        if not activities:
            continue
        # A place outside the coverage counties is dropped here, before it
        # can take the plain id from the one inside them.
        counties = counties_for(geom_mapping)
        if not counties:
            continue

        yield {
            "id": trail_id(name, counties),
            "name": name,
            "activities": sorted(set(activities)),
            "sources": {
                "osm": {
                    "way_ids": [w["id"] for w in ways],
                    "kind": "named_way",
                    "last_fetched": "",
                }
            },
            "geometry": geom_mapping,
            "attributes": {
                "length_m": round(total_len, 1),
                "elevation_gain_m": None,
                "elevation_max_m": None,
                "elevation_min_m": None,
                "elevation_profile": None,
                "difficulty_estimated": None,
                "surface": [sample_tags["surface"]] if sample_tags.get("surface") else [],
                "is_loop": False,
                "osm_network_class": sample_tags.get("network"),
                "blaze_color": sample_tags.get("colour") or sample_tags.get("color"),
                "counties": counties,
                "park": None,
                "managing_authority": sample_tags.get("operator") or "Unknown",
            },
            "editorial": {},
            "derived": {
                "centroid": [centroid.x, centroid.y],
                "bbox": list(merged.bounds),
                "drive_minutes_from_wausau": drive_minutes(centroid.x, centroid.y),
                "trailhead_coords": None,
            },
        }


# --- Main -------------------------------------------------------------------

def main() -> None:
    for path in (OSM_RAW, IATA_RAW, DNR_STATE_RAW):
        if not path.exists():
            raise FileNotFoundError(f"{path} missing - run the corresponding scraper")

    osm_data = json.loads(OSM_RAW.read_text())
    iata = json.loads(IATA_RAW.read_text())
    dnr_state = json.loads(DNR_STATE_RAW.read_text())
    named_paths = (
        json.loads(OSM_NAMED_PATHS_RAW.read_text())
        if OSM_NAMED_PATHS_RAW.exists()
        else {"elements": []}
    )

    # State Trail names feed the OSM relation dedup pass
    state_trail_names = {
        f["properties"]["TRAIL_NAME"]
        for f in dnr_state["features"]
        if f["properties"].get("TRAIL_NAME")
    }

    trails: list = []
    trails.extend(build_from_dnr_state_trails(dnr_state))
    trails.extend(build_from_iata(iata))
    trails.extend(build_from_osm(osm_data.get("elements", []), state_trail_names))

    # Named-way pass: exclude anything already represented above by name
    excluded_for_ways = {t["name"].lower() for t in trails}
    # Also exclude IAT prefixed names — every IAT segment way also has the
    # full route name "Ice Age Trail" set, which we don't want a second time
    excluded_for_ways.add("ice age trail")
    trails.extend(
        build_from_osm_named_ways(named_paths.get("elements", []), excluded_for_ways)
    )

    # Drop trails whose geometry doesn't intersect any target county
    trails = [t for t in trails if t["attributes"]["counties"]]
    trails = [t for t in trails if t["attributes"]["length_m"] >= MIN_TRAIL_LENGTH_M]

    TRAILS_DIR.mkdir(parents=True, exist_ok=True)
    # Clear stale records first so renamed/dropped trails don't linger
    for old in TRAILS_DIR.glob("*.json"):
        old.unlink()
    for t in trails:
        (TRAILS_DIR / f"{t['id']}.json").write_text(json.dumps(t, indent=2))

    write_index(TRAILS_DIR, INDEX_PATH)

    # Summary
    by_source = {"state": 0, "iat": 0, "osm": 0, "osmway": 0}
    for t in trails:
        prefix = t["id"].split("-")[0]
        by_source[prefix] = by_source.get(prefix, 0) + 1
    print(f"Built {len(trails)} trails -> {TRAILS_DIR}")
    print(f"  State Trails:        {by_source['state']}")
    print(f"  IAT segments:        {by_source['iat']}")
    print(f"  OSM relations:       {by_source['osm']}")
    print(f"  OSM named ways:      {by_source['osmway']}")


if __name__ == "__main__":
    main()
