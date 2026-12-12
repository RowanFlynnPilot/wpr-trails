import { useEffect, useRef, useState } from "react";
import type { RankedTrail, Trail } from "../types/trail";
import { bandFor, readinessLine, reportLinks, snowSeason, whyLine } from "../lib/conditions";
import ElevationChart from "./ElevationChart";

type TrailState =
  | { status: "idle" }
  | { status: "loading"; id: string }
  | { status: "ready"; trail: Trail }
  | { status: "error"; id: string; message: string };

interface Props {
  trailId: string;
  trailState: TrailState;
  ranked: RankedTrail | undefined;
  onClose: () => void;
  isFavorite: boolean;
  onToggleFavorite: () => void;
  /** Fraction along the trail under the elevation chart's pointer. */
  onChartHover: (fraction: number | null) => void;
  /** True when the scorer had no daylight left to work with. */
  sunDown: boolean;
}

const FACTOR_LABELS: Record<string, string> = {
  mud_risk: "Mud risk",
  daylight: "Daylight",
  exposure: "Exposure",
  seasonality: "Seasonality",
  scenery_match: "Scenery match",
  freshness: "Freshness",
};

export default function DetailPanel({
  trailId,
  trailState,
  ranked,
  onClose,
  isFavorite,
  onToggleFavorite,
  onChartHover,
  sunDown,
}: Props) {
  const [isMobile, setIsMobile] = useState(
    typeof window !== "undefined" && window.matchMedia("(max-width: 639px)").matches,
  );
  const [sheetHeight, setSheetHeight] = useState<number | null>(null);
  const dragging = useRef(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const mq = window.matchMedia("(max-width: 639px)");
    const update = () => setIsMobile(mq.matches);
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isMobile) return;
    dragging.current = true;
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging.current) return;
    const vh = window.innerHeight;
    const next = Math.max(vh * 0.25, Math.min(vh * 0.9, vh - e.clientY));
    setSheetHeight(next);
  };
  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging.current) return;
    dragging.current = false;
    e.currentTarget.releasePointerCapture(e.pointerId);
  };

  // On mobile: inline height overrides max-h. On desktop: ignore inline.
  const inlineStyle: React.CSSProperties =
    isMobile && sheetHeight !== null ? { height: `${sheetHeight}px`, maxHeight: "90vh" } : {};

  return (
    <aside
      style={inlineStyle}
      className={
        "absolute z-[1000] flex flex-col border-gray-200 bg-white shadow-lg " +
        // Desktop: right-anchored full-height drawer
        "sm:left-auto sm:right-0 sm:top-0 sm:h-full sm:max-h-none sm:w-96 sm:border-l sm:rounded-none " +
        // Mobile: bottom-anchored sheet, default max ~75% viewport height
        "inset-x-0 bottom-0 max-h-[75vh] rounded-t-xl border-t"
      }
    >
      {/* Drag handle: mobile only, captures pointer to resize the sheet */}
      <div
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        className="flex h-6 cursor-row-resize items-center justify-center pt-2 sm:hidden"
        aria-label="Resize panel"
        role="separator"
      >
        <div className="h-1 w-10 rounded-full bg-gray-300" aria-hidden />
      </div>
      <header className="flex items-start justify-between gap-2 border-b border-gray-200 p-4">
        <div className="min-w-0">
          {trailState.status === "ready" ? (
            <h2 className="font-display text-xl font-black leading-tight text-wpr-ink">
              {trailState.trail.name}
            </h2>
          ) : (
            <h2 className="font-display text-xl font-black leading-tight text-wpr-ink-muted">
              {ranked?.name ?? trailId}
            </h2>
          )}
          {ranked && (
            <>
              <div className="mt-2 flex items-center gap-2">
                <span
                  className="flex h-10 w-10 items-center justify-center rounded-full font-display text-base font-bold text-white"
                  style={{ backgroundColor: bandFor(ranked.score).color }}
                >
                  {ranked.score.toFixed(0)}
                </span>
                <span>
                  <span
                    className="block text-sm font-bold"
                    style={{ color: bandFor(ranked.score).text }}
                  >
                    {bandFor(ranked.score).label}
                  </span>
                  <span className="block text-xs text-wpr-ink-muted">out of 100</span>
                </span>
              </div>
              <p className="mt-2 text-sm leading-snug text-wpr-ink-light">{whyLine(ranked, sunDown)}</p>
              <p className="mt-1 text-xs leading-snug text-wpr-ink-muted">
                Forecast near {ranked.forecast.place}: {ranked.forecast.period.toLowerCase()}{" "}
                {ranked.forecast.temp_f}°F, wind to {Math.round(ranked.forecast.wind_mph)} mph,{" "}
                {ranked.forecast.short_forecast.toLowerCase()}
              </p>
              <p className="mt-1 text-xs leading-snug text-wpr-ink-muted">
                Snow on the ground: {Math.round(ranked.snow.depth_in)} in.
                {ranked.snow.new_snow_in !== null && ranked.snow.new_snow_in >= 0.5
                  ? `, ${ranked.snow.new_snow_in.toFixed(1)} in. new`
                  : ""}{" "}
                ({ranked.snow.station} station, {shortDate(ranked.snow.date)})
              </p>
              {snowSeason(new Date().getMonth()) && ranked.snow.readiness.length > 0 && (
                <ul className="mt-1.5 space-y-0.5 text-xs leading-snug">
                  {ranked.snow.readiness.map((r) => (
                    <li
                      key={r.activity}
                      className={r.ready ? "font-semibold text-wpr-teal" : "text-wpr-ink-muted"}
                    >
                      {readinessLine(r)}
                    </li>
                  ))}
                  {trailState.status === "ready" && (
                    <li className="pt-0.5 text-wpr-ink-muted">
                      Grooming and open or closed:{" "}
                      {reportLinks(ranked.snow.readiness, trailState.trail.attributes.counties).map(
                        (link, i) => (
                          <span key={link.href}>
                            {i > 0 && " · "}
                            <a
                              href={link.href}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="font-semibold text-wpr-teal underline-offset-2 hover:underline"
                            >
                              {link.label}
                            </a>
                          </span>
                        ),
                      )}
                    </li>
                  )}
                </ul>
              )}
            </>
          )}
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onToggleFavorite}
            aria-label={isFavorite ? "Remove from favorites" : "Save to favorites"}
            aria-pressed={isFavorite}
            title={isFavorite ? "Remove from favorites" : "Save to favorites"}
            className="rounded p-1 text-lg leading-none transition hover:bg-gray-100"
          >
            <span aria-hidden style={{ color: isFavorite ? "#eab308" : "#9ca3af" }}>
              {isFavorite ? "★" : "☆"}
            </span>
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded p-1 text-gray-500 hover:bg-gray-100 hover:text-gray-900"
          >
            ✕
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-4">
        {trailState.status === "loading" && (
          <div className="text-sm text-gray-500">Loading trail…</div>
        )}
        {trailState.status === "error" && (
          <div className="text-sm text-red-600">Failed to load: {trailState.message}</div>
        )}
        {trailState.status === "ready" && (
          <TrailBody trail={trailState.trail} ranked={ranked} onChartHover={onChartHover} />
        )}
      </div>
    </aside>
  );
}

