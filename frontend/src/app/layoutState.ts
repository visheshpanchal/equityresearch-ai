import { useCallback, useState } from "react";

/** Panel open/closed state, remembered per panel. */
export function usePanelState(key: string, defaultOpen: boolean) {
  const [open, setOpenState] = useState<boolean>(() => {
    try {
      const v = localStorage.getItem(key);
      return v === null ? defaultOpen : v === "1";
    } catch {
      return defaultOpen;
    }
  });
  const setOpen = useCallback(
    (next: boolean) => {
      setOpenState(next);
      try {
        localStorage.setItem(key, next ? "1" : "0");
      } catch {
        // ignore
      }
    },
    [key],
  );
  return [open, setOpen] as const;
}
