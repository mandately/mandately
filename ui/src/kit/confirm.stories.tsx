import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Confirm } from "./confirm";
import { State, States } from "./story-states";

function Asking({ hooks }: { hooks?: boolean }) {
  const [open, setOpen] = React.useState(false);
  return (
    <Confirm label="Use its own token" tone="primary" yes="Use its own token" open={open} onOpenChange={setOpen} onYes={() => setOpen(false)}
      question="Mandately's posts and reads move to the new token. Your agents' pushes stay on your sign-in."
      {...(hooks ? { askHooks: { "data-use-own-confirm": "" }, yesHooks: { "data-use-own-yes": "" }, buttonHooks: { "data-use-own-ask": "" } } : {})} />
  );
}
const meta: Meta<typeof Confirm> = { title: "Kit/Confirm", component: Confirm };
export default meta;
export const AllStates: StoryObj<typeof Confirm> = {
  render: () => (
    <States>
      <State name="normal"><Asking /></State>
      <State name="today's hooks on its question, Yes and button"><Asking hooks /></State>
    </States>
  ),
};
