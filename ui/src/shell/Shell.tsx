// The shell (the UI kit's plan, STK-4284, "Shell"): the header (Mandately, the team, the rules' state, Go to, you), the banners, the
// menu and the screen. The frame is the same on every screen (STK-5188's Shell board): the header and the menu stay put
// and the page scrolls the window, not a box inside it, so find in page, back and forward and the keys keep working; on
// a wide screen the menu sits under the header and scrolls on its own only when it is taller than the window, and on a
// phone it is a drawer behind Menu: it slides in over the page above a scrim, holds the focus while open, and closes on
// a tap on the scrim, on Esc and on a pick, the focus back on Menu, the page under it left where it was (STK-5638). The
// screen's frame keeps what the tests wait on: `[data-main][data-shown='<view>']`, the view as today's page names it. One place for a session that ended (the sign-in, the address kept), one for a screen that
// broke (the error boundary), and the push (/api/events) started once signed in on the stack.
import * as React from "react";
import { Dialog as BaseDialog } from "@base-ui/react/dialog";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Outlet, useLocation, useNavigate } from "@tanstack/react-router";
import { Button } from "@/kit/controls";
import { Hint, Skeleton, Status } from "@/kit/parts";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { startEvents } from "@/lib/events";
import { pathOf, tokenHash, viewAt } from "@/lib/paths";
import { useRevealFromAddress } from "@/lib/reveal";
import { signedIn, useSession } from "@/lib/session";
import { applyTheme, localTheme } from "@/lib/theme";
import { banners, isState, Problems, StatePill, Team, type State, type Watch } from "./Bar";
import { FirstRunNote } from "./FirstRun";
import { GoTo } from "./GoTo";
import { Menu } from "./Menu";
import { declOf, homeView, itemOf, PATHS, screenView, VIEWS } from "./screens";
import { SignIn } from "./SignIn";
import { Who } from "./Who";

// a phone: under the theme's `wide` breakpoint (src/theme.css, today's 760 px fold), read from the theme itself
const PHONE = () => `(width < ${getComputedStyle(document.documentElement).getPropertyValue("--breakpoint-wide").trim()})`;
// what a phone reads and changes elsewhere: the settings menu's areas, and Record (its place: Reports)
const READ_HERE = ["Settings", "Setup", "Company", "Flows", "Record"];

/** The header's height, kept in `--shell-top` on the page's root: the menu sits under it, and the window's scroll
 *  stops below it (src/theme.css `scroll-padding-top`). Its banners make it taller or shorter at any time. */
function useShellTop(): React.RefObject<HTMLElement | null> {
  const head = React.useRef<HTMLElement>(null);
  React.useLayoutEffect(() => {
    const el = head.current;
    if (!el) return;
    const root = document.documentElement;
    const set = () => root.style.setProperty("--shell-top", `${el.getBoundingClientRect().height}px`);
    set();
    const seen = new ResizeObserver(set);
    seen.observe(el);
    return () => { seen.disconnect(); root.style.setProperty("--shell-top", ""); };   // an empty value removes it
  }, []);
  return head;
}

