import { LayoutPanelLeft, PanelRightClose, X } from "lucide-react";
import { IconButton } from "@/app/ui";
import { DataTable } from "./DataTable";
import { showView, useDisplayView } from "./displayStore";

export function DisplayPanel({ onClose }: { onClose: () => void }) {
  const view = useDisplayView();

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
        <h2 className="flex-1 truncate text-sm font-semibold">{view?.title ?? "Display"}</h2>
        {view && (
          <IconButton label="Clear view" onClick={() => showView(null)}>
            <X className="size-4" />
          </IconButton>
        )}
        <IconButton label="Hide display panel" onClick={onClose}>
          <PanelRightClose className="size-4" />
        </IconButton>
      </header>

      <div className="min-h-0 flex-1 overflow-auto p-4">
        {view ? (
          <div className="space-y-3">
            {view.description && <p className="text-sm text-muted">{view.description}</p>}
            <DataTable columns={view.columns} rows={view.rows} />
          </div>
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
            <div className="grid size-11 place-items-center rounded-xl bg-surface-2 text-muted">
              <LayoutPanelLeft className="size-5" />
            </div>
            <p className="text-sm font-medium">Nothing to display yet</p>
            <p className="max-w-60 text-sm text-muted">
              Tables and other results from the agent will appear here while you chat.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
