// A side drawer for one item's detail, with its own address (16_ui_kit.md "Clicks": a click that picks an item for its
// detail, a project, an agent, a connection, a loop): a link opens it and pushes its address, so Back closes it, a
// reload keeps it and a link to it opens it; the screen under it stays drawn and scrolled where it was; Close (or
// Escape, or the veil) closes it, and focus goes back to what opened it, or to the screen's heading when it came by a
// link. On a phone it is a sheet over the whole page.
//
// A screen declares the drawer as a view of its own in screen.json, its address the address of the view it opens over
// and one part more, `"area:loops:<loop>": { "path": "/flows/loops/<loop>", "drawer": "area:loops" }`, and the same
// address in its module's `Screen.paths`; the router draws it as that view's child, so the screen stays drawn (router.tsx).
// A pick whose detail is a screen of its own (an issue, a project) opens its own page instead; a drawer is for a quick
// detail. It floats over the page, portalled to the body, its root `[data-drawer="<name>"]` (`agent`, `role`,
// `connection`, `loop`): a test reads what it holds there, and the frames check it as a second root beside
// `[data-main]` (tests/stack_page.py).
import * as React from "react";
import { Dialog as BaseDialog } from "@base-ui/react/dialog";
import { useLocation, useNavigate, useRouter } from "@tanstack/react-router";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";
import { REST, tokenHash } from "@/lib/paths";
import { useSession } from "@/lib/session";
import { Button } from "./controls";
import type { Hooks } from "./parts";

/** An addressed drawer as a screen holds it: the item its address names (null while closed), and how to open and close
 *  it. `useDrawer` gives one from the address; a story gives one of its own. */
export type DrawerAt = {
  item: string | null;
  /** the item's address, mand admin's token kept, for a link a person can also open in a new tab */
  href: (item: string) => string;
  open: (item: string, from?: HTMLElement | null) => void;
  close: () => void;
  /** where focus goes when it closes: what opened it, else the screen's heading */
  back: () => HTMLElement | null;
};

const PART = /^(.*)\/<([a-z]+)>$/;

function parts(path: string): { under: string; nested: boolean } {
  const m = PART.exec(path);
  if (!m) throw new Error(`a drawer's address ends with its item: ${path}`);
  return { under: m[1], nested: REST.has(m[2]) };
}

/** The item a drawer's address `path` names at `pathname`, or null: one part, or for `file` and `path` the rest of the
 *  address, slashes and all (`/agents/roles/<file>`, a nested role). */
export function drawerItem(path: string, pathname: string): string | null {
  const { under, nested } = parts(path);
  const rest = pathname.startsWith(`${under}/`) ? pathname.slice(under.length + 1) : "";
  return rest && (nested || !rest.includes("/")) ? rest.split("/").map(decodeURIComponent).join("/") : null;
}

/** An item's address in a drawer's `path`, the other way of `drawerItem`. */
export function drawerAt(path: string, item: string): string {
  const { under, nested } = parts(path);
  return `${under}/${(nested ? item.split("/") : [item]).map(encodeURIComponent).join("/")}`;
}

/** The drawer at `path`, its address with the item as its last part (`/flows/loops/<loop>`, PATHS of its view). */
export function useDrawer(path: string): DrawerAt {
  const { under } = parts(path);
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const router = useRouter();
  const keep = tokenHash(useSession().own) || undefined;
  const item = drawerItem(path, pathname);
  const opener = React.useRef<HTMLElement | null>(null);
  const here = React.useRef(false);                    // opened on this page: closing goes Back, where it came from
  React.useEffect(() => { if (item === null) here.current = false; }, [item]);
  const at = (it: string) => drawerAt(path, it);
  return {
    item,
    href: (it) => `${at(it)}${keep ? `#${keep}` : ""}`,
    open: (it, from) => {
      if (item === null) opener.current = from ?? (document.activeElement as HTMLElement | null);
      const again = item !== null;                     // from one item to another: Back still closes it
      here.current = true;
      void navigate({ to: at(it), hash: keep, resetScroll: false, replace: again });
    },
    close: () => {
      if (here.current) { here.current = false; router.history.back(); return; }
      void navigate({ to: under, hash: keep, resetScroll: false, replace: true });
    },
    back: () => (opener.current?.isConnected ? opener.current
      : document.querySelector<HTMLElement>("[data-main] [data-page-heading]")),
  };
}


