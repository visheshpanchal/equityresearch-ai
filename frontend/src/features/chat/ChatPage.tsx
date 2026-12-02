import { Loader2, PanelLeftOpen, PanelRightOpen } from "lucide-react";
import { useEffect } from "react";
import { Navigate, useNavigate, useParams } from "react-router";
import { useLayout } from "@/app/AppLayout";
import { ProjectsGate } from "@/app/pages";
import { IconButton } from "@/app/ui";
import { useChat, useMessages, useProject, workspaceActions } from "@/features/workspace/store";
import { sendMessage, stopStreaming } from "./chatService";
import { Composer } from "./Composer";
import { EmptyChat } from "./EmptyChat";
import { MessageList } from "./MessageList";

/** Middle panel: the conversation with the agent. */
export function ChatPage() {
  return (
    <ProjectsGate>
      <ChatView />
    </ProjectsGate>
  );
}

function ChatView() {
  const { projectId, chatId } = useParams();
  const project = useProject(projectId);
  const chat = useChat(chatId);
  const messages = useMessages(chat?.id);
  const navigate = useNavigate();

  // Messages live on the backend: fetch them when the chat is opened.
  useEffect(() => {
    if (chat) void workspaceActions.loadMessages(chat.id);
  }, [chat?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!project) return <Navigate to="/" replace />;
  if (chatId && (!chat || chat.projectId !== project.id)) return <Navigate to={`/projects/${project.id}`} replace />;

  const items = messages?.items ?? [];
  const loadingMessages = !!chat && messages?.status !== "ready" && messages?.status !== "error";
  const streaming = items.at(-1)?.status === "streaming";

  const handleSend = (text: string) => {
    if (chat) {
      if (messages?.status === "ready") void sendMessage(chat.id, text);
      return;
    }
    const { chat: created, saved } = workspaceActions.createChat(project.id, text);
    navigate(`/projects/${project.id}/chats/${created.id}`);
    void sendMessage(created.id, text, saved);
  };

  return (
    <div className="flex h-full flex-col">
      <PanelHeader title={chat?.title ?? "New chat"} subtitle={project.name} />

      {loadingMessages ? (
        <div className="flex flex-1 items-center justify-center gap-2 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" />
          Loading messages…
        </div>
      ) : chat && messages?.status === "error" ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 p-6 text-center">
          <p className="text-sm text-danger">Couldn't load this chat: {messages.error}</p>
          <button
            type="button"
            onClick={() => void workspaceActions.loadMessages(chat.id)}
            className="rounded-lg border bg-surface px-3 py-1.5 text-sm font-medium hover:bg-surface-2"
          >
            Try again
          </button>
        </div>
      ) : items.length > 0 ? (
        <MessageList messages={items} />
      ) : (
        <EmptyChat projectName={project.name} onPick={handleSend} />
      )}

      <div className="mx-auto w-full max-w-3xl px-4 pb-4">
        <Composer
          key={chat?.id ?? `new-${project.id}`}
          streaming={streaming || loadingMessages}
          onSend={handleSend}
          onStop={() => chat && stopStreaming(chat.id)}
        />
        <p className="mt-2 text-center text-xs text-muted">
          AI-generated research can be wrong. Verify figures before acting on them.
        </p>
      </div>
    </div>
  );
}

export function PanelHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  const { leftOpen, rightOpen, toggleLeft, toggleRight } = useLayout();
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b bg-surface/60 px-3 backdrop-blur">
      {!leftOpen && (
        <IconButton label="Show projects panel" onClick={toggleLeft}>
          <PanelLeftOpen className="size-4" />
        </IconButton>
      )}
      <div className="min-w-0 flex-1 px-1">
        <h1 className="truncate text-sm font-semibold">{title}</h1>
        {subtitle && <p className="truncate text-xs text-muted">{subtitle}</p>}
      </div>
      {!rightOpen && (
        <IconButton label="Show display panel" onClick={toggleRight}>
          <PanelRightOpen className="size-4" />
        </IconButton>
      )}
    </header>
  );
}
