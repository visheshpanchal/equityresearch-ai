import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { isRouteErrorResponse, Link, Navigate, useRouteError } from "react-router";
import { useProjects, useWorkspaceError, useWorkspaceStatus, workspaceActions } from "@/features/workspace/store";

export function HomeRedirect() {
  return (
    <ProjectsGate>
      <FirstProject />
    </ProjectsGate>
  );
}

function FirstProject() {
  const first = useProjects()[0];
  return first ? <Navigate to={`/projects/${first.id}`} replace /> : null;
}

/** Renders children once projects and chats have loaded; shows loading / error otherwise. */
export function ProjectsGate({ children }: { children: ReactNode }) {
  const status = useWorkspaceStatus();
  const error = useWorkspaceError();
  if (status === "loading") {
    return (
      <div className="flex h-full items-center justify-center gap-2 text-sm text-muted">
        <Loader2 className="size-4 animate-spin" />
        Loading workspace…
      </div>
    );
  }
  if (status === "error") {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
        <h1 className="text-lg font-semibold">Couldn't load projects</h1>
        <p className="max-w-sm text-sm text-muted">{error}</p>
        <button
          type="button"
          onClick={() => void workspaceActions.load()}
          className="mt-2 rounded-lg border bg-surface px-3 py-1.5 text-sm font-medium hover:bg-surface-2"
        >
          Try again
        </button>
      </div>
    );
  }
  return <>{children}</>;
}

export function NotFound() {
  return <Centered title="Page not found" body="That page doesn't exist." />;
}

export function RouteError() {
  const error = useRouteError();
  const body = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error
      ? error.message
      : "Unexpected error.";
  return <Centered title="Something went wrong" body={body} />;
}

function Centered({ title, body }: { title: string; body: string }) {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
      <h1 className="text-lg font-semibold">{title}</h1>
      <p className="text-sm text-muted">{body}</p>
      <Link to="/" className="mt-2 text-sm text-accent underline underline-offset-2">
        Go home
      </Link>
    </div>
  );
}
