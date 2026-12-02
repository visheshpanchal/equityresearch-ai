import type { Chat } from "@/api/chats";
import type { Project } from "@/api/projects";

export type { Chat, Project };

export type Role = "user" | "assistant";
export type MessageStatus = "streaming" | "done" | "error" | "stopped";

export interface Message {
  id: string;
  role: Role;
  content: string;
  status: MessageStatus;
  error?: string;
}

export type LoadStatus = "loading" | "ready" | "error";

/** Projects and chats, fetched from the backend on every page load. */
export interface WorkspaceState {
  projects: Project[];
  chats: Record<string, Chat>;
  status: LoadStatus;
  error?: string;
}

/** One chat's messages, fetched when the chat is opened. */
export interface ChatMessages {
  items: Message[];
  status: LoadStatus;
  error?: string;
}
