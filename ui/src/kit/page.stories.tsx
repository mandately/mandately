import type { Meta, StoryObj } from "@storybook/react-vite";
import { useQuery } from "@tanstack/react-query";
import * as React from "react";
import { Button } from "./controls";
import { ItemOf, Page, Read, ScreenOf } from "./page";
import { Badge, Card, NotRead } from "./parts";
import { LinkButton } from "./link";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Page> = { title: "Kit/Page and read", component: Page,
  args: { kicker: "Work", title: "Pull requests", lead: "Each open change, with the merge check's verdict." }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Layout: StoryObj<typeof Page> = { render: (a) => <Page {...a}><Card><p className="m-0">The screen's parts go here.</p></Card></Page> };

type Rows = { reading?: boolean; as_of?: string; rows: string[] };
/** ItemPage as a screen uses it (`<ItemPage route=… name=… tabs=…>`), drawn with a sample read and its tab kept here in
 *  place of the address: the header with its status, facts and actions, then the tabs. */
export function ItemPageSample({ name, local = false, long }: { name: string; local?: boolean; long?: string }) {
  const [tab, setTab] = React.useState("work");
  const read = useQuery<Rows, Error>({ queryKey: ["kit-item"], retry: false,
    queryFn: () => Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: ["WX-3", "WX-7"] }) });
  return (
    <ItemOf read={read} local={local} tab={tab} onTab={setTab} kicker="Projects" name={name} tabsLabel={`Sample ${name}`}
      tabs={[{ value: "overview", label: "Overview" }, { value: "work", label: "Work", count: (d) => d.rows.length }, { value: "settings", label: "Settings" }]}
      status={() => <><Badge tone="ok">{long || "Build stage"}</Badge><Badge tone="warn">1 item has no path</Badge></>}
      meta={(d) => long || `${d.rows.length} open issues on the ledger.`} actions={() => <LinkButton tone="quiet" href="#">Open on the board</LinkButton>}
      again="sample-item-read" localLead="Read from your stack." notRead={<NotRead card />}>
      {(t, d) => <p className="m-0">{t === "work" ? d.rows.join(", ") : `The ${t} tab.`}</p>}
    </ItemOf>
  );
}
// ReadScreen as a screen uses it (`<ReadScreen route=… hook=… again=…>`), drawn with a sample read: the page, the read
// in its box, Read again on the "As of" row; on mand admin with no stack, its own words.
function Screen({ local }: { local: boolean }) {
  const read = useQuery<Rows, Error>({ queryKey: ["kit-screen"], retry: false,
    queryFn: () => Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: ["WX-3", "WX-7"] }) });
  return (
    <ScreenOf read={read} local={local} kicker="Work" title="Sample screen" lead="Each open change." hook="sample-screen"
      again="sample-read" notRead={<NotRead card run="mand pulls" />}>
      {(d) => <ul className="m-0 grid gap-inline pl-card">{d.rows.map((r) => <li key={r}>{r}</li>)}</ul>}
    </ScreenOf>
  );
}
function Reading({ mode, again }: { mode: "loading" | "empty" | "error" | "shown" | "local"; again?: boolean }) {
  const query = useQuery<Rows, Error>({
    queryKey: ["kit-sample", mode],
    queryFn: () => (mode === "loading" ? new Promise<Rows>(() => {})
      : mode === "error" ? Promise.reject(new Error("The stack refused this read: its ledger is busy."))
      : Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: mode === "empty" ? [] : ["WX-3", "WX-7"] })),
    retry: false,
  });
  return (
    <Read query={query} local={mode === "local"} isEmpty={(d) => d.rows.length === 0} empty="Nothing waits here."
      again={again ? <Button tone="ghost" onClick={() => void query.refetch()}>Read again</Button> : undefined}>
      {(d) => <ul className="m-0 grid gap-inline pl-card">{d.rows.map((r) => <li key={r}>{r}</li>)}</ul>}
    </Read>
  );
}
// The kit's page (/kit/states) draws these rows.
export const READ_ROWS: Sample[] = [
  ["Read (the states a screen cannot leave out)", [
    ["loading", <Reading mode="loading" />],
    ["shown", <Reading mode="shown" />],
    ["read again", <Reading mode="shown" again />],
    ["empty", <Reading mode="empty" />],
    ["error", <Reading mode="error" />],
    ["not read", <Reading mode="local" />],
  ]],
  ["An item's own page (ItemPage)", [
    ["shown, its second tab", <ItemPageSample name="Growth" />],
    ["not read", <ItemPageSample name="Growth" local />],
  ]],
  ["A screen of one read (ReadScreen)", [
    ["shown, with Read again", <Screen local={false} />],
    ["not read, its own words", <Screen local />],
  ]],
];
export const AllStates: StoryObj = { render: drawn(READ_ROWS) };
