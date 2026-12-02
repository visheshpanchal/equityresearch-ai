import { useSyncExternalStore } from "react";

/** What the agent wants shown in the right-hand display panel. Extend with charts, filings, etc. */
export type DisplayView = {
  kind: "table";
  id: string;
  title: string;
  description?: string;
  columns: Array<{ key: string; label: string; align?: "left" | "right" }>;
  rows: Array<Record<string, string | number | null>>;
};

let current: DisplayView | null = null;
const listeners = new Set<() => void>();

export function showView(view: DisplayView | null) {
  current = view;
  listeners.forEach((l) => l());
}

export function useDisplayView(): DisplayView | null {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => current,
  );
}
