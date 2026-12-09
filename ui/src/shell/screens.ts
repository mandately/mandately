// The screens, each its own folder of ui/src/screens/ (the UI kit's plan, STK-4284, "Layout"): `screen.json` declares each of its
// views' address, place in the menu, what it opens under and how its count reads; `index.tsx` draws it. The shell finds
// them here (`import.meta.glob`), so a new screen edits no shared file, as before (STK-3927). Each Python screen
// declares the same addresses (cli/page.py `Screen.paths`); tests/test_ui_kit.py holds the two, and the menu, to today's.
import type { ComponentType } from "react";

/** A menu item's place: its area, its words and its order there (on a phone `phoneAt` where it has one). `icon`, the
 *  drawing a top link carries (shell/Menu.tsx `ICONS`). */
export type Menu = { area: string; label: string; at: number; phoneAt?: number; icon?: MenuIcon };
export type MenuIcon = "grid" | "tray" | "folder" | "person";
export type ViewDecl = {
  path: string;
  menu?: Menu;
  /** the menu item it is drawn under, where it has none of its own (shell.js `UNDER`) */
  under?: string;
  /** how its count reads beside it, {one, other} with `{n}`; else the number. `badge`: the number drawn in the accent,
   *  what it says read by a screen reader (Inbox's: what needs you) */
  count?: { one: string; other: string; badge?: boolean };
  /** the screen the page opens on: the stack's (`team`) or mand admin's with no stack (`laptop`) */
  home?: "team" | "laptop";
  /** where its address opens instead (Record's first tab) */
  opens?: string;
  /** a drawer over this view of the same screen (kit/drawer.tsx): its address is that view's and one part more, it is
   *  drawn under that view's menu item, and the screen under it stays drawn */
  drawer?: string;
  /** what fills this screen in the first week, the first-run note's sentence (shell.js `fills`, `firstNote`) */
  fills?: string;
  /** the first-run note's Open goes here (shell.js `setupHome`) */
  setupHome?: boolean;
};
export type ScreenDecl = { name: string; views: Record<string, ViewDecl> };
export type ScreenProps = { view: string; decl: ViewDecl; screen: string };

const found = import.meta.glob<ScreenDecl>("../screens/*/screen.json", { eager: true, import: "default" });
export const drawers = import.meta.glob<{ default: ComponentType<ScreenProps> }>("../screens/*/index.tsx");

export const SCREENS: ScreenDecl[] = Object.values(found).sort((a, b) => a.name.localeCompare(b.name));
export const VIEWS: Record<string, ViewDecl & { screen: string }> = Object.fromEntries(
  SCREENS.flatMap((s) => Object.entries(s.views).map(([v, d]) => [v, { ...d, screen: s.name }])));
export const PATHS: Record<string, string> = Object.fromEntries(Object.entries(VIEWS).map(([v, d]) => [v, d.path]));

/** Each area and its heading in the menu ("" for none), in order (shell.js `AREAS`): the work menu's, then, from
 *  SETTINGS on, the settings menu's, which Settings and flows at the menu's foot swaps in. */
export const AREAS: [string, string][] = [["Now", ""], ["Work", "Work"], ["Agents", "Agents"], ["Reports", "Reports"],
  ["Settings", ""], ["Setup", "Setup"], ["Company", "Company"], ["Flows", "Flows"]];
export const SETTINGS = "Settings";
/** The areas a place in words puts under Settings (screens/settings `placeOf`, scripts/build_web.py `place`): Settings >
 *  Company > People and rights, Settings > Setup > Files, Settings > You. Flows, which the menu's foot names beside
 *  Settings, is its own: Flows > Issues (the glossary's Settings and Flows). */
export const UNDER_SETTINGS = ["Settings", "Setup", "Company"];
const SETTINGS_AREAS = new Set(AREAS.slice(AREAS.findIndex(([a]) => a === SETTINGS)).map(([a]) => a));

export type Which = "work" | "settings";
export type Item = { view: string; label: string };
/** The menu as the screens place themselves, the work menu or the settings menu: [heading, items, area] for each of its
 *  areas. On a phone an area is ordered by each item's `phoneAt` where it has one (Inbox before Overview). */
export function menu(phone = false, which?: Which): [string, Item[], string][] {
  const placed = Object.entries(VIEWS).filter(([, d]) => d.menu).map(([view, d]) => ({ view, ...d.menu! }));
  const order = (m: Menu) => (phone && m.phoneAt !== undefined ? m.phoneAt : m.at);
  return AREAS.filter(([area]) => !which || menuOf(area) === which).map(([area, title]) => [title,
    placed.filter((p) => p.area === area).sort((x, y) => order(x) - order(y)).map((m) => ({ view: m.view, label: m.label })),
    area]);
}

/** The menu an area is drawn in. */
export function menuOf(area: string | undefined): Which {
  return area && SETTINGS_AREAS.has(area) ? "settings" : "work";
}

/** A view's declaration: its own, or the one whose address parts it fills (`issue:page:<key>` for `issue:page:WX-3`). */
export function declOf(view: string | null): [string, ViewDecl & { screen: string }] | null {
  if (!view) return null;
  for (const [v, d] of Object.entries(VIEWS)) {
    if (v === view || (v.includes("<") && new RegExp(`^${v.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/<[a-z]+>/g, ".+")}$`).test(view))) {
      return [v, d];
    }
  }
  return null;
}

/** The menu item a view is drawn under: its own, the one it names (`under`), the view its drawer opens over, or its
 *  area's for a section. */
export function itemOf(view: string | null): string | null {
  const found = declOf(view);
  return found ? found[1].under || found[1].drawer || found[0] : null;
}

/** The screen's own view under a drawer's (`area:projects` under `area:projects:<name>`), else the view itself: the
 *  shell moves focus to a screen's heading when this changes, not when a drawer opens on it. */
export function screenView(view: string | null): string | null {
  return declOf(view)?.[1].drawer || view;
}

export function homeView(mode: "team" | "local"): string {
  const want = mode === "team" ? "team" : "laptop";
  return Object.keys(VIEWS).find((v) => VIEWS[v].home === want) || Object.keys(VIEWS)[0];
}

export function countSays(view: string, n: number): string {
  const c = VIEWS[view]?.count;
  return c ? (n === 1 ? c.one : c.other).replace("{n}", String(n)) : String(n);
}
