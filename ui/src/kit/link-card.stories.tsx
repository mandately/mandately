import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "./controls";
import type { DrawerAt } from "./drawer";
import { LinkCard } from "./link-card";
import { Hint, Label } from "./parts";
import { State, States } from "./story-states";

const drawer: DrawerAt = { item: "board", href: (i) => `#${i}`, open: () => {}, close: () => {}, back: () => null };
const body = (kicker: string, name: string, says: string) => (
  <><Label as="span">{kicker}</Label><span className="font-heading text-subheading">{name}</span><Hint>{says}</Hint></>
);

const meta: Meta<typeof LinkCard> = { title: "Kit/Link card", component: LinkCard,
  args: { href: "https://example.com", children: body("The board", "Multica", "3 open issues") } };
export default meta;
export const OutOfTheApp: StoryObj<typeof LinkCard> = {};
export const AllStates: StoryObj<typeof LinkCard> = {
  render: () => (
    <States>
      <State name="a link out, a new tab"><LinkCard href="https://example.com">{body("The charts", "Grafana", "Open the dashboards")}</LinkCard></State>
      <State name="opens a drawer, the one open marked">
        <div className="grid gap-gap wide:grid-cols-2">
          <LinkCard drawer={drawer} item="board" on>{body("Board", "Multica", "Connected")}</LinkCard>
          <LinkCard drawer={drawer} item="code">{body("Code", "GitHub", "Connected")}</LinkCard>
        </div>
      </State>
      <State name="quiet: still opens"><LinkCard href="https://example.com" quiet>{body("A word", "ship", "Only the owner says it")}</LinkCard></State>
      <State name="off: the stack lacks its address"><LinkCard off>{body("The clock", "Hatchet", "Set HATCHET_URL to link it.")}<Button disabled className="justify-self-start">Open the runs</Button></LinkCard></State>
      <State name="does its own thing inside"><LinkCard>{body("The record", "Ledger", "Signed as the owner.")}<Button tone="primary" className="justify-self-start">Export the signed record</Button></LinkCard></State>
    </States>
  ),
};
