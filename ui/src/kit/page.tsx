// A screen's frame and its read. `Page` keeps what the tests wait on (inventory decision 1): the shell's
// `[data-main][data-shown='<view>']` holds it, `.studio h1` is the screen drawn, and `data-as-of` is drawn wherever a
// read carries `as_of`. `Read` is the one place a screen's read is drawn from, so a screen cannot leave out a state:
// while it reads, its shaped skeleton after LATE.skeleton (kit/shapes.tsx, a list's rows unless the screen gives its
// own `shape`); when it failed, the error's words; on `mand admin` with no stack, "Not read yet"; when it
// holds nothing, the screen's own empty words; else the screen. A read that keeps its last answer while a new query is
// read (lib/reads.ts `keep`) draws that answer under "Updating…" (`data-updating`), never the skeleton again.
import * as React from "react";
import { useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { cn } from "@/lib/cn";
import { useRead } from "@/lib/reads";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import { drawn } from "@/lib/speed";
import { Held } from "./advanced";
import { Button } from "./controls";
import { AsOf, Empty, ErrorState, Hint, Label, NotRead, Row, Tabs, type Hooks } from "./parts";
import { useLate } from "./section";
import { RowsSkeleton } from "./shapes";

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

export function Read<T extends Kept>({ query, local, empty, isEmpty, children, shape, run, again, errorHooks, foot = true }: {
  query: UseQueryResult<T, Error>;
  /** `mand admin` with no stack: this screen comes from the stack, so it says it is not read */
  local?: boolean;
  /** the screen's own words for nothing to show */
  empty: React.ReactNode;
  isEmpty: (data: T) => boolean;
  children: (data: T) => React.ReactNode;
  /** its skeleton, the shape of what lands in its place: a list's rows unless it says */
  shape?: React.ReactNode;
  /** the command that does the same in a terminal, said beside "Not read yet" */
  run?: string;
  /** the screen's own Read again, drawn on the row of its "As of", as today's screens drew the two */
  again?: React.ReactNode;
  /** the screen's hooks on its failed read's words (`data-issue-error`) */
  errorHooks?: Hooks;
  /** false: its "As of" and Read again are drawn in the page's header (ReadScreen `head`), not at its foot */
  foot?: boolean;
}) {
  const client = useQueryClient();
  const shown = Boolean(query.data) && !query.isPlaceholderData;
  const late = useLate(query.isPending);
  React.useEffect(() => { if (shown) drawn(client); }, [shown, client]);   // the screen's time to content (lib/speed.ts)
  if (local) return <NotRead card run={run} />;
  if (query.isPending) {
    return <div aria-busy="true" data-skeleton="" className={cn("grid min-w-0 gap-stack", !late && "invisible")}>{shape ?? <RowsSkeleton n={4} />}</div>;
  }
  if (query.isError) {
    return <ErrorState error={query.error.message} {...errorHooks} />;
  }
  const data = query.data;
  return (
    <>
      {query.isPlaceholderData ? <Hint role="status" data-updating="">Updating…</Hint> : null}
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
  shape?: React.ReactNode; isEmpty?: (data: T) => boolean; empty?: React.ReactNode; run?: string;
  /** a new `query` keeps the last answer drawn under "Updating…" while it is read (lib/reads.ts `keep`) */
  keep?: boolean;
  children: (data: T, read: UseQueryResult<T, Error>) => React.ReactNode;
};
const never = () => false;
const hookOf = (hook?: string, value = "") => (hook ? { [`data-${hook}`]: value } : undefined);
/** Read again: every read the page draws, its parts' with it (Overview's built behind it, STK-5472). */
export function Again({ hook }: { hook: string }) {
  const client = useQueryClient();
  return <Button tone="ghost" {...{ [`data-${hook}`]: "" }} onClick={() => void client.refetchQueries({ type: "active" })}>Read again</Button>;
}
const againOf = (again?: string) => (again ? <Again hook={again} /> : undefined);

/** A screen of one read (most of them): its Page, its read of `route` with `query` as the signed-in person, and that
 *  read drawn through Read in the screen's box with its Read again. On `mand admin` with no stack it reads nothing. */
export function ReadScreen<T extends Kept>({ route, query, everywhere, keep, ...screen }: ScreenProps<T> & { route: string; query?: Record<string, string> }) {
  const { session } = useSession();
  const local = !everywhere && session?.mode !== "team";
  const read = useRead<T>(route, query, !local, keep);
  return <ScreenOf<T> read={read} local={local} {...screen} />;
}

/** ReadScreen given its read: the states page draws it with sample reads. */
export function ScreenOf<T extends Kept>({ read, local, kicker, title, lead, localLead, notRead, hook, hookValue, errorHook,
  className, again, head, shape, isEmpty = never, empty = "", run, children }: ScreenProps<T> & { read: UseQueryResult<T, Error>; local: boolean }) {
  const drawn = (
    <Read query={read} local={local} isEmpty={isEmpty} empty={empty} shape={shape} run={run}
      again={againOf(again)} errorHooks={hookOf(errorHook)} foot={!head}>
      {(d) => children(d, read)}
    </Read>
  );
  return (
    <Page kicker={kicker} title={title} lead={local && localLead !== undefined ? localLead : lead}
      actions={head && !local && read.data ? <>{read.data.as_of ? <AsOf iso={read.data.as_of} /> : null}{againOf(again)}</> : undefined}>
      {local && notRead ? notRead
        : hook ? <div className={cn("grid min-w-0 gap-card", className)} {...hookOf(hook, hookValue)}>{drawn}</div> : drawn}
    </Page>
  );
}

/** An item's page filled from its list's row (STK-5450 build 4, design/kit/ board 3): its header drawn at once from
 *  `row`, what its list's read holds for it (lib/reads.ts `useRow`), then from the item's own `read` once it lands, in the
 *  same place and size; then its section links and its sections, each its own read (kit/section.tsx). `head` gives the
 *  header from either, or from neither while a link opened the page before its list was read. */
export function RowItem<R, T extends R & Kept>({ read, row, head, children }: {
  read: UseQueryResult<T, Error>; row: R | undefined;
  head: (d: R | undefined) => Omit<React.ComponentProps<typeof Page>, "children">;
  children: React.ReactNode;
}) {
  return <Page {...head(read.data ?? row)}>{children}</Page>;
}

/** One tab of a page divided by tabs: its words, its count, and the screen's hooks on it. */
type PageTab = { value: string; label: string; count?: number; hooks?: Hooks };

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
function PageTabsOf({ label, tabs, tab, onTab, wrap, children }: {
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
  localLead, notRead, hook, hookValue, errorHook, className, again, shape, isEmpty = never, empty = "", run, children }: ItemProps<T> & {
  read: UseQueryResult<T, Error>; local: boolean; tab: string; onTab: (tab: string) => void;
}) {
  const d = local ? undefined : read.data;
  const drawn = (
    <Read query={read} local={local} isEmpty={isEmpty} empty={empty} shape={shape} run={run} again={againOf(again)}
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
