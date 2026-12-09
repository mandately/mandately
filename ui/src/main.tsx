import * as React from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import "./theme.css";
import { queryClient } from "@/lib/query";
import { oldAddress, tokenHash } from "@/lib/paths";
import { sessionStore, type Session } from "@/lib/session";
import { applyTheme, localTheme } from "@/lib/theme";
import { router } from "@/router";
import { Toasts } from "@/kit/overlays";
import { PATHS } from "@/shell/screens";

// The start (admin.js `start`): mand admin's own token from the address it printed, who is signed in, the person's
// theme, and an old address (`#view=`, `#file=`, `#list=`) sent to its new one, the token kept.
async function start() {
  const own = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  sessionStore.setOwn(own);
  let session: Session = { mode: "local" };
  if (!location.pathname.startsWith("/kit/")) {
    try {
      const r = await fetch("/api/session", { credentials: "same-origin", headers: { "X-Mand-Token": own } });
      session = await r.json();
    } catch { /* mand admin's own page, which reads no stack */ }
  }
  sessionStore.started(session);
  if (session.mode === "local") applyTheme(localTheme());
  else if (session.signed_in) applyTheme(session.theme || "system");
  const to = oldAddress(location.hash, session.paths || PATHS);
  if (to) history.replaceState(null, "", to + (own ? `#${tokenHash(own)}` : ""));
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <Toasts>
          <RouterProvider router={router} />
        </Toasts>
      </QueryClientProvider>
    </React.StrictMode>,
  );
}
void start();