/** What opens an item's drawer: a real link to its address (a new tab opens it there), opening it in place on a plain
 *  click. Today's list buttons keep their hooks on it; `aria-current` says which item is open. */
export function DrawerLink({ drawer, item, className, children, ...rest }: Hooks & {
  drawer: DrawerAt; item: string; className?: string; children: React.ReactNode; "aria-label"?: string; title?: string;
}) {
  return (
    <a href={drawer.href(item)} aria-current={drawer.item === item ? "true" : undefined} className={className} {...rest}
      onClick={(e) => {
        if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        drawer.open(item, e.currentTarget);
      }}><InLink.Provider value>{children}</InLink.Provider></a>
  );
}

type Words = React.ReactNode | ((item: string) => React.ReactNode);
const said = (w: Words, item: string) => (typeof w === "function" ? w(item) : w);

/** The drawer: its kicker, its title and what it is, the item's detail, and Close. Each is drawn for the item open, or
 *  the last one while it slides away, so it never empties as it closes. `wide` for a detail of several columns. */
export function DetailDrawer({ drawer, name, kicker, title, about, children, wide, className, ...rest }: Hooks & {
  drawer: DrawerAt;
  /** what it shows, its root hook `data-drawer` (`project`, `agent`) */
  name: string;
  kicker?: Words; title: (item: string) => string; about?: Words; children: (item: string) => React.ReactNode;
  wide?: boolean; className?: string;
}) {
  const [last, setLast] = React.useState(drawer.item);
  if (drawer.item !== null && drawer.item !== last) setLast(drawer.item);
  const item = drawer.item ?? last;
  const heading = item === null ? "" : title(item);
  const closer = React.useRef<HTMLButtonElement>(null);       // it opens on Close, whatever its header links to
  return (
    <BaseDialog.Root open={drawer.item !== null} onOpenChange={(o) => { if (!o) drawer.close(); }}>
      <BaseDialog.Portal>
        <BaseDialog.Backdrop className="scrim fixed inset-0 z-40 bg-scrim transition-opacity data-starting-style:opacity-0 data-ending-style:opacity-0" />
        <BaseDialog.Popup initialFocus={closer} finalFocus={() => drawer.back()} data-drawer={name} data-drawer-item={item ?? undefined} {...rest}
          className={cn("drawer detail-drawer fixed top-0 right-0 bottom-0 z-50 flex w-full flex-col", wide ? "max-w-reading" : "max-w-drawer",
            "border-0 border-solid border-border bg-card text-text shadow-overlay wide:border-l",
            "transition-transform data-starting-style:translate-x-full data-ending-style:translate-x-full", className)}>
          {item === null ? null : (
            <>
              <div className="drawer-h flex items-start gap-card border-0 border-b border-solid border-border p-card wide:p-card-wide">
                <div className="grid min-w-0 grow gap-inline">
                  {kicker ? <p className="lbl m-0 text-label font-semibold uppercase text-muted">{said(kicker, item)}</p> : null}
                  <BaseDialog.Title className="m-0 text-heading [overflow-wrap:anywhere]">{heading}</BaseDialog.Title>
                  {about ? <BaseDialog.Description className="hint m-0 text-small text-muted">{said(about, item)}</BaseDialog.Description> : null}
                </div>
                <BaseDialog.Close render={<Button ref={closer} tone="quiet" data-drawer-close="" aria-label={`Close ${heading}`} />}>Close</BaseDialog.Close>
              </div>
              <div className="drawer-b grid min-w-0 content-start gap-card overflow-y-auto p-card wide:p-card-wide">{children(item)}</div>
            </>
          )}
        </BaseDialog.Popup>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}
