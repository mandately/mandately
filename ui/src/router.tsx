// The app's routes (TanStack Router): the kit's own page (/kit/states, no sign-in), and the shell with `/`, which opens
// the home view, and a route for each view every screen's folder declares (shell/screens.ts), a part of an address in
// angle brackets as a route parameter (`file` and `path` take the rest, slashes and all). An address that opens another
// (Record's first tab) goes there; a drawer's address is a child of the view it opens over (kit/drawer.tsx).
import * as React from "react";
import { createRootRoute, createRoute, createRouter, Outlet, redirect, useLocation, type AnyRoute } from "@tanstack/react-router";
import { Skeleton } from "@/kit/parts";
import { tokenHash, viewAt } from "@/lib/paths";
import { sessionStore } from "@/lib/session";
import { opening } from "@/lib/speed";
import { declOf, drawers as loaders, homeView, PATHS, VIEWS, type ScreenProps, type ViewDecl } from "@/shell/screens";
import { Shell } from "@/shell/Shell";

const routePath = (path: string) => path.replace(/<(file|path)>/g, "$").replace(/<([a-z]+)>/g, "$$$1");

// each screen's own code, loaded when its address first opens
const DRAWN: Record<string, React.LazyExoticComponent<React.ComponentType<ScreenProps>>> = Object.fromEntries(
  Object.entries(loaders).map(([file, load]) => [file.split("/")[2], React.lazy(load)]));

function ScreenHost({ screen, decl }: { screen: string; decl: ViewDecl }) {
  const { pathname } = useLocation();
  // while the next screen loads, this one is drawn at the next address: it keeps its own view, so it reads nothing for
  // another screen's (Record read its Ledger for a file's page, STK-5473)
  const at = viewAt(pathname, PATHS) || "", [view, setView] = React.useState(at);
  if (at !== view && declOf(at)?.[1].screen === screen) setView(at);
  const Drawn = DRAWN[screen];
  return (
    <React.Suspense fallback={<div aria-busy="true"><Skeleton lines={6} /></div>}>
      <Drawn view={view} decl={decl} screen={screen} />
    </React.Suspense>
  );
}

// the kit's own page, loaded only at its address: it was 42 KB gzipped of every signed-in page's first load (STK-5468)
const States = React.lazy(() => import("@/kit-pages/States").then((m) => ({ default: m.States })));

const root = createRootRoute({ component: Outlet });
const kitStates = createRoute({ getParentRoute: () => root, path: "/kit/states",
  component: () => <React.Suspense fallback={<Skeleton lines={6} />}><States /></React.Suspense> });
// the states page's own addressed drawer (kit/drawer.tsx), so a test drives one on a page of its own
const kitDrawer = createRoute({ getParentRoute: () => kitStates, path: "$item", component: () => null });
const shell = createRoute({ getParentRoute: () => root, id: "shell", component: Shell });
// `/`, the address a stack's link and mand admin's print open: the home view (the team's Overview, a laptop's Issues),
// the token kept. An old `#view=` there went to its new address before the router started (main.tsx).
const home = createRoute({
  getParentRoute: () => shell,
  path: "/",
  beforeLoad: () => {
    const { session, own } = sessionStore.get();
    throw redirect({ to: VIEWS[homeView(session?.mode || "local")].path, hash: tokenHash(own) || undefined, replace: true });
  },
});
const screenRoute = (d: ViewDecl & { screen: string }) => createRoute({
  getParentRoute: () => shell,
  path: routePath(d.path),
  beforeLoad: d.opens ? () => { throw redirect({ to: d.opens, hash: tokenHash(sessionStore.get().own) || undefined, replace: true }); } : undefined,
  component: () => <ScreenHost screen={d.screen} decl={d} />,
});
// A drawer (`drawer` in screen.json) is the child of the view it opens over, so that view's screen stays drawn under it
// and draws the drawer itself; its route draws nothing. Its address is that view's and one part more.
const own = Object.entries(VIEWS).filter(([, d]) => !d.drawer);
const drawn = Object.fromEntries(own.map(([v, d]) => [v, screenRoute(d)]));
const drawers: Record<string, AnyRoute[]> = {};
for (const [v, d] of Object.entries(VIEWS)) {
  if (!d.drawer) continue;
  const over = VIEWS[d.drawer];
  const part = over && d.path.startsWith(`${over.path}/`) ? d.path.slice(over.path.length + 1) : "";
  if (!drawn[d.drawer] || !/^<[a-z]+>$/.test(part)) throw new Error(`${v}: a drawer's address is the address of ${d.drawer} and one part more`);
  (drawers[d.drawer] ||= []).push(createRoute({ getParentRoute: () => drawn[d.drawer!], path: routePath(part), component: () => null }));
}
const screens = own.map(([v]) => (drawers[v] ? drawn[v].addChildren(drawers[v]) : drawn[v]));

export const router = createRouter({ routeTree: root.addChildren([kitStates.addChildren([kitDrawer]), shell.addChildren([home, ...screens])]) });

// each screen's time to content counts from its opening, the page's start for the first (lib/speed.ts); a drawer is
// its screen's view
const screenAt = (pathname: string) => { const d = declOf(viewAt(pathname, PATHS)); return d ? d[1].drawer || d[0] : null; };
opening(screenAt(location.pathname), 0);
router.subscribe("onBeforeNavigate", ({ toLocation }) => opening(screenAt(toLocation.pathname)));

// mand admin's own token stays in the address on every move, as today's page kept it (admin.js `hash`)
router.subscribe("onResolved", () => {
  const own = sessionStore.get().own;
  if (own && !new URLSearchParams(location.hash.slice(1)).get("token")) {
    history.replaceState(history.state, "", `${location.pathname}${location.search}#${tokenHash(own)}`);
  }
});

declare module "@tanstack/react-router" {
  interface Register { router: typeof router }
}
