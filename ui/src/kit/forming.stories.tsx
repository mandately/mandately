import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Confirm } from "./confirm";
import { FormingList, type Forming } from "./forming";
import { drawn, KitRow, State, States, type Sample } from "./story-states";

const FORMING_BASE = { rule: "classes.C.start", title: "Class C work starts without a release", word: "release", klass: "C",
  issues: ["WX-7", "WX-8", "WX-9"], by: "Ann Smith", at: "2026-11-26T14:05:00Z", can_propose: true, can_decide: true, count: 3, of: 3 };
// Rules forming in each state.
const SAMPLE_FORMING: Forming[] = [
  { ...FORMING_BASE, state: "ready" },
  { ...FORMING_BASE, rule: "classes.D.merge", title: "Class D changes merge on a passed review", word: "go", klass: "D", issues: ["WX-4", "WX-5"], count: 2, state: "forming" },
  { ...FORMING_BASE, rule: "classes.B.start", title: "Class B work starts on the Planner's draft", klass: "B", state: "deferred" },
  { ...FORMING_BASE, rule: "classes.E.merge", title: "Class E changes merge alone", word: "go", klass: "E", state: "open", url: "#", pull_request: "wexby/api#12" },
  { ...FORMING_BASE, rule: "classes.A.start", title: "Class A work starts without a release", klass: "A", state: "never" },
];

function Ask() {
  const [open, setOpen] = React.useState(false);
  return <Confirm label="Propose" tone="primary" open={open} onOpenChange={setOpen} onYes={() => setOpen(false)} yes="Open the pull request"
    question={'Propose "Class C work starts without a release"? It changes one line of .mandately/classes.yml, as a pull request.'} />;
}

const NONE = "Nothing is forming: no answer was given 3 times.";
const meta: Meta<typeof FormingList> = { title: "Kit/Rules forming and a press that asks first", component: FormingList,
  args: { rows: SAMPLE_FORMING, none: NONE, state: "read" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Rows: StoryObj<typeof FormingList> = {};
// The kit's page (/kit/states) draws this card.
export const FORMING_ROWS: Sample[] = [
  <KitRow name="Rules forming">
    <FormingList rows={SAMPLE_FORMING} none="" state="read" />
    <States>
      <State name="reading"><FormingList rows={[]} none="" state="reading" /></State>
      <State name="nothing forming"><FormingList rows={[]} none={NONE} state="read" /></State>
      <State name="failed"><FormingList rows={[]} none="" state={{ error: "The stack refused this read: its ledger is busy." }} /></State>
    </States>
  </KitRow>,
];
export const AllStates: StoryObj<typeof FormingList> = { render: drawn(FORMING_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof FormingList> = {
  render: () => (
    <States>
      <State name="a press that asks first"><Ask /></State>
      <State name="not read"><FormingList rows={[]} none="" state="local" /></State>
    </States>
  ),
};
