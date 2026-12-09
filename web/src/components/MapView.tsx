import { useEffect, useMemo, useRef } from "react";
import {
  CircleMarker,
  LayersControl,
  MapContainer,
  Polyline,
  TileLayer,
  useMap,
} from "react-leaflet";
import L from "leaflet";
import "leaflet.markercluster";
import type { RankedTrail, Trail, TrailIndexEntry, TrailLines } from "../types/trail";
import { BANDS, UNSCORED, bandFor } from "../lib/conditions";

interface Props {
  trails: TrailIndexEntry[];
  rankedById: Map<string, RankedTrail>;
  lines: TrailLines | null;
  selectedId: string | null;
  selectedTrail: Trail | null;
  favorites: Set<string>;
  /** Fraction along the selected trail under the elevation chart's pointer. */
  hoverFraction: number | null;
  onSelect: (id: string) => void;
}

function colorFor(id: string, rankedById: Map<string, RankedTrail>): string {
  const ranked = rankedById.get(id);
  return ranked ? bandFor(ranked.score).color : UNSCORED;
}

export default function MapView({
  trails,
  rankedById,
  lines,
  selectedId,
  selectedTrail,
  favorites,
  hoverFraction,
  onSelect,
}: Props) {
  return (
    <MapContainer
      center={[44.9, -89.7]}
      zoom={9}
      scrollWheelZoom
      className="h-full w-full"
    >
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="Terrain">
          <TileLayer
            attribution='Terrain: <a href="https://www.usgs.gov/programs/national-geospatial-program/national-map">USGS The National Map</a>'
            url="https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}"
            maxNativeZoom={16}
            maxZoom={18}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Streets">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            maxZoom={18}
          />
        </LayersControl.BaseLayer>
      </LayersControl>
      {lines && (
        <TrailLinesLayer
          trails={trails}
          lines={lines}
          rankedById={rankedById}
          onSelect={onSelect}
        />
      )}
      <ClusteredTrailMarkers
        trails={trails}
        rankedById={rankedById}
        selectedId={selectedId}
        favorites={favorites}
        onSelect={onSelect}
      />
      {selectedTrail && (
        <>
          <TrailPolyline trail={selectedTrail} color={colorFor(selectedTrail.id, rankedById)} />
          <FitToTrail trail={selectedTrail} />
          {hoverFraction !== null && (
            <SpotMarker trail={selectedTrail} fraction={hoverFraction} />
          )}
        </>
      )}
      <Legend />
    </MapContainer>
  );
}

function Legend() {
  return (
    <div className="pointer-events-none absolute bottom-6 right-2 z-[400] hidden rounded-md border border-wpr-rule bg-white/95 px-2.5 py-2 text-xs text-wpr-ink-light shadow-sm sm:block">
      <div className="mb-1 font-semibold uppercase tracking-wide text-[10px] text-wpr-ink-muted">
        Today&rsquo;s score
      </div>
      {[
        [BANDS.good.color, "Good, 80 and up"],
        [BANDS.fair.color, "Fair, 65 to 79"],
        [BANDS.poor.color, "Poor, under 65"],
      ].map(([color, label]) => (
        <div key={label} className="flex items-center gap-1.5">
          <span className="inline-block h-1 w-5 rounded-full" style={{ backgroundColor: color }} />
          {label}
        </div>
      ))}
    </div>
  );
}

/**
 * Every trail's thinned line, colored by today's score. Drawn on one canvas:
 * 346 SVG paths made panning sluggish.
 */
function TrailLinesLayer({
  trails,
  lines,
  rankedById,
  onSelect,
}: {
  trails: TrailIndexEntry[];
  lines: TrailLines;
  rankedById: Map<string, RankedTrail>;
  onSelect: (id: string) => void;
}) {
  const map = useMap();
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    const renderer = L.canvas({ tolerance: 6 });
    const group = L.layerGroup();
    for (const trail of trails) {
      const pieces = lines[trail.id];
      if (!pieces) continue;
      const line = L.polyline(
        pieces.map((piece) => piece.map(([lng, lat]) => [lat, lng] as [number, number])),
        { renderer, color: colorFor(trail.id, rankedById), weight: 3, opacity: 0.9 },
      );
      line.on("click", () => onSelectRef.current(trail.id));
      line.bindTooltip(trail.name, { sticky: true });
      group.addLayer(line);
    }
    group.addTo(map);
    return () => {
      map.removeLayer(group);
    };
  }, [map, trails, lines, rankedById]);

  return null;
}

/**
 * Imperative bridge to leaflet.markercluster. We tried react-leaflet-cluster
 * but its versions either need React 19 or don't propagate react-leaflet v4's
 * context to children, so Markers render nothing. Doing it directly with the
 * vanilla Leaflet plugin avoids both problems.
 */
