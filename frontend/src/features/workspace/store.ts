import { chatsApi } from "@/api/chats";
import { projectsApi } from "@/api/projects";
import { newId } from "@/lib/id";
import { createStore, useStore } from "@/lib/store";
import type { Chat, ChatMessages, Message, Project, WorkspaceState } from "./types";

const DEFAULT_PROJECT_NAME = "General";

// Nothing here is saved in the browser. Every page load (refresh, new tab) fetches
// projects and chats from the backend, and a chat's messages when it is opened.
// New projects and chats get their UUIDs here, so the UI can use them before the
// backend answers.

// --- workspace: projects + chats ---------------------------------------------

export const workspaceStore = createStore<WorkspaceState>({ projects: [], chats: {}, status: "loading" });

export const useWorkspaceStatus = () => useStore(workspaceStore, (s) => s.status);
export const useWorkspaceError = () => useStore(workspaceStore, (s) => s.error);
export const useProjects = () => useStore(workspaceStore, (s) => s.projects);
export const useProject = (projectId: string | undefined) =>
  useStore(workspaceStore, (s) => s.projects.find((p) => p.id === projectId));
export const useChats = () => useStore(workspaceStore, (s) => s.chats);
export const useChat = (chatId: string | undefined) =>
  useStore(workspaceStore, (s) => (chatId ? s.chats[chatId] : undefined));

const setProjects = (fn: (items: Project[]) => Project[]) =>
  workspaceStore.set((s) => ({ ...s, projects: fn(s.projects) }));

const setChats = (fn: (chats: Record<string, Chat>) => Record<string, Chat>) =>
  workspaceStore.set((s) => ({ ...s, chats: fn(s.chats) }));

const putChat = (chat: Chat) => setChats((chats) => ({ ...chats, [chat.id]: chat }));

const dropChats = (ids: string[]) => {
  if (!ids.length) return;
  const gone = new Set(ids);
  setChats((chats) => Object.fromEntries(Object.entries(chats).filter(([id]) => !gone.has(id))));
  messagesStore.set((s) => Object.fromEntries(Object.entries(s).filter(([id]) => !gone.has(id))));
};

// --- messages, per chat --------------------------------------------------------

export const messagesStore = createStore<Record<string, ChatMessages>>({});

export const useMessages = (chatId: string | undefined) =>
  useStore(messagesStore, (s) => (chatId ? s[chatId] : undefined));

const setMessages = (chatId: string, fn: (m: ChatMessages) => ChatMessages) =>
  messagesStore.set((s) => {
    const current = s[chatId] ?? { items: [], status: "ready" as const };
    return { ...s, [chatId]: fn(current) };
  });

const nowIso = () => new Date().toISOString();

let loading: Promise<void> | null = null;
const loadingMessages = new Set<string>();

// --- actions ------------------------------------------------------------------

