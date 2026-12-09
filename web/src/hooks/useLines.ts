import { useEffect, useState } from "react";
import type { TrailLines } from "../types/trail";
import { fetchLines } from "../lib/data";

/** The thinned lines for every trail, or null until they arrive. */
export function useLines(): TrailLines | null {
  const [lines, setLines] = useState<TrailLines | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchLines()
      .then((l) => {
        if (!cancelled) setLines(l);
      })
      .catch((err: unknown) => {
        console.error("Trail lines failed to load:", err);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return lines;
}
