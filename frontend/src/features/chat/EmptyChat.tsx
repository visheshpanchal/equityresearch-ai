import { Sparkles } from "lucide-react";

const SUGGESTIONS = [
  "Summarize Apple's latest quarterly results",
  "Compare NVIDIA and AMD on margins and growth",
  "What are the key risks for Tesla this year?",
  "Explain how to value a bank using P/B",
];

export function EmptyChat({ projectName, onPick }: { projectName: string; onPick: (text: string) => void }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-y-auto px-4">
      <div className="w-full max-w-2xl text-center">
        <div className="mx-auto mb-4 grid size-12 place-items-center rounded-2xl bg-accent-soft text-accent">
          <Sparkles className="size-6" />
        </div>
        <h2 className="text-2xl font-semibold tracking-tight">What should we research?</h2>
        <p className="mt-2 text-sm text-muted">
          Ask about a company, a sector or a filing. Chats are saved in <span className="text-fg">{projectName}</span>.
        </p>
        <div className="mt-8 grid gap-2 sm:grid-cols-2">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onPick(s)}
              className="rounded-xl border bg-surface px-4 py-3 text-left text-sm transition-colors hover:border-accent/50 hover:bg-surface-2"
            >
              {s}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
