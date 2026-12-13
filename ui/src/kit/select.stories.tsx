import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { NativeSelect } from "./controls";
import { drawn, type Sample } from "./story-states";

const PICKS = [["daily", "Every day"], ["weekly", "Every week"], ["never", "Never"]] as const;
const meta: Meta<typeof NativeSelect> = { title: "Kit/Native select", component: NativeSelect,
  args: { "aria-label": "How often", options: PICKS, defaultValue: "weekly" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Editable: StoryObj<typeof NativeSelect> = {};

function Picked() {
  const [pick, setPick] = React.useState<string>("weekly");
  return <NativeSelect aria-label="How often" options={PICKS} value={pick} onChange={(e) => setPick(e.target.value)} />;
}
// The kit's page (/kit/states) draws this row.
export const SELECT_ROWS: Sample[] = [
  ["Select (native)", [
    ["normal", <Picked />],
    ["hover", <NativeSelect aria-label="How often hover" options={PICKS} defaultValue="weekly" data-demo="hover" />],
    ["focus", <NativeSelect aria-label="How often focus" options={PICKS} defaultValue="weekly" data-demo="focus" />],
    ["read-only", <NativeSelect aria-label="How often read-only" options={PICKS} value="weekly" readOnly />],
    ["off", <NativeSelect aria-label="How often off" options={PICKS} value="weekly" disabled />],
    ["error", <NativeSelect aria-label="How often error" options={PICKS} defaultValue="never" invalid />],
    ["empty", <NativeSelect aria-label="How often empty" options={[["", "Nothing to choose yet"]]} value="" disabled />],
  ]],
];
export const AllStates: StoryObj<typeof NativeSelect> = { render: drawn(SELECT_ROWS) };
