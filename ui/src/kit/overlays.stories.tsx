import type { Meta, StoryObj } from "@storybook/react-vite";
import { Field, Input, NativeSelect } from "./controls";
import { Dialog, Drawer, toasts } from "./overlays";
import { Button } from "./controls";
import { Toast } from "@base-ui/react/toast";

const meta: Meta = { title: "Kit/Dialog, drawer, toast" };
export default meta;
export const DialogOpen: StoryObj = {
  render: () => (
    <Dialog open title="Discard the draft?" ok="Discard" tone="danger"><p className="m-0">Its 2 changes are lost.</p></Dialog>
  ),
};
export const DialogRefused: StoryObj = {
  render: () => (
    <Dialog open title="Discard the draft?" ok="Discard" tone="danger" refused="The stack refused it: the draft moved."><p className="m-0">Its 2 changes are lost.</p></Dialog>
  ),
};
export const DrawerOpen: StoryObj = {
  render: () => (
    <Drawer open kicker="New" title="A new role" about="It is added to the draft." ok="Add the role">
      <Field label="Name" hint="Letters, digits and dashes."><Input defaultValue="reviewer" /></Field>
      <Field label="Model"><NativeSelect options={[["sonnet", "Sonnet"], ["opus", "Opus"]]} defaultValue="sonnet" /></Field>
    </Drawer>
  ),
};
function Shown() {
  const { toasts: list } = Toast.useToastManager();
  return (
    <div className="grid max-w-panel gap-gap">
      <Button onClick={() => { toasts.add({ title: "Saved", description: "The draft is kept." });
        toasts.add({ title: "Refused", description: "The board refused the word.", type: "error" }); }}>Show 2 toasts</Button>
      {list.length ? null : <p className="m-0 text-small text-muted">Toasts show at the page's corner.</p>}
    </div>
  );
}
export const Toasts: StoryObj = { render: () => <Shown />, play: async () => {
  toasts.add({ title: "Saved", description: "The draft is kept." });
  toasts.add({ title: "Refused", description: "The board refused the word.", type: "error" });
} };