function TrailBody({
  trail,
  ranked,
  onChartHover,
}: {
  trail: Trail;
  ranked: RankedTrail | undefined;
  onChartHover: (fraction: number | null) => void;
}) {
  const a = trail.attributes;
  const d = trail.derived;
  const lengthMi = (a.length_m / 1609.34).toFixed(1);
  const gainFt = Math.round(a.elevation_gain_m * 3.2808);

  return (
    <>
      <div className="mb-5 grid grid-cols-3 divide-x divide-wpr-rule border-y border-wpr-rule py-2 text-center">
        <Figure value={lengthMi} unit="miles" />
        <Figure value={gainFt.toLocaleString()} unit="ft of climb" />
        <Figure value={String(d.drive_minutes_from_wausau)} unit="min from Wausau" />
      </div>

      {a.elevation_profile && a.elevation_profile.length > 1 && (
        <Section title="Elevation along the trail">
          <ElevationChart profile={a.elevation_profile} lengthM={a.length_m} onHover={onChartHover} />
        </Section>
      )}

      <Section title="At a glance">
        <Stat label="Difficulty" value={titleCase(a.difficulty_estimated)} />
        <Stat label="Loop" value={a.is_loop ? "Yes" : "Out & back"} />
        {a.managing_authority && (
          <Stat label="Managed by" value={a.managing_authority} />
        )}
        {a.blaze_color && (
          <Stat label="Blaze" value={titleCase(a.blaze_color)} />
        )}
        {a.surface.length > 0 && (
          <Stat label="Surface" value={a.surface.map(titleCase).join(", ")} />
        )}
        <Stat
          label="Counties"
          value={a.counties.map(titleCase).join(", ")}
        />
        {trail.editorial && Object.keys(trail.editorial).length > 0 && (
          <EditorialStats editorial={trail.editorial as Record<string, unknown>} />
        )}
        {d.trailhead_coords && (
          <div className="border-b border-gray-100 py-1.5 text-sm last:border-b-0">
            <div className="flex justify-between">
              <span className="text-gray-500">Trailhead</span>
              <a
                href={`https://www.google.com/maps/dir/?api=1&destination=${d.trailhead_coords[1]},${d.trailhead_coords[0]}`}
                target="_blank"
                rel="noopener noreferrer"
                className="text-right text-wpr-teal hover:underline"
              >
                Directions →
              </a>
            </div>
            {d.parking_distance_m !== null && d.parking_distance_m !== undefined && (
              <div className="mt-0.5 text-right text-xs text-gray-400">
                {d.parking_distance_m}m to nearest parking
              </div>
            )}
          </div>
        )}
      </Section>

      {ranked && (
        <Section title="Why this score">
          <ul className="space-y-2">
            {[...ranked.factors]
              .sort((x, y) => y.weight - x.weight)
              .map((f) => (
                <li key={f.name}>
                  <div className="flex items-baseline justify-between text-sm">
                    <span className="font-medium text-gray-900">
                      {FACTOR_LABELS[f.name] ?? f.name}
                    </span>
                    <span className="tabular-nums text-xs text-gray-500">
                      {(f.value * 100).toFixed(0)} ·{" "}
                      {(f.weight * 100).toFixed(0)}% weight
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-wpr-cream-dark">
                    <div
                      className="h-full"
                      style={{
                        width: `${f.value * 100}%`,
                        backgroundColor: bandFor(f.value * 100).color,
                      }}
                    />
                  </div>
                  <div className="mt-1 text-xs text-gray-500">{f.note}</div>
                </li>
              ))}
          </ul>
        </Section>
      )}
    </>
  );
}

