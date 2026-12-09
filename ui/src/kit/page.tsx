// A screen's frame and its read. `Page` keeps what the tests wait on (inventory decision 1): the shell's
// `[data-main][data-shown='<view>']` holds it, `.studio h1` is the screen drawn, and `data-as-of` is drawn wherever a
// read carries `as_of`. `Read` is the one place a screen's read is drawn from, so a screen cannot leave out a state:
// while it reads, a skeleton; when it failed, the error's words; on `mand admin` with no stack, "Not read yet"; when it
// holds nothing, the screen's own empty words; else the screen.
import * as React from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { cn } from "@/lib/cn";
import { useRead } from "@/lib/reads";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import { Held } from "./advanced";
import { Button } from "./controls";
import { AsOf, Empty, ErrorState, Label, NotRead, Row, Skeleton, Tabs, type Hooks } from "./parts";

/** A screen's frame: its kicker, its heading and lead, and for an item's page (ItemPage) its status as badges under the
 *  heading and its actions on the right; on a phone the actions always sit under the heading, however short it is. */
export function Page({ kicker, title, lead, status, actions, draft, children, className }: {
  kicker?: React.ReactNode; title: React.ReactNode; lead?: React.ReactNode; status?: React.ReactNode; actions?: React.ReactNode;
  draft?: React.ReactNode; children?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("studio grid min-w-0 gap-card-wide", className)}>
      <div className="s-top flex flex-wrap items-start justify-between gap-x-card-wide gap-y-stack">
        <div className="s-head grid min-w-0 max-w-reading grow basis-full gap-inline wide:basis-auto">
          {kicker ? <Label>{kicker}</Label> : null}
          <h1 tabIndex={-1} data-page-heading="" className="m-0 text-heading outline-none">{title}</h1>
          {status ? <Row className="item-status" data-item-status="">{status}</Row> : null}
          {lead ? <p className="lead m-0 text-muted">{lead}</p> : null}
        </div>
        {actions ? <Row className="item-acts" data-item-actions="">{actions}</Row> : null}
        <div className="draftbar empty:hidden" data-draft="" aria-label="The draft">{draft}</div>
      </div>
      {children}
    </div>
  );
}

/** A stored read's common fields (core/reads.py `Keeper`): `reading` while the stack reads it again, `as_of` when read. */
export type Kept = { reading?: boolean; as_of?: string };

export function Read<T extends Kept>({ query, local, empty, isEmpty, children, skeleton = 4, run, again, errorHooks, foot = true }: {
  query: UseQueryResult<T, Error>;
  /** `mand admin` with no stack: this screen comes from the stack, so it says it is not read */
  local?: boolean;
  /** the screen's own words for nothing to show */
  empty: React.ReactNode;
  isEmpty: (data: T) => boolean;
  children: (data: T) => React.ReactNode;
  skeleton?: number;
  /** the command that does the same in a terminal, said beside "Not read yet" */
  run?: string;
  /** the screen's own Read again, drawn on the row of its "As of", as today's screens drew the two */
  again?: React.ReactNode;
  /** the screen's hooks on its failed read's words (`data-issue-error`) */
  errorHooks?: Hooks;
  /** false: its "As of" and Read again are drawn in the page's header (ReadScreen `head`), not at its foot */
  foot?: boolean;
}) {
  if (local) return <NotRead card run={run} />;
  if (query.isPending) {
    return <div aria-busy="true" className="grid gap-stack"><Skeleton lines={skeleton} /></div>;
  }
  if (query.isError) {
    return <ErrorState error={query.error.message} {...errorHooks} />;
  }
  const data = query.data;
  return (
    <>
      {isEmpty(data) ? <Empty>{empty}</Empty> : children(data)}
      {!foot ? null : again ? <Row className="end justify-end">{again}{data.as_of ? <AsOf iso={data.as_of} /> : null}</Row>
        : data.as_of ? <AsOf iso={data.as_of} /> : null}
    </>
  );
}

