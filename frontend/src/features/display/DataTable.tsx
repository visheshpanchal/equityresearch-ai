import { cn } from "@/lib/cn";
import type { DisplayView } from "./displayStore";

type TableView = Extract<DisplayView, { kind: "table" }>;

export function DataTable({ columns, rows }: Pick<TableView, "columns" | "rows">) {
  return (
    <div className="overflow-auto rounded-lg border bg-surface">
      <table className="w-full text-sm tabular-nums">
        <thead className="sticky top-0 bg-surface-2 text-xs uppercase tracking-wide text-muted">
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                className={cn("whitespace-nowrap px-3 py-2 font-medium", c.align === "right" ? "text-right" : "text-left")}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-t hover:bg-surface-2/60">
              {columns.map((c) => (
                <td
                  key={c.key}
                  className={cn("whitespace-nowrap px-3 py-2", c.align === "right" ? "text-right" : "text-left")}
                >
                  {row[c.key] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
