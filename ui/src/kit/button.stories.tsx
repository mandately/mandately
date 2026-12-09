import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button, linkLook } from "./controls";
import { LinkButton } from "./link";
import { State, States } from "./story-states";

const meta: Meta<typeof Button> = { title: "Kit/Button", component: Button, args: { children: "Save", tone: "quiet" } };
export default meta;
export const Quiet: StoryObj<typeof Button> = {};
export const Primary: StoryObj<typeof Button> = { args: { tone: "primary" } };
export const AllStates: StoryObj<typeof Button> = {
  render: () => (
    <States>
      {(["quiet", "primary", "ghost", "danger"] as const).map((tone) => (
        <State key={tone} name={tone}>
          <div className="flex flex-wrap gap-gap">
            <Button tone={tone}>Save</Button><Button tone={tone} data-demo="hover">Hover</Button>
            <Button tone={tone} data-demo="focus">Focus</Button><Button tone={tone} disabled>Off</Button>
            <Button tone={tone} busy>Saving</Button>
          </div>
        </State>
      ))}
      <State name="a link with the look (out of the app, in a new tab; `to` an address of the app needs its router)">
        <div className="flex flex-wrap gap-gap">
          <LinkButton href="https://example.com">Open on the board</LinkButton>
          <LinkButton href="https://example.com" data-demo="hover">Hover</LinkButton>
          <LinkButton href="https://example.com" data-demo="focus">Focus</LinkButton>
          <LinkButton href="https://example.com" tone="primary">Primary</LinkButton>
        </div>
      </State>
      <State name="a button that reads as a link in its sentence (linkLook)">
        <p className="m-0 text-small">3 more rows. <button type="button" className={linkLook("font-text text-small")}>Show all</button></p>
      </State>
    </States>
  ),
};
