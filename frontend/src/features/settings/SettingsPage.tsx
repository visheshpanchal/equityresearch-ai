import { Check, Moon, Sun } from "lucide-react";
import { PanelHeader } from "@/features/chat/ChatPage";
import { cn } from "@/lib/cn";
import { setTheme, useTheme, type Theme } from "./theme";

const OPTIONS: Array<{ value: Theme; label: string; icon: typeof Sun }> = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

export function SettingsPage() {
  const theme = useTheme();

  return (
    <div className="flex h-full flex-col">
      <PanelHeader title="Settings" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-2xl px-4 py-8">
          <section>
            <h2 className="text-sm font-semibold">Appearance</h2>
            <p className="mt-1 text-sm text-muted">Choose how EquityResearch AI looks.</p>
            <div role="radiogroup" aria-label="Theme" className="mt-4 grid max-w-md grid-cols-2 gap-3">
              {OPTIONS.map(({ value, label, icon: Icon }) => {
                const active = theme === value;
                return (
                  <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => setTheme(value)}
                    className={cn(
                      "relative rounded-xl border p-3 text-left transition-colors",
                      active ? "border-accent ring-1 ring-accent" : "hover:bg-surface-2",
                    )}
                  >
                    <ThemePreview dark={value === "dark"} />
                    <span className="mt-3 flex items-center gap-2 text-sm font-medium">
                      <Icon className="size-4" />
                      {label}
                    </span>
                    {active && (
                      <span className="absolute top-2 right-2 grid size-5 place-items-center rounded-full bg-accent text-accent-fg">
                        <Check className="size-3" />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

/** Miniature of the three-panel layout in each theme. */
function ThemePreview({ dark }: { dark: boolean }) {
  const c = dark
    ? { bg: "#1c1f26", panel: "#23262e", line: "#3a3e48", accent: "#7c9cff" }
    : { bg: "#f6f7f9", panel: "#ffffff", line: "#e2e5ea", accent: "#3b6cf5" };
  return (
    <div className="flex h-20 overflow-hidden rounded-lg border" style={{ background: c.bg }}>
      <div className="w-1/5 space-y-1.5 p-1.5" style={{ background: c.panel, borderRight: `1px solid ${c.line}` }}>
        <div className="h-1.5 rounded" style={{ background: c.accent }} />
        <div className="h-1.5 rounded" style={{ background: c.line }} />
        <div className="h-1.5 rounded" style={{ background: c.line }} />
      </div>
      <div className="flex flex-1 flex-col justify-end gap-1.5 p-2">
        <div className="ml-auto h-2 w-1/2 rounded" style={{ background: c.accent, opacity: 0.35 }} />
        <div className="h-2 w-3/4 rounded" style={{ background: c.line }} />
        <div className="h-3 rounded" style={{ border: `1px solid ${c.line}`, background: c.panel }} />
      </div>
      <div className="w-1/4 space-y-1 p-1.5" style={{ background: c.panel, borderLeft: `1px solid ${c.line}` }}>
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-1.5 rounded" style={{ background: c.line }} />
        ))}
      </div>
    </div>
  );
}
