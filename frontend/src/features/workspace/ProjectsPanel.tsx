import {
  AlertCircle,
  ChevronRight,
  FolderPlus,
  Loader2,
  MessageSquare,
  PanelLeftClose,
  Pencil,
  Plus,
  Settings,
  SquarePen,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { NavLink, useNavigate, useParams } from "react-router";
import { IconButton } from "@/app/ui";
import { cn } from "@/lib/cn";
import { errorText, useChats, useProjects, useWorkspaceStatus, workspaceActions } from "./store";
import type { Chat, Project } from "./types";

export function ProjectsPanel({ onCollapse }: { onCollapse: () => void }) {
  const projects = useProjects();
  const status = useWorkspaceStatus();
  const chats = useChats();
  const { projectId, chatId } = useParams();
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /** Runs a project action, showing its error in the panel. */
  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const chatsByProject = useMemo(() => {
    const map = new Map<string, Chat[]>();
    for (const chat of Object.values(chats)) {
      const list = map.get(chat.projectId) ?? [];
      list.push(chat);
      map.set(chat.projectId, list);
    }
    for (const list of map.values()) list.sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt));
    return map;
  }, [chats]);

  const currentProjectId = projectId ?? projects[0]?.id;

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3">
        <div className="grid size-7 place-items-center rounded-md bg-accent text-accent-fg">
          <TrendingUp className="size-4" />
        </div>
        <span className="flex-1 truncate text-sm font-semibold">EquityResearch AI</span>
        <IconButton label="Hide projects panel" onClick={onCollapse}>
          <PanelLeftClose className="size-4" />
        </IconButton>
      </header>

      <div className="p-3">
        <button
          type="button"
          disabled={!currentProjectId}
          onClick={() => currentProjectId && navigate(`/projects/${currentProjectId}`)}
          className="flex w-full items-center gap-2 rounded-lg border bg-bg px-3 py-2 text-sm font-medium transition-colors hover:bg-surface-2"
        >
          <SquarePen className="size-4 text-muted" />
          New chat
        </button>
      </div>

      <div className="flex items-center justify-between px-4 pt-1 pb-1">
        <span className="text-xs font-medium tracking-wide text-muted uppercase">Projects</span>
        <IconButton
          label="New project"
          className="size-7"
          disabled={status !== "ready" || creating}
          onClick={() => setAdding(true)}
        >
          <FolderPlus className="size-4" />
        </IconButton>
      </div>

      <nav className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
        {error && (
          <div role="alert" className="mx-1 mb-2 flex items-start gap-2 rounded-md border border-danger/40 px-2 py-1.5 text-xs text-danger">
            <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
            <span className="flex-1">{error}</span>
            <button type="button" aria-label="Dismiss" onClick={() => setError(null)}>
              <X className="size-3.5" />
            </button>
          </div>
        )}
        {status === "loading" && (
          <p className="flex items-center gap-2 px-3 py-2 text-xs text-muted">
            <Loader2 className="size-3.5 animate-spin" /> Loading…
          </p>
        )}
        {adding && (
          <NameInput
            placeholder="Project name"
            onSubmit={(name) => {
              setAdding(false);
              if (!name) return;
              setCreating(true);
              void run(async () => {
                const project = await workspaceActions.createProject(name);
                navigate(`/projects/${project.id}`);
              }).finally(() => setCreating(false));
            }}
          />
        )}
        {creating && (
          <p className="flex items-center gap-2 px-3 py-1.5 text-xs text-muted">
            <Loader2 className="size-3.5 animate-spin" /> Creating project…
          </p>
        )}
        {projects.map((project) => (
          <ProjectItem
            key={project.id}
            project={project}
            chats={chatsByProject.get(project.id) ?? []}
            active={project.id === currentProjectId}
            activeChatId={chatId}
            canDelete={projects.length > 1}
            run={run}
          />
        ))}
      </nav>

      <footer className="border-t p-2">
        <NavLink
          to="/settings"
          className={({ isActive }) =>
            cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors hover:bg-surface-2",
              isActive ? "bg-surface-2 font-medium" : "text-muted",
            )
          }
        >
          <Settings className="size-4" />
          Settings
        </NavLink>
      </footer>
    </div>
  );
}

