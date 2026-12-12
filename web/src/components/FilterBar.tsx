import type { Activity, County, Difficulty, SceneryTag } from "../types/trail";
import { snowSeason } from "../lib/conditions";

const ALL_ACTIVITIES: Activity[] = [
  "hiking",
  "biking",
  "horseback",
  "xc_ski",
  "snowshoe",
  "snowmobile",
  "atv",
  "utv",
];

const WINTER_ACTIVITIES: Activity[] = ["snowshoe", "xc_ski", "snowmobile"];

/** December through March the snow activities lead the row; the rest keep their order. */
function activitiesInSeason(month: number): Activity[] {
  if (!snowSeason(month)) return ALL_ACTIVITIES;
  return [
    ...WINTER_ACTIVITIES,
    ...ALL_ACTIVITIES.filter((a) => !WINTER_ACTIVITIES.includes(a)),
  ];
}

const ALL_COUNTIES: County[] = [
  "marathon",
  "lincoln",
  "langlade",
  "taylor",
  "shawano",
  "portage",
  "clark",
  "wood",
  "oneida",
  "forest",
  "price",
];

// No trail in central Wisconsin rates "strenuous" (the hardest, Harrison
// Hills, scores 8.6 against a cutoff of 13), so there is no chip for it.
const ALL_DIFFICULTIES: Difficulty[] = ["easy", "moderate", "difficult"];

const ALL_SCENERY: SceneryTag[] = [
  "water",
  "wetland",
  "overlook",
  "prairie",
  "rocky_outcrop",
  "old_growth",
  "glacial",
];

const SCENERY_LABELS: Record<SceneryTag, string> = {
  water: "Water",
  wetland: "Wetland",
  overlook: "Overlook",
  prairie: "Prairie",
  rocky_outcrop: "Rocky outcrop",
  old_growth: "Old growth",
  glacial: "Glacial",
};

const COUNTY_LABELS: Record<County, string> = {
  marathon: "Marathon",
  lincoln: "Lincoln",
  langlade: "Langlade",
  taylor: "Taylor",
  shawano: "Shawano",
  portage: "Portage",
  clark: "Clark",
  wood: "Wood",
  oneida: "Oneida",
  forest: "Forest",
  price: "Price",
};

const ACTIVITY_LABELS: Record<Activity, string> = {
  hiking: "Hiking",
  biking: "Biking",
  horseback: "Horseback",
  xc_ski: "XC ski",
  snowshoe: "Snowshoe",
  snowmobile: "Snowmobile",
  atv: "ATV",
  utv: "UTV",
};

const DIFFICULTY_LABELS: Record<Difficulty, string> = {
  easy: "Easy",
  moderate: "Moderate",
  difficult: "Difficult",
  strenuous: "Strenuous",
};

export interface FilterState {
  search: string;
  activities: Set<Activity>;
  counties: Set<County>;
  difficulties: Set<Difficulty>;
  scenery: Set<SceneryTag>;
  familyOnly: boolean;
  favoritesOnly: boolean;
  /** Only trails with enough snow for skiing or snowshoeing (for whichever of the two is picked). */
  snowReadyOnly: boolean;
  /** Max drive minutes from Wausau; null = no limit */
  maxDriveMin: number | null;
  /** Length range in miles [min, max] */
  lengthMi: [number, number];
}

export const LENGTH_MAX_MI = 80;

interface Props {
  state: FilterState;
  onChange: (next: FilterState) => void;
  trailCount: number;
  totalCount: number;
  favoriteCount: number;
  open: boolean;
  onClose: () => void;
  onPickRandom: () => void;
  randomDisabled: boolean;
  /** Best bets, shown above the filters. */
  lead: React.ReactNode;
  /** Put every filter back to its starting value. */
  onReset: () => void;
}