type ScreenProps<T extends Kept> = {
  kicker: React.ReactNode; title: React.ReactNode; lead?: React.ReactNode;
  /** `mand admin` with no stack: its own lead, and what it shows instead of the read (else Read's "Not read yet") */
  localLead?: React.ReactNode; notRead?: React.ReactNode;
  /** it reads on mand admin too, its rules on this machine (Loops, Flows), so it is never "not read" there */
  everywhere?: boolean;
  /** the box the read sits in, `[data-<hook>]` (its value `hookValue`: an issue's key) with the screen's own class, as
   *  today's screens drew it; a read that failed says so in `[data-<errorHook>]` */
  hook?: string; hookValue?: string; errorHook?: string; className?: string;
  /** Read again on the row of its "As of", `[data-<again>]` */
  again?: string;
  /** its "As of" and Read again in the header, on the right of its heading, not at the foot (Overview) */
  head?: boolean;
  skeleton?: number; isEmpty?: (data: T) => boolean; empty?: React.ReactNode; run?: string;
  children: (data: T, read: UseQueryResult<T, Error>) => React.ReactNode;
};
const never = () => false;
const hookOf = (hook?: string, value = "") => (hook ? { [`data-${hook}`]: value } : undefined);
const againOf = (again: string | undefined, read: UseQueryResult<unknown, Error>) =>
  again ? <Button tone="ghost" {...{ [`data-${again}`]: "" }} onClick={() => void read.refetch()}>Read again</Button> : undefined;

/** A screen of one read (most of them): its Page, its read of `route` with `query` as the signed-in person, and that
 *  read drawn through Read in the screen's box with its Read again. On `mand admin` with no stack it reads nothing. */
export function ReadScreen<T extends Kept>({ route, query, everywhere, ...screen }: ScreenProps<T> & { route: string; query?: Record<string, string> }) {
  const { session } = useSession();
  const local = !everywhere && session?.mode !== "team";
  const read = useRead<T>(route, query, !local);
  return <ScreenOf<T> read={read} local={local} {...screen} />;
}

/** ReadScreen given its read: the states page draws it with sample reads. */
export function ScreenOf<T extends Kept>({ read, local, kicker, title, lead, localLead, notRead, hook, hookValue, errorHook,
  className, again, head, skeleton, isEmpty = never, empty = "", run, children }: ScreenProps<T> & { read: UseQueryResult<T, Error>; local: boolean }) {
  const drawn = (
    <Read query={read} local={local} isEmpty={isEmpty} empty={empty} skeleton={skeleton} run={run}
      again={againOf(again, read)} errorHooks={hookOf(errorHook)} foot={!head}>
      {(d) => children(d, read)}
    </Read>
  );
  return (
    <Page kicker={kicker} title={title} lead={local && localLead !== undefined ? localLead : lead}
      actions={head && !local && read.data ? <>{read.data.as_of ? <AsOf iso={read.data.as_of} /> : null}{againOf(again, read)}</> : undefined}>
      {local && notRead ? notRead
        : hook ? <div className={cn("grid min-w-0 gap-card", className)} {...hookOf(hook, hookValue)}>{drawn}</div> : drawn}
    </Page>
  );
}

/** One tab of a page divided by tabs: its words, its count, and the screen's hooks on it. */
export type PageTab = { value: string; label: string; count?: number; hooks?: Hooks };

/** The chosen tab of a page divided by tabs, from the address: `?tab=`, replaced as it changes, not pushed; the first tab
 *  is the plain address, and a tab the page lacks reads as the first. A tab row inside another tab's panel keeps its
 *  choice under its own key (`param`: lifecycle.yml's tool, `?lifecycle=`). */
export function useTab(tabs: readonly { value: string }[], param = "tab"): [string, (tab: string) => void] {
  const [at, setAt] = useSearchParam(param);
  const first = tabs[0]?.value ?? "";
  return [tabs.some((t) => t.value === at) ? at! : first, (v) => setAt(v === first ? null : v)];
}

/** A long page divided by tabs (an item's page, a rules page's stages): the tab row, then the chosen tab's panel, which
 *  is all of the page it draws, and each other tab's while Go to seeks a setting (`Held`). The chosen tab is in the
 *  address (useTab). */
export function PageTabs({ label, tabs, param = "tab", children }: {
  label: string; tabs: readonly PageTab[]; param?: string; children: (tab: string) => React.ReactNode;
}) {
  const [tab, setTab] = useTab(tabs, param);
  return <PageTabsOf label={label} tabs={tabs} tab={tab} onTab={setTab}>{children}</PageTabsOf>;
}