function ProjectItem({
  project,
  chats,
  active,
  activeChatId,
  canDelete,
  run,
}: {
  project: Project;
  chats: Chat[];
  active: boolean;
  activeChatId?: string;
  canDelete: boolean;
  run: (action: () => Promise<unknown>) => Promise<void>;
}) {
  const [expanded, setExpanded] = useState(true);
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const navigate = useNavigate();

  if (renaming) {
    return (
      <NameInput
        initial={project.name}
        onSubmit={(name) => {
          setRenaming(false);
          if (name) void run(() => workspaceActions.renameProject(project.id, name));
        }}
      />
    );
  }

  return (
    <div>
      <div
        className={cn(
          "group flex items-center gap-1 rounded-md pr-1 transition-colors hover:bg-surface-2",
          active && !activeChatId && "bg-surface-2",
          deleting && "pointer-events-none opacity-50",
        )}
      >
        <button
          type="button"
          aria-label={expanded ? "Collapse" : "Expand"}
          onClick={() => setExpanded(!expanded)}
          className="grid size-7 place-items-center text-muted"
        >
          <ChevronRight className={cn("size-3.5 transition-transform", expanded && "rotate-90")} />
        </button>
        <NavLink to={`/projects/${project.id}`} end className="min-w-0 flex-1 truncate py-1.5 text-sm font-medium">
          {project.name}
        </NavLink>
        <div className="flex opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
          <IconButton label="New chat in project" className="size-6" onClick={() => navigate(`/projects/${project.id}`)}>
            <Plus className="size-3.5" />
          </IconButton>
          <IconButton label="Rename project" className="size-6" onClick={() => setRenaming(true)}>
            <Pencil className="size-3.5" />
          </IconButton>
          {canDelete && (
            <IconButton
              label="Delete project"
              className="size-6 hover:text-danger"
              onClick={() => {
                if (!confirm(`Delete "${project.name}" and its ${chats.length} chat(s)?`)) return;
                setDeleting(true);
                void run(async () => {
                  await workspaceActions.deleteProject(project.id);
                  if (active) navigate("/");
                }).finally(() => setDeleting(false));
              }}
            >
              <Trash2 className="size-3.5" />
            </IconButton>
          )}
        </div>
      </div>

      {expanded && (
        <ul className="mt-0.5 ml-3.5 space-y-0.5 border-l pl-2">
          {chats.length === 0 && <li className="px-2 py-1 text-xs text-muted">No chats yet</li>}
          {chats.map((chat) => (
            <li key={chat.id} className="group relative">
              <NavLink
                to={`/projects/${project.id}/chats/${chat.id}`}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-md py-1.5 pr-8 pl-2 text-sm transition-colors hover:bg-surface-2",
                    isActive ? "bg-accent-soft font-medium text-fg" : "text-muted",
                  )
                }
              >
                <MessageSquare className="size-3.5 shrink-0" />
                <span className="truncate">{chat.title}</span>
              </NavLink>
              <IconButton
                label="Delete chat"
                className="absolute top-1/2 right-1 size-6 -translate-y-1/2 opacity-0 group-hover:opacity-100 hover:text-danger focus-visible:opacity-100"
                onClick={() => {
                  if (chat.id === activeChatId) navigate(`/projects/${project.id}`);
                  void run(() => workspaceActions.deleteChat(chat.id));
                }}
              >
                <Trash2 className="size-3.5" />
              </IconButton>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function NameInput({
  initial = "",
  placeholder,
  onSubmit,
}: {
  initial?: string;
  placeholder?: string;
  onSubmit: (name: string) => void;
}) {
  const [value, setValue] = useState(initial);
  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    onSubmit(value.trim());
  };
  return (
    <form onSubmit={submit} className="px-1 py-0.5">
      <input
        autoFocus
        value={value}
        placeholder={placeholder}
        onChange={(e) => setValue(e.target.value)}
        onBlur={() => submit()}
        onKeyDown={(e) => e.key === "Escape" && onSubmit("")}
        className="w-full rounded-md border bg-bg px-2 py-1.5 text-sm outline-none focus:border-accent"
      />
    </form>
  );
}
