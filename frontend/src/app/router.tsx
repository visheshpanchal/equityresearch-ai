import { createBrowserRouter } from "react-router";
import { ChatPage } from "@/features/chat/ChatPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { AppLayout } from "./AppLayout";
import { HomeRedirect, NotFound, RouteError } from "./pages";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <HomeRedirect /> },
      { path: "projects/:projectId", element: <ChatPage /> },
      { path: "projects/:projectId/chats/:chatId", element: <ChatPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);
