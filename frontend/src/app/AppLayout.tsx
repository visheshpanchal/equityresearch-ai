import { useEffect, useState } from "react";
import { Outlet, useLocation, useOutletContext } from "react-router";
import { DisplayPanel } from "@/features/display/DisplayPanel";
import { ProjectsPanel } from "@/features/workspace/ProjectsPanel";
import { workspaceActions } from "@/features/workspace/store";
import { cn } from "@/lib/cn";
import { useMediaQuery } from "@/lib/useMediaQuery";
import { usePanelState } from "./layoutState";

export interface LayoutContext {
  leftOpen: boolean;
  rightOpen: boolean;
  toggleLeft: () => void;
  toggleRight: () => void;
}

export const useLayout = () => useOutletContext<LayoutContext>();

/**
 * Three-panel shell: projects (left) · conversation (middle) · agent display (right).
 * Desktop: side panels sit inline and collapse. Narrow screens: they open as drawers.
 */
export function AppLayout() {
  const wide = useMediaQuery("(min-width: 1024px)");
  const [leftPinned, setLeftPinned] = usePanelState("er.panel.left", true);
  const [rightPinned, setRightPinned] = usePanelState("er.panel.right", true);
  const [drawer, setDrawer] = useState<"left" | "right" | null>(null);
  const location = useLocation();

  useEffect(() => {
    void workspaceActions.load();
  }, []);

  // Close drawers on navigation.
  useEffect(() => setDrawer(null), [location.pathname]);

  const leftOpen = wide ? leftPinned : drawer === "left";
  const rightOpen = wide ? rightPinned : drawer === "right";

  const ctx: LayoutContext = {
    leftOpen,
    rightOpen,
    toggleLeft: () => (wide ? setLeftPinned(!leftPinned) : setDrawer(drawer === "left" ? null : "left")),
    toggleRight: () => (wide ? setRightPinned(!rightPinned) : setDrawer(drawer === "right" ? null : "right")),
  };

  return (
    <div className="relative flex h-full overflow-hidden">
      {!wide && drawer && (
        <div className="fixed inset-0 z-30 bg-black/40" onClick={() => setDrawer(null)} aria-hidden />
      )}

      <aside
        className={cn(
          "flex w-72 shrink-0 flex-col border-r bg-surface",
          wide ? (leftOpen ? "" : "hidden") : "fixed inset-y-0 left-0 z-40 transition-transform",
          !wide && (leftOpen ? "translate-x-0" : "-translate-x-full"),
        )}
      >
        <ProjectsPanel onCollapse={ctx.toggleLeft} />
      </aside>

      <main className="flex min-w-0 flex-1 flex-col">
        <Outlet context={ctx} />
      </main>

      <aside
        className={cn(
          "flex w-[400px] max-w-[90vw] shrink-0 flex-col border-l bg-surface xl:w-[480px]",
          wide ? (rightOpen ? "" : "hidden") : "fixed inset-y-0 right-0 z-40 transition-transform",
          !wide && (rightOpen ? "translate-x-0" : "translate-x-full"),
        )}
      >
        <DisplayPanel onClose={ctx.toggleRight} />
      </aside>
    </div>
  );
}
