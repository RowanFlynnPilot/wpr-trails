import { useState } from "react";
import type { Bet } from "../lib/conditions";
import type { Weekend } from "../types/trail";
import { bandFor, miles, whyLine } from "../lib/conditions";

interface Props {
  bets: Bet[];
  /** The weekend picks, or null until they load. */
  weekend: Weekend | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  /** True when the scorer had no daylight left to work with. */
  sunDown: boolean;
  /** The filters are narrowing the list. */
  filtered: boolean;
}

function ScoreBadge({ score }: { score: number }) {
  const band = bandFor(score);
  return (
    <span
      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-display text-sm font-bold text-white"
      style={{ backgroundColor: band.color }}
      title={band.label}
    >
      {Math.round(score)}
    </span>
  );
}

function Row({
  id,
  name,
  score,
  meta,
  why,
  selected,
  onSelect,
}: {
  id: string;
  name: string;
  score: number;
  meta: string;
  why: string;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(id)}
        aria-current={selected}
        className={
          "flex w-full items-start gap-3 px-1 py-2.5 text-left transition-colors hover:bg-wpr-cream " +
          (selected ? "bg-wpr-cream" : "")
        }
      >
        <ScoreBadge score={score} />
        <span className="min-w-0">
          <span className="block truncate font-body text-sm font-bold text-wpr-ink">{name}</span>
          <span className="block text-xs text-wpr-ink-light">{meta}</span>
          <span className="mt-0.5 block text-xs leading-snug text-wpr-ink-muted">{why}</span>
        </span>
      </button>
    </li>
  );
}

/** Sidebar version: the page's lead, with the weekend's picks one tab over. */
export function BestBetsList({ bets, weekend, selectedId, onSelect, sunDown, filtered }: Props) {
  const [tab, setTab] = useState<"today" | "weekend">("today");
  const showWeekend = tab === "weekend" && weekend !== null;

  return (
    <section aria-labelledby="best-bets-title">
      <h2
        id="best-bets-title"
        className="font-display text-xl font-black leading-tight text-wpr-ink"
      >
        Best bets
      </h2>
      {weekend && (
        <div className="mt-2 grid grid-cols-2 rounded-md border border-wpr-rule p-0.5 text-sm" role="tablist">
          {(
            [
              ["today", "Today"],
              ["weekend", weekend.day],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={
                "rounded px-2 py-1 font-semibold transition-colors " +
                (tab === key
                  ? "bg-wpr-teal text-white"
                  : "text-wpr-ink-light hover:bg-wpr-cream")
              }
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {showWeekend ? (
        <>
          <p className="mt-2 text-xs leading-snug text-wpr-ink-muted">
            Scored from {weekend.day}&rsquo;s forecast: {weekend.forecast.short_forecast.toLowerCase()},{" "}
            {weekend.forecast.temp_f}&deg;, wind to {Math.round(weekend.forecast.wind_mph_high)} mph.
            {weekend.snow_note} Filters don&rsquo;t apply here, and a trail picked in the last three
            weekends sits out.
          </p>
          <ol className="mt-3 divide-y divide-wpr-rule border-y border-wpr-rule">
            {weekend.picks.map((p) => (
              <Row
                key={p.trail_id}
                id={p.trail_id}
                name={p.name}
                score={p.score}
                meta={`${miles(p.length_m)} · ${p.drive_minutes_from_wausau} min from Wausau`}
                why={p.why}
                selected={p.trail_id === selectedId}
                onSelect={onSelect}
              />
            ))}
          </ol>
        </>
      ) : (
        <>
          <p className="mt-2 text-xs leading-snug text-wpr-ink-muted">
            {filtered ? "Among the trails your filters leave. " : ""}
            Ranked by today&rsquo;s score; ties go to the shorter drive from Wausau.
          </p>
          {sunDown && (
            <p className="mt-2 rounded border border-wpr-rule bg-wpr-cream px-2 py-1.5 text-xs leading-snug text-wpr-ink-light">
              The sun is down, so every trail loses points for daylight. Scores
              recover in the morning.
            </p>
          )}
          {bets.length === 0 ? (
            <p className="mt-3 text-sm text-wpr-ink-muted">No trails match these filters.</p>
          ) : (
            <ol className="mt-3 divide-y divide-wpr-rule border-y border-wpr-rule">
              {bets.map(({ trail, ranked }) => (
                <Row
                  key={trail.id}
                  id={trail.id}
                  name={trail.name}
                  score={ranked.score}
                  meta={`${miles(trail.length_m)} · ${trail.drive_minutes_from_wausau} min from Wausau`}
                  why={whyLine(ranked, sunDown)}
                  selected={trail.id === selectedId}
                  onSelect={onSelect}
                />
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  );
}

/** Phone version: a strip of cards along the bottom of the map, today's or the weekend's. */
export function BestBetsStrip({
  bets,
  weekend,
  onSelect,
  sunDown,
}: Pick<Props, "bets" | "weekend" | "onSelect" | "sunDown">) {
  const [tab, setTab] = useState<"today" | "weekend">("today");
  const showWeekend = tab === "weekend" && weekend !== null;
  const cards = showWeekend
    ? weekend.picks.map((p) => ({
        id: p.trail_id,
        name: p.name,
        score: p.score,
        meta: `${miles(p.length_m)} · ${p.drive_minutes_from_wausau} min from Wausau`,
        why: p.why,
      }))
    : bets.map(({ trail, ranked }) => ({
        id: trail.id,
        name: trail.name,
        score: ranked.score,
        meta: `${miles(trail.length_m)} · ${trail.drive_minutes_from_wausau} min from Wausau`,
        why: whyLine(ranked, sunDown),
      }));
  if (cards.length === 0) return null;
  return (
    <section
      aria-label="Best bets"
      className="best-bets-strip absolute inset-x-0 bottom-5 z-[500] sm:hidden"
    >
      <div className="flex items-center justify-between px-3 pb-1.5">
        <h2 className="font-display text-sm font-black text-wpr-ink [text-shadow:0_0_4px_#fff,0_0_4px_#fff,0_0_4px_#fff]">
          Best bets
        </h2>
        {weekend && (
          <div className="flex rounded-full border border-wpr-rule bg-white p-0.5 text-xs shadow-sm" role="tablist">
            {(
              [
                ["today", "Today"],
                ["weekend", weekend.day],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={
                  "rounded-full px-3 py-1 font-semibold " +
                  (tab === key ? "bg-wpr-teal text-white" : "text-wpr-ink-light")
                }
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>
      {/* The key puts the strip back at its first card when the tab changes. */}
      <ol key={tab} className="flex snap-x snap-mandatory gap-2 overflow-x-auto px-3 pb-2">
        {cards.map((c) => (
          <li key={c.id} className="w-[78%] shrink-0 snap-start">
            <button
              type="button"
              onClick={() => onSelect(c.id)}
              className="flex h-full w-full items-start gap-3 rounded-lg border border-wpr-rule bg-white p-3 text-left shadow-md"
            >
              <ScoreBadge score={c.score} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-bold text-wpr-ink">{c.name}</span>
                <span className="block text-xs text-wpr-ink-light">{c.meta}</span>
                <span className="mt-0.5 line-clamp-2 block text-xs leading-snug text-wpr-ink-muted">
                  {c.why}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