function ClusteredTrailMarkers({
  trails,
  rankedById,
  selectedId,
  favorites,
  onSelect,
}: {
  trails: TrailIndexEntry[];
  rankedById: Map<string, RankedTrail>;
  selectedId: string | null;
  favorites: Set<string>;
  onSelect: (id: string) => void;
}) {
  const map = useMap();
  // onSelect via ref so it doesn't churn the marker effect when the parent
  // re-renders for unrelated reasons.
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  // Single effect: create cluster group, populate markers, clean up on unmount.
  // Combined deliberately — splitting create vs populate races with effect
  // cleanup, leaving the wrong group on the map.
  useEffect(() => {
    const group = L.markerClusterGroup({
      chunkedLoading: true,
      spiderfyOnMaxZoom: true,
      showCoverageOnHover: false,
      maxClusterRadius: 50,
      disableClusteringAtZoom: 12,
      // The stock green-to-orange bubbles count trails; here color means
      // the score for today, so a count stays ink-colored.
      iconCreateFunction: (cluster) =>
        L.divIcon({
          html: `<div class="trail-cluster">${cluster.getChildCount()}</div>`,
          className: "",
          iconSize: [30, 30],
          iconAnchor: [15, 15],
        }),
    });
    for (const trail of trails) {
      const [lon, lat] = trail.centroid;
      const color = colorFor(trail.id, rankedById);
      const isSelected = trail.id === selectedId;
      const isFav = favorites.has(trail.id);
      const size = isSelected ? 20 : 14;
      const border = isSelected ? 3 : 2;
      const borderColor = isFav ? "#eab308" : "white";
      const html = `<div style="
        width:${size}px;height:${size}px;border-radius:9999px;
        background:${color};border:${border}px solid ${borderColor};
        box-shadow:0 1px 3px rgba(0,0,0,0.45);
      "></div>`;
      const marker = L.marker([lat, lon], {
        icon: L.divIcon({
          html,
          className: "",
          iconSize: [size, size],
          iconAnchor: [size / 2, size / 2],
        }),
        title: trail.name,
      });
      marker.on("click", () => onSelectRef.current(trail.id));
      group.addLayer(marker);
    }
    map.addLayer(group);
    // Force the map to recompute size in case the container started 0x0;
    // without this the cluster plugin can produce no marker DOM in
    // headless / hidden-on-mount scenarios.
    requestAnimationFrame(() => map.invalidateSize());
    return () => {
      map.removeLayer(group);
    };
  }, [map, trails, rankedById, selectedId, favorites]);

  return null;
}

function trailPieces(trail: Trail): [number, number][][] {
  const pieces =
    trail.geometry.type === "LineString"
      ? [trail.geometry.coordinates]
      : trail.geometry.coordinates;
  return pieces.map((line) => line.map(([lng, lat]) => [lat, lng] as [number, number]));
}

function TrailPolyline({ trail, color }: { trail: Trail; color: string }) {
  const lines = trailPieces(trail);
  return (
    <>
      {lines.map((line, i) => (
        <Polyline
          key={`casing-${i}`}
          positions={line}
          pathOptions={{ color: "#ffffff", weight: 9, opacity: 0.95, interactive: false }}
        />
      ))}
      {lines.map((line, i) => (
        <Polyline
          key={i}
          positions={line}
          pathOptions={{ color, weight: 5, opacity: 1, interactive: false }}
        />
      ))}
    </>
  );
}

/** The point a given fraction of the way along the trail, pieces taken in order. */
function SpotMarker({ trail, fraction }: { trail: Trail; fraction: number }) {
  const spot = useMemo(() => {
    const flat: { at: [number, number]; d: number }[] = [];
    let total = 0;
    for (const piece of trailPieces(trail)) {
      piece.forEach((pt, i) => {
        if (i > 0) total += L.latLng(piece[i - 1]).distanceTo(L.latLng(pt));
        flat.push({ at: pt, d: total });
      });
    }
    const target = fraction * total;
    let best = flat[0];
    for (const p of flat) {
      if (Math.abs(p.d - target) < Math.abs(best.d - target)) best = p;
    }
    return best.at;
  }, [trail, fraction]);

  return (
    <CircleMarker
      center={spot}
      radius={7}
      pathOptions={{ color: "#ffffff", weight: 3, fillColor: "#1c1917", fillOpacity: 1, interactive: false }}
    />
  );
}

function FitToTrail({ trail }: { trail: Trail }) {
  const map = useMap();
  useEffect(() => {
    try {
      const [minLng, minLat, maxLng, maxLat] = trail.derived.bbox;
      const bounds = L.latLngBounds([minLat, minLng], [maxLat, maxLng]);
      const isDesktop = typeof window !== "undefined" && window.innerWidth >= 640;
      const opts = isDesktop
        ? { paddingTopLeft: [40, 40] as [number, number], paddingBottomRight: [420, 40] as [number, number] }
        : { paddingTopLeft: [40, 40] as [number, number], paddingBottomRight: [40, Math.min(window.innerHeight * 0.6, 400)] as [number, number] };
      map.flyToBounds(bounds, {
        ...opts,
        duration: 0.6,
        maxZoom: 14,
      });
    } catch (err) {
      console.error("FitToTrail crash:", err, "trail:", trail);
    }
  }, [trail.id, map]);
  return null;
}
