# EquityResearch AI — Frontend

React 19 + TypeScript + Tailwind CSS v4 + React Router (data mode), built with Vite.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173  (proxies /api/* → http://localhost:8000)
npm run build      # typecheck + production build
```

Point the proxy elsewhere with `BACKEND_URL=http://host:port npm run dev` (see `.env.example`).

## Layout

Three panels, all in `src/app/AppLayout.tsx`:

| Panel  | Component                                   | Purpose                                         |
| ------ | ------------------------------------------- | ----------------------------------------------- |
| Left   | `features/workspace/ProjectsPanel.tsx`      | Projects and their chats, settings link         |
| Middle | route outlet (`features/chat/ChatPage.tsx`) | Conversation with the agent (questions/actions) |
| Right  | `features/display/DisplayPanel.tsx`         | Agent's display view (tables for now)           |

Side panels collapse on desktop (remembered) and become drawers below 1024px.

## Routes

| Path                                  | Screen                    |
| ------------------------------------- | ------------------------- |
| `/`                                   | Redirects to first project |
| `/projects/:projectId`                | New chat in a project     |
| `/projects/:projectId/chats/:chatId`  | Existing chat             |
| `/settings`                           | Theme (light / dark)      |

## Structure

```
src/
  api/          backend calls (chat SSE client)
  app/          layout shell, router, shared UI
  features/
    chat/       chat page, composer, messages, streaming service
    display/    right panel + table view (displayStore drives it)
    settings/   settings page, theme
    workspace/  projects (from API) + chats (localStorage for now)
  lib/          SSE parser, store helper, utils
```

## Backend contract used

Projects (`src/api/projects.ts`, camelCase JSON `{ id, name, createdAt, updatedAt }`):

| Call                     | Endpoint                    |
| ------------------------ | --------------------------- |
| `projectsApi.list()`     | `GET /projects`             |
| `projectsApi.create()`   | `POST /projects` `{name}`   |
| `projectsApi.get()`      | `GET /projects/{id}`        |
| `projectsApi.rename()`   | `PATCH /projects/{id}` `{name}` |
| `projectsApi.delete()`   | `DELETE /projects/{id}`     |

Projects load on startup; if the backend has none, a "General" project is created. Rename is optimistic and
reverts on failure; errors show at the top of the projects panel.

Chat: `POST /chat/stream` with `{ message, thread_id }` → SSE events `start {thread_id}`, `token "<text>"`,
`error {message}`, `end {thread_id}`. The returned `thread_id` is saved on the chat so follow-ups continue the
same conversation.

## Not yet backed by the API

- Chats and message history still live in `localStorage` (`er.workspace.v1`), linked to backend project ids.
  Chats saved under old local project ids are moved into the first project on load.
- The display panel is driven by `showView()` in `features/display/displayStore.ts`. Nothing calls it yet;
  wire it to an agent event (e.g. a `view` SSE event). In dev you can try it from the console:
  `__er.showView({ kind: "table", id: "x", title: "Demo", columns: [{ key: "a", label: "A" }], rows: [{ a: 1 }] })`.