export default function FilterBar({
  state,
  onChange,
  trailCount,
  totalCount,
  favoriteCount,
  open,
  onClose,
  onPickRandom,
  randomDisabled,
  lead,
  onReset,
}: Props) {
  const activeCount =
    (state.search.trim() ? 1 : 0) +
    state.activities.size +
    state.counties.size +
    state.difficulties.size +
    state.scenery.size +
    (state.familyOnly ? 1 : 0) +
    (state.snowReadyOnly ? 1 : 0) +
    (state.favoritesOnly ? 1 : 0) +
    (state.maxDriveMin !== null ? 1 : 0) +
    (state.lengthMi[0] > 0 || state.lengthMi[1] < LENGTH_MAX_MI ? 1 : 0);

  const toggle = <T,>(set: Set<T>, value: T): Set<T> => {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    return next;
  };

  return (
    <>
      {/* Mobile backdrop */}
      {open && (
        <div
          onClick={onClose}
          className="fixed inset-0 z-[1099] bg-black/40 sm:hidden"
          aria-hidden
        />
      )}
      <aside
        className={
          "z-[1100] flex flex-col overflow-y-auto border-wpr-rule bg-white p-4 transition-transform sm:relative sm:z-auto sm:w-80 sm:shrink-0 sm:translate-x-0 sm:border-r " +
          "fixed inset-y-0 left-0 w-80 border-r shadow-xl sm:shadow-none " +
          (open ? "translate-x-0" : "-translate-x-full sm:translate-x-0")
        }
      >
      <div className="flex items-center justify-between sm:hidden">
        <h2 className="font-display text-base font-bold text-wpr-ink">Trails</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close filters"
          className="rounded p-1 text-wpr-ink-muted hover:bg-wpr-cream"
        >
          ✕
        </button>
      </div>

      <div className="mt-2 sm:mt-0">{lead}</div>

      <div className="mt-6 flex items-baseline justify-between">
        <h2 className="font-display text-base font-bold text-wpr-ink">Find a trail</h2>
        <span className="text-xs tabular-nums text-wpr-ink-muted">
          {trailCount === totalCount ? `${totalCount} trails` : `${trailCount} of ${totalCount}`}
        </span>
      </div>

      <div className="relative mt-2">
        <svg
          className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-wpr-ink-muted"
          width="15"
          height="15"
          viewBox="0 0 20 20"
          fill="none"
          aria-hidden
        >
          <circle cx="9" cy="9" r="6" stroke="currentColor" strokeWidth="2" />
          <path d="M14 14l4 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <input
          type="search"
          value={state.search}
          onChange={(e) => onChange({ ...state, search: e.target.value })}
          placeholder="Search by trail name"
          aria-label="Search by trail name"
          className="w-full rounded-md border border-wpr-rule bg-white py-2 pl-8 pr-3 font-body text-sm text-wpr-ink placeholder:text-wpr-ink-muted focus:border-wpr-teal focus:outline-none focus:ring-1 focus:ring-wpr-teal"
        />
      </div>

      <div className="mt-2 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onPickRandom}
          disabled={randomDisabled}
          className="rounded-md border border-wpr-teal px-3 py-1.5 font-body text-xs font-semibold text-wpr-teal transition-colors hover:bg-wpr-teal-light disabled:cursor-not-allowed disabled:border-wpr-rule disabled:text-wpr-ink-muted"
          title={randomDisabled ? "No trails match the current filters" : "Pick a random trail from your filtered results"}
        >
          Surprise me
        </button>
        {activeCount > 0 && (
          <button
            type="button"
            onClick={onReset}
            className="font-body text-xs font-semibold text-wpr-teal underline-offset-2 hover:underline"
          >
            Clear {activeCount} {activeCount === 1 ? "filter" : "filters"}
          </button>
        )}
      </div>

      <ChipSection title="Activity">
        {activitiesInSeason(new Date().getMonth()).map((a) => (
          <Chip
            key={a}
            label={ACTIVITY_LABELS[a]}
            active={state.activities.has(a)}
            onClick={() => onChange({ ...state, activities: toggle(state.activities, a) })}
          />
        ))}
      </ChipSection>

      <ChipSection title="Difficulty">
        {ALL_DIFFICULTIES.map((d) => (
          <Chip
            key={d}
            label={DIFFICULTY_LABELS[d]}
            active={state.difficulties.has(d)}
            onClick={() => onChange({ ...state, difficulties: toggle(state.difficulties, d) })}
          />
        ))}
      </ChipSection>

      <SliderSection
        title="Drive from Wausau"
        value={state.maxDriveMin ?? 120}
        min={15}
        max={120}
        step={15}
        unit="min"
        unsetLabel="Any distance"
        unset={state.maxDriveMin === null}
        onChange={(v) => onChange({ ...state, maxDriveMin: v })}
      />

      <RangeSection
        title="Length"
        value={state.lengthMi}
        min={0}
        max={LENGTH_MAX_MI}
        step={1}
        unit="mi"
        onChange={(v) => onChange({ ...state, lengthMi: v })}
      />

      <Fold title="County" count={state.counties.size}>
        {ALL_COUNTIES.map((c) => (
          <Chip
            key={c}
            label={COUNTY_LABELS[c]}
            active={state.counties.has(c)}
            onClick={() => onChange({ ...state, counties: toggle(state.counties, c) })}
          />
        ))}
      </Fold>

      <Fold title="Scenery" count={state.scenery.size}>
        {ALL_SCENERY.map((sc) => (
          <Chip
            key={sc}
            label={SCENERY_LABELS[sc]}
            active={state.scenery.has(sc)}
            onClick={() => onChange({ ...state, scenery: toggle(state.scenery, sc) })}
          />
        ))}
      </Fold>

      <div className="mt-4 space-y-1 border-t border-wpr-rule pt-3">
        {snowSeason(new Date().getMonth()) && (
          <ToggleRow
            label="Enough snow to ski or snowshoe"
            checked={state.snowReadyOnly}
            onChange={(v) => onChange({ ...state, snowReadyOnly: v })}
          />
        )}
        <ToggleRow
          label="Family-friendly only"
          checked={state.familyOnly}
          onChange={(v) => onChange({ ...state, familyOnly: v })}
        />
        <ToggleRow
          label={`Favorites only${favoriteCount > 0 ? ` (${favoriteCount})` : ""}`}
          checked={state.favoritesOnly}
          onChange={(v) => onChange({ ...state, favoritesOnly: v })}
          disabled={favoriteCount === 0}
        />
      </div>
    </aside>
    </>
  );
}

