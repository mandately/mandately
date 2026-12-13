// A link to another address of the app: a real link (open in a new tab works), moving in place on a plain click, mand
// admin's own token kept in the address (the shell's `go`). `FileLink` opens a rules file in Settings > Files, its
// docs page beside it (`DocsLink`, row 2.118).
// `LinkButton` is a link with the Button's look: to an address of the app, or out of it in a new tab (Open on the
// board, Open in Hatchet). A link in the app given `ahead` reads ahead what it opens, on hover or focus (lib/reads.ts
// `useReadAhead`), so the page opens from memory.
import * as React from "react";
import { useNavigate } from "@tanstack/react-router";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";
import { pathOf, tokenHash } from "@/lib/paths";
import { useReadAhead, type Ahead } from "@/lib/reads";
import { useShownSession } from "@/lib/rights";
import { useSession } from "@/lib/session";
import { PATHS } from "@/shell/screens";
import { buttonLook, type ButtonTone } from "./controls";
import type { Hooks } from "./parts";


/** Go to a view as today's page names it (`area:company:zones`, `issue:page:WX-3`) or to a path (`/settings/files`),
 *  mand admin's own token kept in the address (the shell's `go`, today's page's `go()`). A view with no address in the
 *  app goes nowhere. */
export function useGo(): (to: string) => void {
  const navigate = useNavigate();
  const keep = tokenHash(useSession().own);
  return React.useCallback((to: string) => {
    const [at, query] = to.split("?");                 // a path may carry its tab or choice (`/flows/issues?phase=merge`)
    const path = at.startsWith("/") ? at : pathOf(at, PATHS);
    const search = query ? Object.fromEntries(new URLSearchParams(query)) : undefined;
    if (path) void navigate({ to: path, search: search as never, hash: keep || undefined });
  }, [navigate, keep]);
}

/** An address of the app as a link's `href` and `onClick`: the address with mand admin's token kept, and a plain click
 *  that moves in place (one with a modifier key opens a new tab, as a link does); with `ahead`, the reads it opens read
 *  ahead on hover or focus. */
export function useInApp(to: string, ahead?: readonly Ahead[]) {
  const go = useGo();
  const keep = tokenHash(useSession().own);
  return {
    ...useReadAhead(ahead),
    href: `${to}${keep ? `#${keep}` : ""}`,
    onClick: (e: React.MouseEvent<HTMLAnchorElement>) => {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      go(to);
    },
  };
}

export function AppLink({ to, ahead, className, children, ...rest }: Hooks & { to: string; ahead?: readonly Ahead[]; className?: string;
  children: React.ReactNode; "aria-label"?: string; title?: string }) {
  const link = useInApp(to, ahead);
  return <a {...link} className={cn("text-accent underline underline-offset-2 hovered:text-accent-hover", className)} {...rest}><InLink.Provider value>{children}</InLink.Provider></a>;
}

type LinkButtonProps = Hooks & { tone?: ButtonTone; className?: string; children: React.ReactNode; title?: string;
  "aria-label"?: string; "data-demo"?: string; ahead?: readonly Ahead[] };

/** A link with the Button's look and tones: `to` an address of the app (as AppLink), or `href` out of it, opened in a
 *  new tab. A link goes somewhere; a Button does something here. */
export function LinkButton({ to, href, ahead, ...rest }: LinkButtonProps & ({ to: string; href?: undefined } | { href: string; to?: undefined })) {
  return to !== undefined ? <InAppButton {...rest} to={to} ahead={ahead} /> : <OutButton {...rest} href={href!} />;
}

function InAppButton({ to, ahead, tone, className, children, ...rest }: LinkButtonProps & { to: string }) {
  const link = useInApp(to, ahead);
  return <a {...rest} {...link} className={cn(buttonLook(tone), className)}><InLink.Provider value>{children}</InLink.Provider></a>;
}

