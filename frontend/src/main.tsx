import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";
import { router } from "@/app/router";
import { showView } from "@/features/display/displayStore";
import "./index.css";

if (import.meta.env.DEV) {
  // Dev helper: push a view into the display panel from the console, e.g. __er.showView({...}).
  Object.assign(window, { __er: { showView } });
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
