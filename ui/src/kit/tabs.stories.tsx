import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Groups, Summary } from "./groups";
import { Tabs } from "./parts";
import { drawn, type Sample } from "./story-states";
import { ColumnHeads, NoneHere } from "./waits";

const meta: Meta<typeof Tabs> = { title: "Kit/Tabs", component: Tabs,
  args: { label: "Sample tabs", value: "open", tabs: [{ value: "open", label: "Open", count: 3 }, { value: "closed", label: "Closed" }] },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Chosen: StoryObj<typeof Tabs> = {};

function Chose() {
  const [tab, setTab] = React.useState("open");
  return <Tabs label="Sample tabs" value={tab} onValueChange={setTab} tabs={[{ value: "open", label: "Open", count: 3 }, { value: "closed", label: "Closed" }]} />;
}
// a summary's figures as tabs over its groups, each figure a filter
function Waits() {
  const [waits, setWaits] = React.useState<string | null>("person");
  return (
    <>
      <Summary value={waits} onFilter={setWaits} figures={[{ n: 4, words: "released items" },
        { n: 2, words: "wait on a person", filter: "person", tone: "warn" }, { n: 1, words: "waits on an agent", filter: "agent" }]} />
      <Groups label="Sample released work" scope="kit-states" only={waits} head={<ColumnHeads lead="Item" columns={[{ head: "Waiting", className: "w-control" }]} />}
        groups={[{ key: "person", name: "Waits on a person", count: 2, children: <NoneHere>The 2 rows that wait on a person.</NoneHere> },
          { key: "agent", name: "Waits on an agent", count: 1, children: <NoneHere>The row that waits on an agent.</NoneHere> },
          { key: "rule", name: "Held by a rule", count: 0, folded: true, children: <NoneHere>Nothing is held by a rule.</NoneHere> }]} />
    </>
  );
}
// The kit's page (/kit/states) draws this row.
export const TABS_ROWS: Sample[] = [
  ["Tabs", [
    ["normal", <Chose />],
    ["hover", <Tabs label="Sample tabs hover" value="open" tabs={[{ value: "open", label: "Open" }, { value: "closed", label: "Closed", demo: "hover" }]} />],
    ["focus", <Tabs label="Sample tabs focus" value="open" tabs={[{ value: "open", label: "Open", demo: "focus" }, { value: "closed", label: "Closed" }]} />],
    ["off", <Tabs label="Sample tabs off" value="open" tabs={[{ value: "open", label: "Open" }, { value: "closed", label: "Closed", disabled: true }]} />],
    ["wrapped", <Tabs label="Sample tabs wrapped" value="off" wrap tabs={[{ value: "off", label: "What is off", count: 3 }, { value: "sits", label: "Where work sits" },
      { value: "controls", label: "Controls" }, { value: "said", label: "Said, 2 weeks", count: 12 }, { value: "adoption", label: "Adoption" }]} />],
    ["whom it waits on", <Waits />],
  ]],
];
export const AllStates: StoryObj<typeof Tabs> = { render: drawn(TABS_ROWS) };
