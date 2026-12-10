import { useRef, useState } from "react";

interface Props {
  /** [distance along the trail in meters, elevation in meters] */
  profile: [number, number][];
  /**
   * The trail's stated length. The profile's own distances are measured
   * between elevation samples and come up a little short of it, so miles
   * shown here are the fraction along the profile times this length.
   */
  lengthM: number;
  /** Fraction of the way along the trail under the pointer, or null. */
  onHover: (fraction: number | null) => void;
}

const W = 320;
const H = 96;
const FT = 3.2808;

export default function ElevationChart({ profile, lengthM, onHover }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<number | null>(null);

  const total = profile[profile.length - 1][0];
  const elevs = profile.map((p) => p[1]);
  const lo = Math.min(...elevs);
  const hi = Math.max(...elevs);
  // A flat rail trail should look flat: never stretch less than 30 m to full height.
  const span = Math.max(hi - lo, 30);
  const x = (d: number) => (d / total) * W;
  const y = (e: number) => H - 6 - ((e - lo) / span) * (H - 16);

  const line = profile.map(([d, e], i) => `${i ? "L" : "M"}${x(d).toFixed(1)},${y(e).toFixed(1)}`).join("");
  const area = `${line}L${W},${H}L0,${H}Z`;

  const move = (clientX: number) => {
    const box = ref.current?.getBoundingClientRect();
    if (!box) return;
    const fraction = Math.min(1, Math.max(0, (clientX - box.left) / box.width));
    // Nearest sample to the pointer.
    const target = fraction * total;
    let best = 0;
    for (let i = 1; i < profile.length; i++) {
      if (Math.abs(profile[i][0] - target) < Math.abs(profile[best][0] - target)) best = i;
    }
    setAt(best);
    onHover(profile[best][0] / total);
  };
  const leave = () => {
    setAt(null);
    onHover(null);
  };

  const point = at === null ? null : profile[at];
  // Where the point sits in the box, as percentages: the SVG stretches to fit,
  // so the dot and the tooltip are HTML laid over it and keep their shape.
  const left = point ? (point[0] / total) * 100 : 0;
  const top = point ? (y(point[1]) / H) * 100 : 0;
  // Keep the tooltip inside the chart near either end.
  const shift = left < 18 ? "0%" : left > 82 ? "-100%" : "-50%";
  const climb = point ? Math.round((point[1] - profile[0][1]) * FT) : 0;

  return (
    <div>
      <div
        ref={ref}
        className="relative h-28 touch-none select-none pt-4"
        onPointerMove={(e) => move(e.clientX)}
        onPointerDown={(e) => move(e.clientX)}
        onPointerLeave={leave}
        onPointerCancel={leave}
      >
        <svg
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="none"
          className="block h-full w-full"
          role="img"
          aria-label={`Elevation along the trail, from ${Math.round(lo * FT)} to ${Math.round(hi * FT)} feet`}
        >
          <path d={area} fill="#0d7377" fillOpacity="0.14" />
          <path d={line} fill="none" stroke="#0d7377" strokeWidth="1.75" vectorEffect="non-scaling-stroke" />
        </svg>
        {point && (
          <div className="pointer-events-none absolute inset-x-0 bottom-0 top-4" aria-hidden>
            <div
              className="absolute bottom-0 top-0 w-px bg-wpr-ink/40"
              style={{ left: `${left}%` }}
            />
            <div
              className="absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-wpr-ink shadow"
              style={{ left: `${left}%`, top: `${top}%` }}
            />
            <div
              className="elevation-tip absolute whitespace-nowrap rounded-md bg-wpr-ink px-2.5 py-1.5 text-white shadow-lg"
              style={{
                left: `${left}%`,
                top: `${top}%`,
                transform: `translate(${shift}, calc(-100% - 10px))`,
              }}
            >
              <div className="font-display text-sm font-bold leading-none tabular-nums">
                {Math.round(point[1] * FT).toLocaleString()} ft
              </div>
              <div className="mt-1 text-[11px] leading-none text-white/75 tabular-nums">
                {((point[0] / total) * lengthM / 1609.34).toFixed(1)} mi in · {climb >= 0 ? "+" : "−"}
                {Math.abs(climb).toLocaleString()} ft from the start
              </div>
            </div>
          </div>
        )}
      </div>
      <div className="mt-1 flex justify-between text-[11px] tabular-nums text-wpr-ink-muted">
        <span>Start</span>
        <span>
          {Math.round(lo * FT).toLocaleString()}&ndash;{Math.round(hi * FT).toLocaleString()} ft
        </span>
        <span>{(lengthM / 1609.34).toFixed(1)} mi</span>
      </div>
    </div>
  );
}
