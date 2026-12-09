import type { Meta, StoryObj } from "@storybook/react-vite";
import { Badge, Chip, ClassBadge } from "./parts";
import { Empty } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Badge> = { title: "Kit/Badge and chip", component: Badge, args: { children: "Passed", tone: "ok" } };
export default meta;
export const Tone: StoryObj<typeof Badge> = {};
export const AllStates: StoryObj<typeof Badge> = {
  render: () => (
    <States>
      <State name="badges"><div className="flex flex-wrap gap-gap"><Badge>Neutral</Badge><Badge tone="ok">Passed</Badge><Badge tone="warn">Near its cap</Badge><Badge tone="bad">Refused</Badge></div></State>
      <State name="an impact class"><div className="flex flex-wrap gap-gap"><ClassBadge name="internal and reversible" letter="D" /><ClassBadge name="what users see" letter="C" /><ClassBadge letter="B" /></div></State>
      <State name="chips"><div className="chips flex flex-wrap gap-inline"><Chip>roles/builder.md</Chip><Chip onRemove={() => {}} removeLabel="Take reviewer off">reviewer</Chip></div></State>
      <State name="empty"><Empty>No chips yet.</Empty></State>
    </States>
  ),
};