function ToggleRow({
  label,
  checked,
  onChange,
  disabled = false,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label
      className={
        "flex items-center justify-between rounded px-2 py-1 text-sm " +
        (disabled
          ? "cursor-not-allowed text-wpr-ink-muted"
          : "cursor-pointer text-wpr-ink-light hover:bg-wpr-cream")
      }
    >
      <span>{label}</span>
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 rounded accent-wpr-teal disabled:cursor-not-allowed"
      />
    </label>
  );
}

const SECTION_LABEL = "text-[11px] font-semibold uppercase tracking-wider text-wpr-ink-muted";

function ChipSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mt-4">
      <h3 className={SECTION_LABEL}>{title}</h3>
      <div className="mt-1.5 flex flex-wrap gap-1.5">{children}</div>
    </div>
  );
}

/** A filter group that stays closed until wanted; the count shows what is set inside. */
function Fold({
  title,
  count,
  children,
}: {
  title: string;
  count: number;
  children: React.ReactNode;
}) {
  return (
    <details className="filter-fold mt-4 border-t border-wpr-rule pt-3" open={count > 0 || undefined}>
      <summary className={`flex cursor-pointer list-none items-center justify-between ${SECTION_LABEL}`}>
        <span>
          {title}
          {count > 0 && (
            <span className="ml-1.5 rounded-full bg-wpr-teal px-1.5 py-px text-[10px] text-white">
              {count}
            </span>
          )}
        </span>
        <svg className="filter-fold__chevron" width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden>
          <path d="M3 4.5l3 3 3-3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </summary>
      <div className="mt-2 flex flex-wrap gap-1.5">{children}</div>
    </details>
  );
}

function Chip({
  label,
  active,
  onClick,
}: {
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={
        "inline-flex items-center rounded-full border px-3 py-1 font-body text-xs transition-colors " +
        (active
          ? "border-wpr-teal bg-wpr-teal font-semibold text-white"
          : "border-wpr-rule bg-white text-wpr-ink-light hover:border-wpr-teal hover:text-wpr-teal")
      }
    >
      {label}
    </button>
  );
}

function SliderSection({
  title,
  value,
  min,
  max,
  step,
  unit,
  unsetLabel,
  unset,
  onChange,
}: {
  title: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit: string;
  unsetLabel: string;
  unset: boolean;
  onChange: (v: number | null) => void;
}) {
  return (
    <div className="mt-4">
      <div className="flex items-baseline justify-between">
        <h3 className={SECTION_LABEL}>
          {title}
        </h3>
        <span className="text-xs tabular-nums text-wpr-ink-light">
          {unset ? unsetLabel : `≤ ${value} ${unit}`}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => {
          const v = Number(e.target.value);
          onChange(v >= max ? null : v);
        }}
        className="mt-2 w-full accent-wpr-teal"
      />
    </div>
  );
}

function RangeSection({
  title,
  value,
  min,
  max,
  step,
  unit,
  onChange,
}: {
  title: string;
  value: [number, number];
  min: number;
  max: number;
  step: number;
  unit: string;
  onChange: (v: [number, number]) => void;
}) {
  const [lo, hi] = value;
  return (
    <div className="mt-4">
      <div className="flex items-baseline justify-between">
        <h3 className={SECTION_LABEL}>
          {title}
        </h3>
        <span className="text-xs tabular-nums text-wpr-ink-light">
          {lo}–{hi}{hi >= max ? "+" : ""} {unit}
        </span>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={lo}
          onChange={(e) => {
            const v = Math.min(Number(e.target.value), hi);
            onChange([v, hi]);
          }}
          className="w-1/2 accent-wpr-teal"
        />
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={hi}
          onChange={(e) => {
            const v = Math.max(Number(e.target.value), lo);
            onChange([lo, v]);
          }}
          className="w-1/2 accent-wpr-teal"
        />
      </div>
    </div>
  );
}
