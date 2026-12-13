import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Segmented } from "./controls";
import { drawn, State, States, type Sample } from "./story-states";

const OPTIONS = [["one", "One"], ["two", "Two"], ["three", "Three"]] as const;
const meta: Meta<typeof Segmented> = { title: "Kit/Radio group", component: Segmented,
  args: { label: "Count", options: OPTIONS, value: "two" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Chosen: StoryObj<typeof Segmented> = {};

function Picks({ oneOff = false }: { oneOff?: boolean }) {
  const [seg, setSeg] = React.useState<"one" | "two" | "three">("two");
  return oneOff
    ? <Segmented label="Count, one off" value={seg} onPick={setSeg} options={OPTIONS.map(([v, t]) => ({ value: v, label: t, disabled: v === "three" }))} />
    : <Segmented label="Count" options={OPTIONS} value={seg} onPick={setSeg} />;
}
// The kit's page (/kit/states) draws this row.
export const SEGMENTED_ROWS: Sample[] = [
  ["One of a few", [
    ["normal", <Picks />],
    ["hover", <Segmented label="Count hover" options={OPTIONS} value="two" demo="hover" />],
    ["focus", <Segmented label="Count focus" options={OPTIONS} value="two" demo="focus" />],
    ["read-only", <Segmented label="Count read-only" options={OPTIONS} value="two" readOnly />],
    ["off", <Segmented label="Count off" options={OPTIONS} value="two" disabled />],
    ["one option off", <Picks oneOff />],
  ]],
];
export const AllStates: StoryObj<typeof Segmented> = { render: drawn(SEGMENTED_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Segmented> = {
  render: () => <States><State name="empty"><Segmented label="Empty" options={OPTIONS} value={null} /></State></States>,
};
