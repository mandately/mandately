import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Confirm } from "./confirm";
import { FormingList } from "./forming";
import { SAMPLE_FORMING } from "./samples";
import { State, States } from "./story-states";

function Ask() {
  const [open, setOpen] = React.useState(false);
  return <Confirm label="Propose" tone="primary" open={open} onOpenChange={setOpen} onYes={() => setOpen(false)} yes="Open the pull request"
    question={'Propose "Class C work starts without a release"? It changes one line of .mandately/classes.yml, as a pull request.'} />;
}

const meta: Meta<typeof FormingList> = { title: "Kit/Rules forming and a press that asks first", component: FormingList,
  args: { rows: SAMPLE_FORMING, none: "Nothing is forming: no answer was given 3 times.", state: "read" } };
export default meta;
export const Rows: StoryObj<typeof FormingList> = {};
export const AllStates: StoryObj<typeof FormingList> = {
  render: () => (
    <States>
      <State name="a press that asks first"><Ask /></State>
      <State name="refused"><Confirm label="Rerun" open={false} onOpenChange={() => {}} onYes={() => {}} yes="Rerun" question="Rerun it?" refused="The sign-in is not proven yet." /></State>
      <State name="reading"><FormingList rows={[]} none="" state="reading" /></State>
      <State name="nothing forming"><FormingList rows={[]} none="Nothing is forming: no answer was given 3 times." state="read" /></State>
      <State name="failed"><FormingList rows={[]} none="" state={{ error: "The stack refused this read: its ledger is busy." }} /></State>
      <State name="not read"><FormingList rows={[]} none="" state="local" /></State>
    </States>
  ),
};
