# wpr-trails

Hiking trail conditions and planning tool for Wausau Pilot & Review, covering
Marathon County and its five contiguous neighbors (Lincoln, Langlade, Taylor,
Shawano, Portage).

Summer mode: full planning for hiking — trail geometry, attribute filters,
conditions-aware "best trail today" scoring.

Winter mode (planned): conditions/status for snowshoe and snowmobile, no
routing (per county clubs' guidance against third-party trail routing).

## Status

**Build-side feature-complete; frontend pending.** The pipeline produces:
- 74 trails across the 6-county area
- Per-trail elevation profile, computed difficulty, geometry
- Auto-derived editorial drafts (scenery, parking, exposure, dog policy)
  with provenance, plus human-curated overrides
- Hourly weather conditions and ranked recommendations

The frontend (Vite/React/Leaflet) is the next milestone.

## Architecture

```
scrapers/        Network-bound pulls; one source per file
transforms/      Pure transforms on local data; build the schema
data/raw/        Raw scraper output, cached
data/processed/  Schema-shaped output for the frontend to consume
data/editorial.yaml  Human-curated per-trail metadata (difficulty, mud, etc.)
```

Two cron tiers:

**Weekly** — slow-changing data
```
python -m scrapers.county_boundaries     # one-time
python -m scrapers.osm_trails
python -m scrapers.iata_segments
python -m scrapers.dnr_state_trails
python -m scrapers.nlcd_landcover             # ~10 sec, 85MB land cover grid (run after build_trails)
python -m transforms.build_trails
python -m transforms.enrich_elevation         # ~3 min, samples 10K+ points
python -m transforms.enrich_editorial_auto    # ~10 min, OSM features per trail
python -m scrapers.osm_parking                # every parking lot around the built trails
python -m transforms.enrich_trailheads        # seconds, nearest parking per trail
```

**Hourly** — fast-changing data + scoring
```
python -m scrapers.nws_forecast
python -m scrapers.nws_observations
python -m scrapers.nws_alerts
python -m scrapers.nws_gridpoint               # forecast rain and snow amounts, for the weekend picks
python -m scrapers.nws_area_forecasts          # the forecast for each area the trails fall in
python -m scrapers.acis_snow                   # snow depth and new snow at nearby stations
python -m transforms.build_conditions
python -m transforms.build_scores
python -m transforms.build_weekend       # five picks for the weekend + newsletter block
```

## Data sources

| Source | Purpose | Update cadence |
|--------|---------|----------------|
| Census TIGERweb | 6-county polygon boundaries | One-time |
| OpenStreetMap (Overpass API) | Named hiking-route relations | Weekly |
| Ice Age Trail Alliance ArcGIS (official existing-sections layer) | Authoritative IAT segments | Weekly |
| OpenStreetMap (Overpass API) | Every parking lot around the built trails, for trailheads | Weekly |
| WI DNR ArcGIS REST (State Trail layer) | State recreational trails + activity codes | Weekly |
| Open Topo Data (USGS 3DEP NED10m) | Per-point elevation for profile + gain | Weekly |
| USGS Annual NLCD (MRLC coverage service) | Land cover grid: the share of each trail under trees, for exposure | Weekly (a new edition each year) |
| NWS API (forecast + observations) | Forecast, recent precip from KCWA | Hourly |
| NWS API (alerts) | Active warnings / closure triggers | Hourly |
| NWS API (gridpoint feed) | Forecast rain and snow amounts, for the weekend picks | Hourly |
| NWS API (forecast for each of 49 trail areas; gridpoints looked up weekly by `scrapers/nws_points.py`) | Temperature, wind and chance of rain each trail is scored on | Hourly |
| ACIS (Regional Climate Centers) | Daily snow depth and snowfall at stations around the trails | Hourly (stations report daily) |

## Schema

Trail records use five separated layers:
- `sources` — provenance per source
- `geometry` — single GeoJSON LineString or MultiLineString
- `attributes` — factual fields (length, surface, blaze, counties)
- `editorial` — human-curated (difficulty, mud, exposure, scenery tags)
- `derived` — computed at build (centroid, bbox, drive time)

The scoring algorithm is a transparent weighted sum of six factors with
hard-filter short-circuits. Each factor returns a `(value, note)` tuple so the
UI can explain *why* a trail ranks where it does. See `transforms/score.py`.

**Computed difficulty.** Every trail gets an `attributes.difficulty_estimated`
field derived from length + elevation gain (formula: `sqrt(miles)*2 + gain_ft/500`,
binned into easy/moderate/difficult/strenuous; a trail longer than 10 miles is
rated as a 10-mile outing at its average climb). When `editorial.difficulty` is
present, it overrides the computed estimate — editorial captures terrain nuance
(rocky, technical, well-graded) that mechanical length+gain cannot.

**Daylight estimation.** Uses Naismith's rule: 30 min/mile flat pace + 30 min
per 1000ft of cumulative ascent + 20 min buffer. This correctly distinguishes
a short-steep trail from a long-flat trail of similar mileage.

## Editorial layer: two-file cascade

Trail "feel" attributes (mud susceptibility, exposure, scenery, parking,
dog policy, family-friendliness, seasonality) live in two YAML files:

- **`data/editorial_auto.yaml`** — machine-generated drafts for every trail.
  Built by `transforms/enrich_editorial_auto.py`, which combines:
  - OSM nearby features along trail geometry (scenery, parking)
  - Share of the trail on forest or wooded wetland in the USGS land cover grid (exposure)
  - Managing authority (dog policy default)
  - Trail attributes (family-friendly from difficulty + length)

  Each value carries a `_provenance` block showing where it came from. The
  `validated: false` flag indicates the entry hasn't been human-reviewed.

- **`data/editorial.yaml`** — human-curated overrides. Wins per-field at
  score time. Add an entry here when you want to correct an auto value.

**Known limitations of auto-enrichment** (all overrideable in editorial.yaml):
- Exposure is the share of a trail on forest or wooded wetland in the USGS
  Annual NLCD grid: 70% or more is sheltered, 30% to 70% mixed, less exposed.
  A rail bed or road reads as developed even when trees line it, and a
  wooded ridge still reads as forest. Editorial overrides for those.
- `mud_susceptibility` and `drainage` are derived from USDA SSURGO soil data
  via per-trail line-intersection queries to the Soil Data Access service.
  Trails crossing wetland soils (poorly drained ≥30% of crossed map units)
  flag as `high`; granite/sandy soils as `low`. Hydrologic group → texture
  proxy: A → sandy, B/C → loamy, D → clay.

## Local setup

```
pip install -r requirements.txt
python -m scrapers.county_boundaries
# run the rest of the cron-tier-1 commands once
# run the cron-tier-2 commands once
```

Outputs land in `data/processed/`:
- `trails/{id}.json` — per-trail records, one file each
- `index.json` — lightweight list for the map view
- `lines.json` — every trail's line thinned to about 30 m, so the map can draw all of them at once
- `conditions.json` — current weather + scoring context
- `scores.json` — ranked trails for today, plus filtered-out reasons
- `weekend.json` — five picks for the coming Saturday (or the weekend day still ahead), scored from its forecast
- `weekend.html` — the same picks as an email-safe block for the newsletter:
  https://rowanflynnpilot.github.io/wpr-trails/data/processed/weekend.html

## Data attribution

Trail and basemap data:
- **OpenStreetMap contributors** — hiking routes, parking and landcover polygons,
  via Overpass API. Data made available under
  [ODbL](https://opendatacommons.org/licenses/odbl/). Any frontend or
  published output of this project must credit OpenStreetMap visibly.
- **Wisconsin DNR** — State Trail GIS, via public ArcGIS REST services.
- **Ice Age Trail Alliance and National Park Service** — Ice Age Trail
  segments, from the Alliance's official ArcGIS layer.
- **U.S. Geological Survey 3DEP** — 10m DEM elevation data, sampled via
  [Open Topo Data](https://www.opentopodata.org/). Public domain.
- **NOAA / National Weather Service** — forecast, observations, alerts.
  Public domain.
- **U.S. Census Bureau TIGERweb** — county boundary polygons. Public domain.

This project is a derivative work of OpenStreetMap. Modifications to OSM data
should be contributed back upstream when feasible.

## License

MIT — see [LICENSE](LICENSE).