/** PageTabs given its tab: the states page and the stories keep it in place of the address. `wrap` as Tabs'. */
export function PageTabsOf({ label, tabs, tab, onTab, wrap, children }: {
  label: string; tabs: readonly PageTab[]; tab: string; onTab: (tab: string) => void; wrap?: boolean;
  children: (tab: string) => React.ReactNode;
}) {
  return (
    <Tabs label={label} value={tab} onValueChange={onTab} tabs={tabs} wrap={wrap}>
      <div className="page-panel grid min-w-0 gap-card" role="tabpanel" aria-label={tabs.find((t) => t.value === tab)?.label}
        data-panel={tab}>{children(tab)}</div>
      {tabs.map((t) => (t.value === tab ? null : <Held key={t.value} open={() => onTab(t.value)}>{children(t.value)}</Held>))}
    </Tabs>
  );
}

/** A name as words, for a label: a name drawn as more than text has none. */
const textOf = (n: React.ReactNode) => (typeof n === "string" || typeof n === "number" ? String(n) : "");

/** One tab of an item's page: its words, its count from the read where it has one, and the screen's hooks on it. */
export type ItemTab<T> = { value: string; label: string; count?: (data: T) => number | undefined; hooks?: Hooks };
type ItemProps<T extends Kept> = Omit<ScreenProps<T>, "kicker" | "title" | "lead" | "children"> & {
  /** its kicker, or one from the read (a loop's kind) */
  kicker: React.ReactNode | ((data: T) => React.ReactNode);
  /** the item's name, its heading; its status as badges, its line of facts and its actions, each from the read */
  name: React.ReactNode; status?: (data: T) => React.ReactNode; meta?: (data: T) => React.ReactNode;
  /** its name from the read, in place of `name` once the read is in (an issue's title, a loop's words) */
  nameOf?: (data: T) => React.ReactNode;
  actions?: (data: T) => React.ReactNode;
  /** its tabs, the first the page's plain address, and the name of their list: by default the item's name, as
   *  `nameOf` gives it once the read is in */
  tabs: readonly ItemTab<T>[]; tabsLabel?: string;
  children: (tab: string, data: T, read: UseQueryResult<T, Error>) => React.ReactNode;
};

/** An item that does a lot (a project, an agent, a role, a loop, an issue): its own page, divided by tabs. A header with
 *  the kicker, the name, its status, a line of facts and its actions, then PageTabs, the chosen tab in the address, over
 *  what the screen draws for it. One read, through Read, as
 *  ReadScreen: the header's parts show once it is in. On mand admin with no stack it reads nothing. */
export function ItemPage<T extends Kept>({ route, query, everywhere, ...item }: ItemProps<T> & { route: string; query?: Record<string, string> }) {
  const { session } = useSession();
  const local = !everywhere && session?.mode !== "team";
  const read = useRead<T>(route, query, !local);
  const [tab, setTab] = useTab(item.tabs);
  return <ItemOf<T> read={read} local={local} tab={tab} onTab={setTab} {...item} />;
}

/** ItemPage given its read and its tab: the states page and the stories draw it with sample reads. */
export function ItemOf<T extends Kept>({ read, local, tab, onTab, kicker, name, nameOf, status, meta, actions, tabs, tabsLabel,
  localLead, notRead, hook, hookValue, errorHook, className, again, skeleton, isEmpty = never, empty = "", run, children }: ItemProps<T> & {
  read: UseQueryResult<T, Error>; local: boolean; tab: string; onTab: (tab: string) => void;
}) {
  const d = local ? undefined : read.data;
  const drawn = (
    <Read query={read} local={local} isEmpty={isEmpty} empty={empty} skeleton={skeleton} run={run} again={againOf(again, read)}
      errorHooks={hookOf(errorHook)}>
      {(data) => (
        <PageTabsOf label={tabsLabel ?? textOf(nameOf ? nameOf(data) : name)} tab={tab} onTab={onTab}
          tabs={tabs.map((t) => ({ value: t.value, label: t.label, count: t.count?.(data), hooks: t.hooks }))}>
          {(t) => children(t, data, read)}
        </PageTabsOf>
      )}
    </Read>
  );
  return (
    <Page kicker={typeof kicker === "function" ? (d ? kicker(d) : null) : kicker} title={d && nameOf ? nameOf(d) : name} lead={local ? localLead : d && meta ? meta(d) : undefined}
      status={d && status ? status(d) : undefined} actions={d && actions ? actions(d) : undefined}>
      {local && notRead ? notRead
        : hook ? <div className={cn("grid min-w-0 gap-card", className)} {...hookOf(hook, hookValue)}>{drawn}</div> : drawn}
    </Page>
  );
}
