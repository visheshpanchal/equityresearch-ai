import { streamChat } from "@/api/chat";
import { errorText, workspaceActions, workspaceStore } from "@/features/workspace/store";

/** In-flight requests, keyed by chat id, so a reply keeps streaming across navigation. */
const inflight = new Map<string, AbortController>();

export function isStreaming(chatId: string): boolean {
  return inflight.has(chatId);
}

export function stopStreaming(chatId: string) {
  inflight.get(chatId)?.abort();
}

/**
 * Sends one message and streams the reply into the chat.
 * `saved` is the new chat's create request, when this is its first message.
 */
export async function sendMessage(chatId: string, text: string, saved?: Promise<void>): Promise<void> {
  const message = text.trim();
  const chat = workspaceStore.get().chats[chatId];
  if (!message || !chat || inflight.has(chatId)) return;

  workspaceActions.addMessage(chatId, { role: "user", content: message, status: "done" });
  const reply = workspaceActions.addMessage(chatId, { role: "assistant", content: "", status: "streaming" });
  workspaceActions.touchChat(chatId);

  const controller = new AbortController();
  inflight.set(chatId, controller);

  const patch = (fn: Parameters<typeof workspaceActions.updateMessage>[2]) =>
    workspaceActions.updateMessage(chatId, reply.id, fn);

  try {
    if (saved) {
      try {
        await saved;
      } catch (err) {
        patch((m) => ({ ...m, status: "error", error: `Couldn't save the chat: ${errorText(err)}` }));
        return;
      }
    }
    for await (const event of streamChat({ message, chatId, threadId: chat.threadId }, controller.signal)) {
      if (event.type === "token") {
        patch((m) => ({ ...m, content: m.content + event.text }));
      } else if (event.type === "error") {
        patch((m) => ({ ...m, status: "error", error: event.message }));
      }
    }
    patch((m) => (m.status === "streaming" ? { ...m, status: "done" } : m));
  } catch (err) {
    if (controller.signal.aborted) {
      patch((m) => ({ ...m, status: "stopped" }));
    } else {
      patch((m) => ({ ...m, status: "error", error: errorText(err) || "Could not reach the backend." }));
    }
  } finally {
    inflight.delete(chatId);
  }
}
