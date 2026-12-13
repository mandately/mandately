import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Toast } from "@base-ui/react/toast";
import { Button, Field, Input, NativeSelect } from "./controls";
import { Dialog, Drawer, toasts } from "./overlays";
import { drawn, type Sample } from "./story-states";

const meta: Meta = { title: "Kit/Dialog, drawer, toast", excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;

const DISCARD = { title: "Discard the draft?", ok: "Discard", tone: "danger", children: <p className="m-0">Its 2 changes are lost.</p> } as const;
const NEW_ROLE = { kicker: "New", title: "A new role", about: "It is added to the draft.", ok: "Add the role" };
const DRAWER_FIELDS = <>
  <Field label="Name" hint="Letters, digits and dashes."><Input defaultValue="reviewer" /></Field>
  <Field label="Model"><NativeSelect options={[["sonnet", "Sonnet"], ["opus", "Opus"]]} defaultValue="sonnet" /></Field>
</>;
const showTwo = () => {
  toasts.add({ title: "Saved", description: "The draft is kept." });
  toasts.add({ title: "Refused", description: "The board refused the word.", type: "error" });
};
// a button that opens its dialog or its drawer
function Opens({ drawer = false }: { drawer?: boolean }) {
  const [open, setOpen] = React.useState(false);
  return drawer ? <>
    <Button onClick={() => setOpen(true)} data-open-drawer="">Open the drawer</Button>
    <Drawer open={open} onOpenChange={setOpen} {...NEW_ROLE} onOk={() => setOpen(false)}>{DRAWER_FIELDS}</Drawer>
  </> : <>
    <Button onClick={() => setOpen(true)} data-open-dialog="">Open the dialog</Button>
    <Dialog open={open} onOpenChange={setOpen} {...DISCARD} onOk={() => setOpen(false)} />
  </>;
}
// The kit's page (/kit/states) draws this row.
export const OVERLAY_ROWS: Sample[] = [
  ["Dialog, drawer, toast", [
    ["dialog", <Opens />],
    ["drawer", <Opens drawer />],
    ["toast", <Button data-open-toast="" onClick={showTwo}>Show 2 toasts</Button>],
  ]],
];
export const AllStates: StoryObj = { render: drawn(OVERLAY_ROWS) };
export const DialogOpen: StoryObj = { render: () => <Dialog open {...DISCARD} /> };
export const DialogRefused: StoryObj = { render: () => <Dialog open {...DISCARD} refused="The stack refused it: the draft moved." /> };
export const DrawerOpen: StoryObj = { render: () => <Drawer open {...NEW_ROLE}>{DRAWER_FIELDS}</Drawer> };
function Shown() {
  const { toasts: list } = Toast.useToastManager();
  return (
    <div className="grid max-w-panel gap-gap">
      <Button onClick={showTwo}>Show 2 toasts</Button>
      {list.length ? null : <p className="m-0 text-small text-muted">Toasts show at the page's corner.</p>}
    </div>
  );
}
export const Toasts: StoryObj = { render: () => <Shown />, play: async () => showTwo() };
