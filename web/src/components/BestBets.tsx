import type { Bet } from "../lib/conditions";
import { bandFor, miles, whyLine } from "../lib/conditions";

interface Props {
  bets: Bet[];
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

/** Sidebar version: the page's lead. */
export function BestBetsList({ bets, selectedId, onSelect, sunDown, filtered }: Props) {
  return (
    <section aria-labelledby="best-bets-title">
      <h2
        id="best-bets-title"
        className="font-display text-xl font-black leading-tight text-wpr-ink"
      >
        Best bets today
      </h2>
      <p className="mt-1 text-xs leading-snug text-wpr-ink-muted">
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
            <li key={trail.id}>
              <button
                type="button"
                onClick={() => onSelect(trail.id)}
                aria-current={trail.id === selectedId}
                className={
                  "flex w-full items-start gap-3 px-1 py-2.5 text-left transition hover:bg-wpr-cream " +
                  (trail.id === selectedId ? "bg-wpr-cream" : "")
                }
              >
                <ScoreBadge score={ranked.score} />
                <span className="min-w-0">
                  <span className="block truncate font-body text-sm font-bold text-wpr-ink">
                    {trail.name}
                  </span>
                  <span className="block text-xs text-wpr-ink-light">
                    {miles(trail.length_m)} · {trail.drive_minutes_from_wausau} min from Wausau
                  </span>
                  <span className="mt-0.5 block text-xs leading-snug text-wpr-ink-muted">
                    {whyLine(ranked, sunDown)}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/** Phone version: a strip of cards along the bottom of the map. */
export function BestBetsStrip({ bets, onSelect, sunDown }: Pick<Props, "bets" | "onSelect" | "sunDown">) {
  if (bets.length === 0) return null;
  return (
    <section
      aria-label="Best bets today"
      className="best-bets-strip absolute inset-x-0 bottom-5 z-[500] sm:hidden"
    >
      <h2 className="px-3 pb-1 font-display text-sm font-black text-wpr-ink [text-shadow:0_0_4px_#fff,0_0_4px_#fff,0_0_4px_#fff]">
        Best bets today
      </h2>
      <ol className="flex snap-x snap-mandatory gap-2 overflow-x-auto px-3 pb-2">
        {bets.map(({ trail, ranked }) => (
          <li key={trail.id} className="w-[78%] shrink-0 snap-start">
            <button
              type="button"
              onClick={() => onSelect(trail.id)}
              className="flex h-full w-full items-start gap-3 rounded-lg border border-wpr-rule bg-white p-3 text-left shadow-md"
            >
              <ScoreBadge score={ranked.score} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-bold text-wpr-ink">
                  {trail.name}
                </span>
                <span className="block text-xs text-wpr-ink-light">
                  {miles(trail.length_m)} · {trail.drive_minutes_from_wausau} min from Wausau
                </span>
                <span className="mt-0.5 line-clamp-2 block text-xs leading-snug text-wpr-ink-muted">
                  {whyLine(ranked, sunDown)}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