function usePhone(): boolean {
  const [phone, setPhone] = React.useState(() => window.matchMedia?.(PHONE()).matches ?? false);
  React.useEffect(() => {
    const m = window.matchMedia?.(PHONE());
    if (!m) return;
    const on = () => setPhone(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return phone;
}

class Boundary extends React.Component<{ children: React.ReactNode; at: string }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidUpdate(prev: { at: string }) { if (prev.at !== this.props.at && this.state.error) this.setState({ error: null }); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="studio grid gap-card" data-broke="">
        <h1 className="m-0 text-heading" tabIndex={-1} data-page-heading="">This screen could not draw</h1>
        <Status tone="bad">{this.state.error.message}</Status>
        <p className="m-0 text-muted">The menu and the other screens still work.</p>
        <Button className="justify-self-start" onClick={() => location.reload()}>Reload the page</Button>
      </div>
    );
  }
}

export function Shell() {
  const s = useSession();
  useRevealFromAddress();                          // Go to's setting, opened and in view wherever a fold keeps it
  const session = s.session!;
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const phone = usePhone();
  const head = useShellTop();
  // the phone's drawer, open at the address it opened on: any move (a pick, Back, a link) or a window grown wide closes it
  const [menuAt, setMenuAt] = React.useState<string | null>(null);
  const menuOpen = phone && menuAt === location.pathname;
  const setMenuOpen = (open: boolean) => setMenuAt(open ? location.pathname : null);
  const menuButton = React.useRef<HTMLButtonElement>(null);
  const on = signedIn(s) && !(session.mode === "local" && !s.own);
  const team = session.mode === "team";
  const keep = tokenHash(s.own);
  const view = viewAt(location.pathname, PATHS);
  const home = homeView(session.mode);

  const counts = useQuery({ queryKey: ["/api/counts"], queryFn: () => api<{ counts: Record<string, number | string | null> }>("/api/counts"), enabled: on });
  const state = useQuery({ queryKey: ["/api/state"], queryFn: () => api<State & { files: { path: string }[] }>("/api/state"), enabled: on });
  const watch = useQuery({ queryKey: ["/api/watch"], queryFn: () => api<Watch>("/api/watch"), enabled: on && team });

  React.useEffect(() => {                          // the push, while signed in on the stack (or a laptop pointed at it)
    if (!on || !team) return;
    return startEvents(client);
  }, [on, team, client]);
  React.useEffect(() => {                          // a new sign-in: the person's theme, and every read as them
    if (!on) return;
    applyTheme(team ? session.theme || "system" : localTheme());
    void client.invalidateQueries();
  }, [on]);                                        // eslint-disable-line react-hooks/exhaustive-deps
  const first = React.useRef(true);
  const shown = screenView(view) ?? location.pathname;    // a drawer opening on a screen is no new screen
  React.useEffect(() => {                          // each new screen: the header read again, its heading focused
    if (first.current) { first.current = false; return; }
    if (on && team) void client.invalidateQueries({ queryKey: ["/api/watch"] });
    let tries = 0;
    const focus = () => {
      const h = document.querySelector<HTMLElement>("[data-main] [data-page-heading]");
      if (h) h.focus({ preventScroll: false });
      else if (tries++ < 30) requestAnimationFrame(focus);
      else document.querySelector<HTMLElement>("[data-main]")?.focus();
    };
    requestAnimationFrame(focus);
  }, [shown]);                                     // eslint-disable-line react-hooks/exhaustive-deps

  const go = (path: string) => void navigate({ to: path, hash: keep || undefined });
  // the area, or the item, of the menu item a view is drawn under (a section's, a file's, a drawer's) that a phone reads
  // only; an issue page is a phone's own
  const placed = view?.startsWith("issue:") ? null : VIEWS[itemOf(view) || ""]?.menu;
  const readHere = placed ? [placed.area, placed.label].find((n) => READ_HERE.includes(n)) : undefined;
  const files = (state.data?.files || []).map((f) => f.path);
  const said = on ? banners(session, watch.data, state.data) : [];
  // the first run's note on top of a screen that says what fills it (shell.js `firstNote`): not on an issue or a file page
  const decl = view && !view.startsWith("issue:") && !view.startsWith("file:") ? declOf(view) : null;
  const fills = decl ? decl[1].fills || (decl[1].drawer ? VIEWS[decl[1].drawer]?.fills : undefined) : undefined;
  const firstRun = on && team && watch.data?.first && fills && decl ? { view: decl[1].drawer || decl[0], fills } : null;
  const setup = Object.entries(VIEWS).find(([, d]) => d.setupHome && d.menu);
  const menu = counts.isPending ? <div className="p-card"><Skeleton lines={8} /></div>
    : <Menu view={view} counts={counts.data?.counts ?? null} phone={phone} go={(p) => { setMenuOpen(false); go(p); }} />;

  return (
    <div className="app min-h-screen bg-page text-text">
      <a href="#main" className="skip sr-only z-50 rounded-control border border-solid border-border bg-card px-control-x py-control-y focus:not-sr-only focus:absolute focus:left-card focus:top-stack">Skip to the page</a>
      <header ref={head} className="top sticky top-0 z-30 border-0 border-b border-solid border-border bg-card">
        <div className="bar relative flex min-w-0 items-center gap-x-gap gap-y-gap px-card py-stack wide:gap-x-card wide:px-card-wide">
          <a href={pathOf(home, PATHS) || "/"} data-home="" className="brand flex shrink-0 items-center gap-gap font-heading text-subheading font-medium text-text no-underline"
            onClick={(e) => { e.preventDefault(); const p = pathOf(home, PATHS); if (p) go(p); }}>
            <img src="/favicon.svg" alt="" className="size-card-wide" /><span className="max-wide:sr-only">Mandately</span>
          </a>
          <Team session={session} watch={watch.data} state={state.data} />
          {on ? <StatePill watch={team ? watch.data : undefined} states={said.filter(isState)}
            problems={said.filter((b) => !isState(b))} /> : null}
          {on ? <GoTo files={files} issueLink={session.issue_link} home={home} keep={keep} phone={phone} /> : <span className="grow" />}
          {on && team && session.person ? <Who me={session.person} /> : null}
          {on && phone ? (
            <Button ref={menuButton} className="menu-btn" data-menu="" aria-controls="side" aria-expanded={menuOpen}
              onClick={() => setMenuOpen(!menuOpen)}>Menu</Button>
          ) : null}
        </div>
        {on ? <Problems problems={said.filter((b) => !isState(b))} /> : null}
      </header>
      <div className={cn("layout grid min-w-0", on && "wide:grid-cols-[var(--spacing-menu)_minmax(0,1fr)]", menuOpen && "menu-open")}>
        {on && !phone ? (
          <div className="menu-col sticky top-[var(--shell-top,0)] h-[calc(100dvh-var(--shell-top,0))] self-start overflow-y-auto overscroll-contain border-0 border-r border-solid border-border">
            {menu}
          </div>
        ) : null}
        <main id="main" className="main grid min-w-0 content-start gap-card px-card pt-card-wide pb-section outline-none wide:px-card-wide"
          data-main="" data-shown={on ? view ?? undefined : undefined} tabIndex={-1}>
          {session.mode === "local" && !s.own ? (
            <Status tone="bad">This address has no token. Open the address mand admin printed in your terminal.</Status>
          ) : !on ? (
            <SignIn key={s.ended?.error || "first"} session={session} error={s.ended?.error} scenario={s.ended?.scenario} />
          ) : (
            <>
              {firstRun ? <FirstRunNote view={firstRun.view} fills={firstRun.fills} missing={watch.data?.missing} home={setup?.[1].menu?.label}
                onOpen={setup ? () => { const p = pathOf(setup[0], PATHS); if (p) go(p); } : undefined} /> : null}
              {phone && readHere ? (
                <Hint className="phone-note" data-phone-note="">Read {readHere} here. Change it on a wider screen: a phone shows the daily part, Inbox, Overview and the issue page.</Hint>
              ) : null}
              <Boundary at={location.pathname}><Outlet /></Boundary>
            </>
          )}
        </main>
      </div>
      {on && phone ? (
        <BaseDialog.Root open={menuOpen} onOpenChange={setMenuOpen}>
          <BaseDialog.Portal keepMounted>{/* the menu kept while closed: a swap holds on this screen, its counts stay */}
            <BaseDialog.Backdrop data-menu-scrim="" className="scrim fixed inset-0 z-40 bg-scrim transition-opacity data-starting-style:opacity-0 data-ending-style:opacity-0" />
            <BaseDialog.Popup finalFocus={menuButton} aria-label="Menu" data-menu-drawer=""
              className={cn("drawer menu-drawer fixed top-0 bottom-0 left-0 z-50 w-menu max-w-full overflow-y-auto overscroll-contain",
                "border-0 border-r border-solid border-border bg-card text-text shadow-overlay",
                "transition-transform data-starting-style:-translate-x-full data-ending-style:-translate-x-full")}>
              {menu}
            </BaseDialog.Popup>
          </BaseDialog.Portal>
        </BaseDialog.Root>
      ) : null}
    </div>
  );
}
