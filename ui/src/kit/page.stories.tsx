import type { Meta, StoryObj } from "@storybook/react-vite";
import { useQuery } from "@tanstack/react-query";
import * as React from "react";
import { Page, Read, ItemOf, ScreenOf } from "./page";
import { Badge, Card } from "./parts";
import { LinkButton } from "./link";
import { State, States } from "./story-states";

const meta: Meta<typeof Page> = { title: "Kit/Page and read", component: Page,
  args: { kicker: "Work", title: "Pull requests", lead: "Each open change, with the merge check's verdict." } };
export default meta;
export const Layout: StoryObj<typeof Page> = { render: (a) => <Page {...a}><Card><p className="m-0">The screen's parts go here.</p></Card></Page> };

type Sample = { as_of?: string; rows: string[] };
function Sample({ mode }: { mode: "loading" | "empty" | "error" | "shown" | "local" }) {
  const query = useQuery<Sample, Error>({ queryKey: ["story", mode], retry: false,
    queryFn: () => (mode === "loading" ? new Promise<Sample>(() => {}) : mode === "error"
      ? Promise.reject(new Error("The stack refused this read: its ledger is busy."))
      : Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: mode === "empty" ? [] : ["WX-3", "WX-7"] })) });
  return <Read query={query} local={mode === "local"} isEmpty={(d) => !d.rows.length} empty="Nothing waits here.">
    {(d) => <ul className="m-0 pl-card">{d.rows.map((r) => <li key={r}>{r}</li>)}</ul>}</Read>;
}
export const ReadStates: StoryObj = {
  render: () => (
    <States>
      {(["loading", "shown", "empty", "error", "local"] as const).map((m) => <State key={m} name={m === "local" ? "not read" : m}><Sample mode={m} /></State>)}
    </States>
  ),
};

// ReadScreen as a screen uses it (`<ReadScreen route=… hook=… again=…>`), drawn here with a sample read: the page, the
// read in the screen's box, Read again on the "As of" row; on mand admin with no stack, its own words.
function Screen({ mode }: { mode: "loading" | "shown" | "error" | "local" | "own" }) {
  const read = useQuery<Sample, Error>({ queryKey: ["story-screen", mode], retry: false,
    queryFn: () => (mode === "loading" ? new Promise<Sample>(() => {}) : mode === "error"
      ? Promise.reject(new Error("The stack refused this read: its ledger is busy."))
      : Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: ["WX-3", "WX-7"] })) });
  return (
    <ScreenOf read={read} local={mode === "local" || mode === "own"} kicker="Work" title="Pull requests" lead="Each open change, with the merge check's verdict."
      localLead="Each open change." notRead={mode === "own" ? <Card><p className="m-0">This screen's own words for a laptop.</p></Card> : undefined}
      hook="sample-screen" again="sample-read">
      {(d) => <ul className="m-0 pl-card">{d.rows.map((r) => <li key={r}>{r}</li>)}</ul>}
    </ScreenOf>
  );
}
export const ReadScreenStates: StoryObj = {
  render: () => (
    <States>
      {(["loading", "shown", "error", "local", "own"] as const).map((m) => (
        <State key={m} name={m === "local" ? "not read" : m === "own" ? "not read, its own words" : m}><Screen mode={m} /></State>
      ))}
    </States>
  ),
};

// ItemPage as a screen uses it (`<ItemPage route=… name=… tabs=…>`), drawn here with a sample read and its tab kept here
// in place of the address: the header with its status, its line of facts and its actions, then the tabs.
const TABS = [{ value: "overview", label: "Overview" }, { value: "work", label: "Work", count: (d: Sample) => d.rows.length },
  { value: "settings", label: "Settings" }];
function Item({ mode }: { mode: "loading" | "shown" | "error" | "local" }) {
  const [tab, setTab] = React.useState("overview");
  const read = useQuery<Sample, Error>({ queryKey: ["story-item", mode], retry: false,
    queryFn: () => (mode === "loading" ? new Promise<Sample>(() => {}) : mode === "error"
      ? Promise.reject(new Error("The stack refused this read: its ledger is busy."))
      : Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: ["WX-3", "WX-7"] })) });
  return (
    <ItemOf read={read} local={mode === "local"} tab={tab} onTab={setTab} kicker="Projects" name="Growth" tabs={TABS}
      status={() => <><Badge tone="ok">Build stage</Badge><Badge tone="warn">1 item has no path</Badge></>}
      meta={(d) => `${d.rows.length} open issues on the ledger.`} actions={() => <LinkButton tone="quiet" href="#">Open on the board</LinkButton>}
      again="sample-read">
      {(t, d) => <p className="m-0">{t === "work" ? d.rows.join(", ") : `The ${t} tab.`}</p>}
    </ItemOf>
  );
}
export const ItemPageStates: StoryObj = {
  render: () => (
    <States>
      {(["loading", "shown", "error", "local"] as const).map((m) => <State key={m} name={m === "local" ? "not read" : m}><Item mode={m} /></State>)}
    </States>
  ),
};