export const workspaceActions = {
  /** Fetches projects and chats; creates a default project if there are none. */
  load(): Promise<void> {
    if (loading) return loading;
    workspaceStore.set((s) => ({ ...s, status: "loading", error: undefined }));
    loading = (async () => {
      try {
        const [projects, chats] = await Promise.all([projectsApi.list(), chatsApi.list()]);
        if (projects.length === 0) projects.push(await projectsApi.create(newId(), DEFAULT_PROJECT_NAME));
        workspaceStore.set(() => ({
          projects,
          chats: Object.fromEntries(chats.map((c) => [c.id, c])),
          status: "ready",
        }));
      } catch (err) {
        workspaceStore.set((s) => ({ ...s, status: "error", error: errorText(err) }));
      } finally {
        loading = null;
      }
    })();
    return loading;
  },

  async createProject(name: string): Promise<Project> {
    const project = await projectsApi.create(newId(), name.trim());
    setProjects((items) => [...items, project]);
    return project;
  },

  /** Renames optimistically; reverts if the backend refuses. */
  async renameProject(projectId: string, name: string): Promise<void> {
    const before = workspaceStore.get().projects.find((p) => p.id === projectId);
    const trimmed = name.trim();
    if (!before || !trimmed || trimmed === before.name) return;
    setProjects((items) => items.map((p) => (p.id === projectId ? { ...p, name: trimmed } : p)));
    try {
      const saved = await projectsApi.rename(projectId, trimmed);
      setProjects((items) => items.map((p) => (p.id === projectId ? saved : p)));
    } catch (err) {
      setProjects((items) => items.map((p) => (p.id === projectId ? before : p)));
      throw err;
    }
  },

  /** The backend deletes the project's chats with it. */
  async deleteProject(projectId: string): Promise<void> {
    await projectsApi.delete(projectId);
    setProjects((items) => items.filter((p) => p.id !== projectId));
    dropChats(Object.values(workspaceStore.get().chats).filter((c) => c.projectId === projectId).map((c) => c.id));
  },

  /**
   * Creates a chat with frontend-generated chat and thread ids. It shows at once;
   * `saved` settles when the backend has stored it (send the first message after that).
   */
  createChat(projectId: string, firstMessage: string): { chat: Chat; saved: Promise<void> } {
    const now = nowIso();
    const chat: Chat = {
      id: newId(),
      threadId: newId(),
      projectId,
      title: titleFrom(firstMessage),
      createdAt: now,
      updatedAt: now,
    };
    putChat(chat);
    messagesStore.set((s) => ({ ...s, [chat.id]: { items: [], status: "ready" } }));
    const saved = chatsApi
      .create({ id: chat.id, projectId, threadId: chat.threadId, title: chat.title })
      .then((stored) => putChat(stored));
    return { chat, saved };
  },

  /** Renames optimistically; reverts if the backend refuses. */
  async renameChat(chatId: string, title: string): Promise<void> {
    const before = workspaceStore.get().chats[chatId];
    const trimmed = title.trim();
    if (!before || !trimmed || trimmed === before.title) return;
    putChat({ ...before, title: trimmed });
    try {
      putChat(await chatsApi.rename(chatId, trimmed));
    } catch (err) {
      putChat(before);
      throw err;
    }
  },

  /** Removes optimistically; puts it back if the backend refuses. */
  async deleteChat(chatId: string): Promise<void> {
    const before = workspaceStore.get().chats[chatId];
    if (!before) return;
    const messages = messagesStore.get()[chatId];
    dropChats([chatId]);
    try {
      await chatsApi.delete(chatId);
    } catch (err) {
      putChat(before);
      if (messages) messagesStore.set((s) => ({ ...s, [chatId]: messages }));
      throw err;
    }
  },

  /** Marks a chat as just used, so it sorts to the top. */
  touchChat(chatId: string) {
    const chat = workspaceStore.get().chats[chatId];
    if (chat) putChat({ ...chat, updatedAt: nowIso() });
  },

  /** Fetches a chat's messages once (again after an error). */
  async loadMessages(chatId: string): Promise<void> {
    const current = messagesStore.get()[chatId];
    if ((current && current.status !== "error") || loadingMessages.has(chatId)) return;
    loadingMessages.add(chatId);
    setMessages(chatId, () => ({ items: [], status: "loading" }));
    try {
      const items = await chatsApi.messages(chatId);
      setMessages(chatId, () => ({
        items: items.map((m) => ({ ...m, status: "done" as const })),
        status: "ready",
      }));
    } catch (err) {
      setMessages(chatId, () => ({ items: [], status: "error", error: errorText(err) }));
    } finally {
      loadingMessages.delete(chatId);
    }
  },

  addMessage(chatId: string, message: Omit<Message, "id">): Message {
    const full: Message = { ...message, id: newId() };
    setMessages(chatId, (m) => ({ ...m, items: [...m.items, full] }));
    return full;
  },

  updateMessage(chatId: string, messageId: string, fn: (m: Message) => Message) {
    setMessages(chatId, (m) => ({ ...m, items: m.items.map((x) => (x.id === messageId ? fn(x) : x)) }));
  },
};

export function errorText(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong.";
}

function titleFrom(text: string): string {
  const line = text.trim().split("\n")[0] ?? "";
  return line.length > 48 ? `${line.slice(0, 47)}…` : line || "New chat";
}
