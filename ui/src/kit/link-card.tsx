// A card a click opens something from: the look LinksOut's cards had, now the one card for each of them. Overview's
// words open Inbox, Integrations' pieces open their drawer, Agents' agents open their page, the links out leave the app
// in a new tab. Its border darkens under the pointer; `on` marks the one whose drawer is open, `quiet` mutes one that
// still opens. With nowhere to go it is a card of the same look: one that does its own thing inside (the record's
// export), or `off`, a link the stack cannot give yet (aria-disabled, saying why inside).
import * as React from "react";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";
import { DrawerLink, type DrawerAt } from "./drawer";
import { useInApp } from "./link";
import type { Hooks } from "./parts";

const LOOK = "link-card grid min-w-0 content-start gap-inline rounded-card border border-solid border-border bg-card p-card text-text no-underline";
const GOES = "hovered:border-text hovered:text-text";

type Props = Hooks & {
  /** an address of the app (as AppLink) */
  to?: string;
  /** an address out of the app, opened in a new tab */
  href?: string;
  /** the drawer it opens `item` in (as DrawerLink) */
  drawer?: DrawerAt;
  item?: string;
  /** a link the stack cannot give yet */
  off?: boolean;
  on?: boolean;
  quiet?: boolean;
  className?: string;
  children: React.ReactNode;
  "aria-label"?: string;
  title?: string;
};

export function LinkCard({ to, href, drawer, item, off, on, quiet, className, children: held, ...rest }: Props) {
  const children = <InLink.Provider value>{held}</InLink.Provider>;
  const goes = !off && (to !== undefined || href !== undefined || (drawer !== undefined && item !== undefined));
  const look = cn(LOOK, goes && GOES, on && "on border-accent", quiet && "quiet text-muted", off && "off", className);
  if (goes && to !== undefined) return <InApp to={to} className={look} {...rest}>{children}</InApp>;
  if (goes && href !== undefined) return <a href={href} target="_blank" rel="noopener noreferrer" className={look} {...rest}>{children}</a>;
  if (goes && drawer && item !== undefined) return <DrawerLink drawer={drawer} item={item} className={look} {...rest}>{children}</DrawerLink>;
  return <div className={look} aria-disabled={off ? "true" : undefined} {...rest}>{children}</div>;
}

function InApp({ to, children, ...rest }: Omit<Props, "href" | "drawer" | "item" | "off" | "on" | "quiet"> & { to: string }) {
  const link = useInApp(to);
  return <a {...rest} {...link}>{children}</a>;
}
