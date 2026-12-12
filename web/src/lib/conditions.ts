import type { County, RankedTrail, SnowReadiness, TrailIndexEntry } from "../types/trail";

/** How a trail's score for today reads, in three fixed bands. */
export type BandKey = "good" | "fair" | "poor";

export interface Band {
  key: BandKey;
  label: string;
  /** Fill for lines, dots and bars. */
  color: string;
  /** Darker variant for text on white or cream. */
  text: string;
}

export const BANDS: Record<BandKey, Band> = {
  good: { key: "good", label: "Good today", color: "#2f7d4f", text: "#256440" },
  fair: { key: "fair", label: "Fair today", color: "#d08b17", text: "#855600" },
  poor: { key: "poor", label: "Poor today", color: "#b3402e", text: "#96301f" },
};

export const UNSCORED = "#78716c";

/**
 * Fixed cut-offs, not a curve: on a dry day with daylight left most trails
 * are good, and after rain or after dark most are not. The map should say so.
 */
export function bandFor(score: number): Band {
  // The band follows the whole number a reader sees, so a 79.8 shown as 80 is good.
  const shown = Math.round(score);
  if (shown >= 80) return BANDS.good;
  if (shown >= 65) return BANDS.fair;
  return BANDS.poor;
}

export interface Bet {
  trail: TrailIndexEntry;
  ranked: RankedTrail;
}

/**
 * Today's score, highest first. Scores often tie to the point, so ties go
 * to the shorter drive from Wausau, then the name.
 */
export function bestBets(
  trails: TrailIndexEntry[],
  rankedById: Map<string, RankedTrail>,
  count: number,
): Bet[] {
  const bets: Bet[] = [];
  for (const trail of trails) {
    const ranked = rankedById.get(trail.id);
    if (ranked) bets.push({ trail, ranked });
  }
  bets.sort(
    (a, b) =>
      Math.round(b.ranked.score) - Math.round(a.ranked.score) ||
      a.trail.drive_minutes_from_wausau - b.trail.drive_minutes_from_wausau ||
      a.trail.name.localeCompare(b.trail.name),
  );
  return bets.slice(0, count);
}

/**
 * The score's own notes that say something about today, in reading order.
 * After dark the daylight note is the same for every trail, so it is left to
 * the one notice above the list.
 */
export function whyLine(ranked: RankedTrail, sunDown: boolean): string {
  const by = new Map(ranked.factors.map((f) => [f.name, f]));
  const notes: string[] = [];
  const mud = by.get("mud_risk");
  if (mud) notes.push(mud.note);
  const exposure = by.get("exposure");
  if (exposure) notes.push(exposure.note);
  const season = by.get("seasonality");
  if (season && season.note !== "OK time of year") notes.push(season.note);
  const daylight = by.get("daylight");
  if (daylight && daylight.value < 1 && !sunDown) notes.push(daylight.note);
  return notes.join(" · ");
}

export function miles(lengthM: number): string {
  const mi = lengthM / 1609.34;
  return `${mi < 10 ? mi.toFixed(1) : Math.round(mi)} mi`;
}

const WAUSAU_LAT = 44.9591;
const WAUSAU_LNG = -89.6301;

/** Sunset at Wausau on the given day; the same arithmetic the scorer uses. */
export function sunsetAt(day: Date): Date | null {
  const start = Date.UTC(day.getUTCFullYear(), 0, 0);
  const dayOfYear = Math.floor((day.getTime() - start) / 86400000);
  const rad = Math.PI / 180;
  const decl = 23.45 * Math.sin(rad * (360 / 365) * (dayOfYear - 81)) * rad;
  const cosH = -Math.tan(WAUSAU_LAT * rad) * Math.tan(decl);
  if (cosH < -1 || cosH > 1) return null;
  const hDeg = Math.acos(cosH) / rad;
  const sunsetUtcHour = 12 - WAUSAU_LNG / 15 + hDeg / 15;
  const midnight = Date.UTC(day.getUTCFullYear(), day.getUTCMonth(), day.getUTCDate());
  return new Date(midnight + sunsetUtcHour * 3600000);
}

export function clockTime(d: Date): string {
  return d
    .toLocaleTimeString("en-US", {
      hour: "numeric",
      minute: "2-digit",
      timeZone: "America/Chicago",
    })
    .replace("AM", "a.m.")
    .replace("PM", "p.m.");
}

/** December through March: when the page talks about snow. `month` is 0-based. */
export function snowSeason(month: number): boolean {
  return month <= 2 || month === 11;
}

const SNOW_VERB: Record<string, string> = { xc_ski: "ski", snowshoe: "snowshoe" };

/** One plain line per winter activity, e.g. "Too thin to ski (needs about 4 in.)". */
export function readinessLine(r: SnowReadiness): string {
  if (r.ready === null) return "Snowmobile trails open and close by county order; check the report";
  const verb = SNOW_VERB[r.activity];
  return r.ready ? `Enough snow to ${verb}` : `Too thin to ${verb} (needs about ${r.needs_in} in.)`;
}

export interface ReportLink {
  label: string;
  href: string;
}

/**
 * Where to check grooming and open/closed status for a trail's winter
 * activities. Links only: this page does not read these reports (Travel
 * Wisconsin's terms ask for permission first; Marathon County's site refuses
 * automated readers).
 */
export function reportLinks(readiness: SnowReadiness[], counties: County[]): ReportLink[] {
  const links: ReportLink[] = [];
  const has = (a: string) => readiness.some((r) => r.activity === a);
  if (has("xc_ski") || has("snowshoe")) {
    links.push({
      label: "Travel Wisconsin ski report",
      href: "https://www.travelwisconsin.com/snow-report/cross-country",
    });
  }
  if (has("snowmobile")) {
    links.push({
      label: "Travel Wisconsin snowmobile report",
      href: "https://www.travelwisconsin.com/snow-report/snowmobile",
    });
  }
  if (links.length > 0 && counties.includes("marathon")) {
    links.push({
      label: "Marathon County trail status",
      href: "https://www.marathoncounty.gov/recreation/trail-status",
    });
  }
  return links;
}