function EditorialStats({ editorial }: { editorial: Record<string, unknown> }) {
  const access = editorial.accessibility as string | undefined;
  const dog = editorial.dog_policy as string | undefined;
  const scenery = editorial.scenery_tags as string[] | undefined;
  const mud = editorial.mud_susceptibility as string | undefined;
  const exposure = editorial.exposure as string | undefined;
  const family = editorial.family_friendly as boolean | undefined;

  return (
    <>
      {access && access !== "unknown" && (
        <Stat label="Terrain" value={titleCase(access)} />
      )}
      {dog && dog !== "unknown" && (
        <Stat label="Dogs" value={titleCase(dog)} />
      )}
      {scenery && scenery.length > 0 && (
        <Stat label="Scenery" value={scenery.map(titleCase).join(", ")} />
      )}
      {mud && <Stat label="Mud risk" value={titleCase(mud)} />}
      {exposure && <Stat label="Exposure" value={titleCase(exposure)} />}
      {family !== undefined && family !== null && (
        <Stat label="Family-friendly" value={family ? "Yes" : "No"} />
      )}
    </>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mb-6">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
        {title}
      </h3>
      {children}
    </section>
  );
}

function Figure({ value, unit }: { value: string; unit: string }) {
  return (
    <div className="px-1">
      <div className="font-display text-xl font-bold tabular-nums text-wpr-ink">{value}</div>
      <div className="text-[11px] leading-tight text-wpr-ink-muted">{unit}</div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between border-b border-gray-100 py-1.5 text-sm last:border-b-0">
      <span className="text-gray-500">{label}</span>
      <span className="text-right text-gray-900">{value}</span>
    </div>
  );
}

function titleCase(s: string): string {
  return s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** "2026-12-12" -> "Dec. 12", read as a calendar day, not a UTC instant. */
function shortDate(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  const months = ["Jan.", "Feb.", "March", "April", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."];
  return `${months[m - 1]} ${d}`;
}