/** A link out of the app, opened in a new tab. */
export const OutLink = (props: React.ComponentProps<"a">) => <a target="_blank" rel="noopener noreferrer" {...props} />;

function OutButton({ href, tone, className, children, ...rest }: LinkButtonProps & { href: string }) {
  return <OutLink {...rest} href={href} className={cn(buttonLook(tone), className)}><InLink.Provider value>{children}</InLink.Provider></OutLink>;
}

/** A rules file's address in Settings > Files (`/settings/files/<path>`), for a FileLink or a LinkButton. */
export const fileAddress = (path: string) => pathOf(`file:${path}`, PATHS) || "/settings/files";

/** A rules file in Settings > Files (`/settings/files/<path>`), its docs page beside it unless the line links it
 *  already (`docs={false}`: a setting's Read about, the Files list's Read its docs). */
export function FileLink({ path, children, className, docs = true, ...rest }: Hooks & { path: string; children: React.ReactNode;
  className?: string; docs?: boolean }) {
  const link = <AppLink to={fileAddress(path)} className={className} {...rest}>{children}</AppLink>;
  return docs ? <span>{link}<DocsLink file={path} className="ms-inline" /></span> : link;     // one item in a row or a grid
}

/** A rules file's docs page from /api/session `rules_docs` (cli/admin.py `RULES_DOCS`, read as its `docs` reads it):
 *  by the file's path in `.mandately/` or a pack's folder (a skill's from the repository's root), each `<...>` of a
 *  name standing for any name (`roles/<role>.md`); null for a file with no page, an engine file (`core/policy.py`) or
 *  none named. */
export function docsOf(file: string, pages: Record<string, string> | null | undefined): string | null {
  const path = file.replace(/^(\.mandately|packs\/[^/]+)\//, "");
  for (const [name, url] of Object.entries(pages || {})) {
    const at = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/<[^>]+>/g, ".+");
    if (new RegExp(`^${at}$`).test(path)) return url;
  }
  return null;
}

/** What a link may not sit in: a link, a button, a tab, a summary (axe `nested-interactive`). */
const INTERACTIVE = "a[href], button, [role=button], [role=tab], [role=link], summary";

/** "Read about <file>": its docs page, opened in a new tab, where a RuleRef or a FileLink names the file (row 2.118).
 *  Nothing for a file with no page (Settings > Files says so, once, by name), nor inside a link or a button: the kit's
 *  links and buttons say so (`InLink`), and a plain one a screen draws is found in the page before it is painted. */
export function DocsLink({ file, className }: { file: string; className?: string }) {
  const url = docsOf(file, useShownSession()?.rules_docs);
  const inLink = React.useContext(InLink);
  const ref = React.useRef<HTMLAnchorElement>(null);
  const [inside, setInside] = React.useState(false);
  React.useLayoutEffect(() => { if (ref.current?.parentElement?.closest(INTERACTIVE)) setInside(true); }, [url]);
  if (!url || inLink || inside) return null;
  const says = `Read about ${file.replace(/^\.mandately\//, "")}`;
  return (
    <OutLink ref={ref} href={url} aria-label={says} title={says} data-docs-link={file}
      className={cn("docs-link text-muted no-underline hovered:text-accent", className)}>
      {/* inline, never a flex box: Chromium's innerText breaks the line after a flex item, and a RuleRef's text stays
          its file and key; at the top of its line, inside a label's 16.8 px line, so a row is no taller for it */}
      <svg viewBox="0 0 16 16" aria-hidden="true" className="inline size-icon align-top fill-none stroke-current">
        <circle cx="8" cy="8" r="6.2" strokeWidth="1.4" />
        <path d="M6.3 6.4a1.8 1.8 0 1 1 2.6 1.6c-.6.3-.9.7-.9 1.3v.3" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="8" cy="11.4" r=".5" className="fill-current" strokeWidth="0" />
      </svg>
    </OutLink>
  );
}
