import { AlertCircle, Bot } from "lucide-react";
import { memo, useEffect, useRef } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Message } from "@/features/workspace/types";

export function MessageList({ messages }: { messages: Message[] }) {
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const last = messages.at(-1);

  // Follow the stream unless the user has scrolled up.
  useEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [messages.length, last?.content]);

  return (
    <div
      ref={scroller}
      onScroll={(e) => {
        const el = e.currentTarget;
        stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
      }}
      className="min-h-0 flex-1 overflow-y-auto"
    >
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
        {messages.map((m) => (m.role === "user" ? <UserMessage key={m.id} message={m} /> : <AgentMessage key={m.id} message={m} />))}
      </div>
    </div>
  );
}

function UserMessage({ message }: { message: Message }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent-soft px-4 py-2.5 text-[15px] leading-7 whitespace-pre-wrap">
        {message.content}
      </div>
    </div>
  );
}

const AgentMessage = memo(function AgentMessage({ message }: { message: Message }) {
  const waiting = message.status === "streaming" && !message.content;
  return (
    <div className="flex gap-3">
      <div className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border bg-surface text-accent">
        <Bot className="size-4" />
      </div>
      <div className="min-w-0 flex-1 pt-0.5">
        {waiting ? (
          <ThinkingDots />
        ) : (
          message.content && (
            <div className="markdown">
              <Markdown remarkPlugins={[remarkGfm]}>{message.content}</Markdown>
            </div>
          )
        )}
        {message.status === "streaming" && message.content && (
          <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-accent align-middle" />
        )}
        {message.status === "stopped" && <p className="mt-2 text-xs text-muted">Stopped.</p>}
        {message.status === "error" && (
          <p className="mt-2 flex items-center gap-1.5 text-sm text-danger">
            <AlertCircle className="size-4" />
            {message.error ?? "Something went wrong."}
          </p>
        )}
      </div>
    </div>
  );
});

function ThinkingDots() {
  return (
    <div className="flex h-7 items-center gap-1" aria-label="Thinking">
      {[0, 150, 300].map((d) => (
        <span key={d} className="size-1.5 animate-bounce rounded-full bg-muted" style={{ animationDelay: `${d}ms` }} />
      ))}
    </div>
  );
}
