import { useRef, useState } from "react";

interface Props {
  /** [distance along the trail in meters, elevation in meters] */
  profile: [number, number][];
  /** Fraction of the way along the trail under the pointer, or null. */
  onHover: (fraction: number | null) => void;
}

const W = 320;
const H = 96;
const FT = 3.2808;

export default function ElevationChart({ profile, onHover }: Props) {
  const ref = useRef<SVGSVGElement>(null);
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

  return (
    <div>
      <div className="flex items-baseline justify-between text-xs text-wpr-ink-muted">
        <span>
          {Math.round(lo * FT).toLocaleString()}&ndash;{Math.round(hi * FT).toLocaleString()} ft
        </span>
        <span className="tabular-nums text-wpr-ink-light">
          {point
            ? `${(point[0] / 1609.34).toFixed(1)} mi in · ${Math.round(point[1] * FT).toLocaleString()} ft`
            : "Touch the chart to find a spot on the map"}
        </span>
      </div>
      <svg
        ref={ref}
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        className="mt-1 block h-24 w-full touch-none select-none"
        role="img"
        aria-label={`Elevation along the trail, from ${Math.round(lo * FT)} to ${Math.round(hi * FT)} feet`}
        onPointerMove={(e) => move(e.clientX)}
        onPointerDown={(e) => move(e.clientX)}
        onPointerLeave={leave}
        onPointerCancel={leave}
      >
        <path d={area} fill="#0d7377" fillOpacity="0.14" />
        <path d={line} fill="none" stroke="#0d7377" strokeWidth="1.75" vectorEffect="non-scaling-stroke" />
        {point && (
          <line
            x1={x(point[0])}
            x2={x(point[0])}
            y1="0"
            y2={H}
            stroke="#1c1917"
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          />
        )}
      </svg>
    </div>
  );
}
