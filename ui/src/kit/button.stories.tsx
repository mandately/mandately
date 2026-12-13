import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button, linkLook } from "./controls";
import { LinkButton } from "./link";
import { drawn, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Button> = { title: "Kit/Button", component: Button, args: { children: "Save", tone: "quiet" },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Quiet: StoryObj<typeof Button> = {};
export const Primary: StoryObj<typeof Button> = { args: { tone: "primary" } };

// The kit's page (/kit/states) draws these rows.
export const BUTTON_ROWS: Sample[] = [
  ...(["quiet", "primary", "ghost", "danger"] as const).map((tone): Sample => [`Button: ${tone}`, [
    ["normal", <Button tone={tone}>Save</Button>],
    ["hover", <Button tone={tone} data-demo="hover">Save</Button>],
    ["focus", <Button tone={tone} data-demo="focus">Save</Button>],
    ["off", <Button tone={tone} disabled>Save</Button>],
    ["loading", <Button tone={tone} busy>Saving</Button>],
  ]]),
  ["A link with the look", [
    ["normal", <LinkButton href="https://example.com">Open on the board</LinkButton>],
    ["hover", <LinkButton href="https://example.com" data-demo="hover">Open on the board</LinkButton>],
    ["focus", <LinkButton href="https://example.com" data-demo="focus">Open on the board</LinkButton>],
  ]],
];
export const AllStates: StoryObj<typeof Button> = { render: drawn(BUTTON_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Button> = {
  render: () => (
    <States>
      <State name="a link with the look, primary (out of the app, in a new tab; `to` an address of the app needs its router)">
        <LinkButton href="https://example.com" tone="primary">Primary</LinkButton>
      </State>
      <State name="a button that reads as a link in its sentence (linkLook)">
        <p className="m-0 text-small">3 more rows. <button type="button" className={linkLook("font-text text-small")}>Show all</button></p>
      </State>
    </States>
  ),
};
