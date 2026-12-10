import { useEffect, useState } from "react";
import type { Weekend } from "../types/trail";
import { fetchWeekend } from "../lib/data";

/** The weekend picks, or null until they arrive. */
export function useWeekend(): Weekend | null {
  const [weekend, setWeekend] = useState<Weekend | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchWeekend()
      .then((w) => {
        if (!cancelled) setWeekend(w);
      })
      .catch((err: unknown) => {
        console.error("Weekend picks failed to load:", err);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return weekend;
}
