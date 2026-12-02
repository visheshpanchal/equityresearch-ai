import { readSSE } from "@/lib/sse";
import { ApiError, apiUrl } from "./client";

/** Mirrors the backend's POST /chats/stream SSE events. */
export type ChatStreamEvent =
  | { type: "start"; threadId: string }
  | { type: "token"; text: string }
  | { type: "error"; message: string }
  | { type: "end"; threadId: string };

export interface ChatStreamRequest {
  message: string;
  chatId: string;
  /** Always sent: the frontend generates it when it creates the chat. */
  threadId: string;
}

export async function* streamChat(
  { message, chatId, threadId }: ChatStreamRequest,
  signal?: AbortSignal,
): AsyncGenerator<ChatStreamEvent> {
  const res = await fetch(apiUrl("/chats/stream"), {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ message, chat_id: chatId, thread_id: threadId }),
    signal,
  });
  if (!res.ok || !res.body) {
    throw new ApiError(`Chat request failed (${res.status} ${res.statusText})`, res.status);
  }

  for await (const { event, data } of readSSE(res.body)) {
    const payload = parseData(data);
    switch (event) {
      case "start":
        yield { type: "start", threadId: field(payload, "thread_id") };
        break;
      case "token":
        yield { type: "token", text: typeof payload === "string" ? payload : String(payload ?? "") };
        break;
      case "error":
        yield { type: "error", message: field(payload, "message") || "The assistant failed to reply." };
        break;
      case "end":
        yield { type: "end", threadId: field(payload, "thread_id") };
        break;
    }
  }
}

/** SSE data is JSON-encoded by FastAPI; fall back to the raw string. */
function parseData(data: string): unknown {
  try {
    return JSON.parse(data);
  } catch {
    return data;
  }
}

function field(payload: unknown, key: string): string {
  if (payload && typeof payload === "object" && key in payload) {
    return String((payload as Record<string, unknown>)[key] ?? "");
  }
  return "";
}
