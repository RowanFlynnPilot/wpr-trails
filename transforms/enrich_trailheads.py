"""Snap a trailhead coordinate onto each trail using nearby OSM parking.

Reads every amenity=parking around the built trails from data/raw/osm_parking.json
(scrapers/osm_parking.py) and, for every trail in data/processed/trails/, keeps
the parking within TRAILHEAD_SEARCH_RADIUS_M of the trail line. Picks the
parking closest to any trail endpoint and writes the matching endpoint into
the trail's derived.trailhead_coords (lng, lat), or null when there is none.

Every trail is matched on every run: it costs no requests, and a trail whose
parking lot was added to or removed from OSM picks that up.

Also writes derived.parking_distance_m so reviewers can see how far the
nearest lot actually is.
"""

import json
import math
import time
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.ops import transform

from transforms.build_index import write_index

TRAILS_DIR = Path("data/processed/trails")
INDEX_PATH = Path("data/processed/index.json")
PARKING_PATH = Path("data/raw/osm_parking.json")

# Parking must be within this distance of the trail line. At 500 m a trail
# inside a park missed the park's own lot (Turkey Vulture Trail on Rib
# Mountain, 644 m); 1,000 m found 18 more trailheads on Dec. 12, 2026.
TRAILHEAD_SEARCH_RADIUS_M = 1000
MAX_TRAILHEAD_DISTANCE_M = 1500   # if nearest parking is farther from any trail endpoint
                                  # than this, we don't really have a trailhead — long
                                  # linear trails like Wiouwash have parking miles away
                                  # from any endpoint but countless road-crossing access
                                  # points in between
M_PER_DEG = 111320.0              # meters in a degree of latitude


def _haversine_m(a: tuple, b: tuple) -> float:
    """Distance in meters between two (lng, lat) points."""
    lng1, lat1 = a
    lng2, lat2 = b
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    h = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def trail_endpoints(geom: dict) -> list:
    """Return the (lng, lat) tuples at the start and end of every linestring."""
    if geom["type"] == "LineString":
        coords = geom["coordinates"]
        return [tuple(coords[0]), tuple(coords[-1])]
    if geom["type"] == "MultiLineString":
        out = []
        for line in geom["coordinates"]:
            out.append(tuple(line[0]))
            out.append(tuple(line[-1]))
        return out
    raise ValueError(f"Unexpected geometry type: {geom['type']}")


def load_parking() -> list:
    """Return [(lng, lat), ...] for every parking lot around the trails.

    Ways use their center; nodes use their own coords.
    """
    if not PARKING_PATH.exists():
        raise FileNotFoundError(f"{PARKING_PATH} missing - run scrapers/osm_parking.py first")
    parking = []
    for el in json.loads(PARKING_PATH.read_text())["elements"]:
        if el["type"] == "node":
            parking.append((el["lon"], el["lat"]))
        elif el["type"] == "way" and "center" in el:
            parking.append((el["center"]["lon"], el["center"]["lat"]))
    if not parking:
        raise RuntimeError(f"No parking in {PARKING_PATH}")
    return parking


def parking_near(trail: dict, parking: list) -> list:
    """Return the parking within TRAILHEAD_SEARCH_RADIUS_M of the trail line.

    Distances are measured on a flat grid in meters, scaled at the trail's own
    latitude; over a kilometer the error is about a meter.
    """
    west, south, east, north = trail["derived"]["bbox"]
    kx = M_PER_DEG * math.cos(math.radians((south + north) / 2))
    line = transform(lambda x, y: (x * kx, y * M_PER_DEG), shape(trail["geometry"]))
    pad_y = TRAILHEAD_SEARCH_RADIUS_M / M_PER_DEG
    pad_x = TRAILHEAD_SEARCH_RADIUS_M / kx
    return [
        (lng, lat)
        for lng, lat in parking
        if west - pad_x <= lng <= east + pad_x
        and south - pad_y <= lat <= north + pad_y
        and line.distance(Point(lng * kx, lat * M_PER_DEG)) <= TRAILHEAD_SEARCH_RADIUS_M
    ]


def pick_trailhead(endpoints: list, parking: list) -> tuple:
    """Return (trailhead_coord, distance_m_to_parking) or (None, None) if no parking.

    Picks the (endpoint, parking) pair with minimum haversine distance.
    """
    if not parking:
        return None, None
    best_dist = float("inf")
    best_endpoint = None
    for ep in endpoints:
        for pk in parking:
            d = _haversine_m(ep, pk)
            if d < best_dist:
                best_dist = d
                best_endpoint = ep
    return list(best_endpoint), round(best_dist)


def main() -> None:
    trail_files = sorted(TRAILS_DIR.glob("*.json"))
    if not trail_files:
        raise FileNotFoundError(f"No trails in {TRAILS_DIR} - run build_trails first")

    parking = load_parking()
    print(f"Snapping trailheads for {len(trail_files)} trails")
    started = time.time()
    set_count = 0
    no_parking = 0

    for i, tp in enumerate(trail_files, 1):
        trail = json.loads(tp.read_text())
        coords, dist_m = pick_trailhead(
            trail_endpoints(trail["geometry"]), parking_near(trail, parking)
        )
        label = f"  [{i:3d}/{len(trail_files)}] {trail['name'][:50]:50s}  "
        if coords is None:
            no_parking += 1
            print(f"{label}(no parking within {TRAILHEAD_SEARCH_RADIUS_M}m)")
        elif dist_m > MAX_TRAILHEAD_DISTANCE_M:
            coords = None
            no_parking += 1
            print(
                f"{label}(nearest parking {dist_m}m away — skipping, "
                f"exceeds {MAX_TRAILHEAD_DISTANCE_M}m)"
            )
        else:
            set_count += 1
            print(f"{label}trailhead set, {dist_m}m to parking")

        trail["derived"]["trailhead_coords"] = coords
        if coords is None:
            trail["derived"].pop("parking_distance_m", None)
        else:
            trail["derived"]["parking_distance_m"] = dist_m
        tp.write_text(json.dumps(trail, indent=2))

    print("\nRebuilding index.json with trailhead_coords...")
    write_index(TRAILS_DIR, INDEX_PATH)

    elapsed = time.time() - started
    print(
        f"\nDone in {elapsed:.0f}s: "
        f"{set_count} set, {no_parking} with no parking close enough"
    )


if __name__ == "__main__":
    main()
