import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Confirm } from "./confirm";
import { drawn, State, States, type Sample } from "./story-states";

function Asking({ hooks }: { hooks?: boolean }) {
  const [open, setOpen] = React.useState(false);
  return (
    <Confirm label="Use its own token" tone="primary" yes="Use its own token" open={open} onOpenChange={setOpen} onYes={() => setOpen(false)}
      question="Mandately's posts and reads move to the new token. Your agents' pushes stay on your sign-in."
      {...(hooks ? { askHooks: { "data-use-own-confirm": "" }, yesHooks: { "data-use-own-yes": "" }, buttonHooks: { "data-use-own-ask": "" } } : {})} />
  );
}
const meta: Meta<typeof Confirm> = { title: "Kit/Confirm", component: Confirm, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
const shut = { open: false, onOpenChange: () => {}, onYes: () => {} };
// The kit's page (/kit/states) draws this row.
export const CONFIRM_ROWS: Sample[] = [
  ["A press that asks first", [
    ["closed", <Confirm label="Propose" tone="primary" {...shut} yes="Open the pull request" question="Propose it?" />],
    ["refused", <Confirm label="Rerun" {...shut} yes="Rerun" question="Rerun it?" refused="The sign-in is not proven yet." />],
    ["off", <Confirm label="Propose" tone="primary" disabled {...shut} yes="Open the pull request" question="Propose it?" />],
  ]],
];
export const AllStates: StoryObj<typeof Confirm> = { render: drawn(CONFIRM_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Confirm> = {
  render: () => (
    <States>
      <State name="normal"><Asking /></State>
      <State name="today's hooks on its question, Yes and button"><Asking hooks /></State>
    </States>
  ),
};
