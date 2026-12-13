import type { Meta, StoryObj } from "@storybook/react-vite";
import { Badge, Chip, ClassBadge, Empty } from "./parts";
import { drawn, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Badge> = { title: "Kit/Badge and chip", component: Badge, args: { children: "Passed", tone: "ok" },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Tone: StoryObj<typeof Badge> = {};
// The kit's page (/kit/states) draws this row.
export const BADGE_ROWS: Sample[] = [
  ["Badges and chips", [
    ["tones", <div className="flex flex-wrap gap-gap"><Badge>Neutral</Badge><Badge tone="ok">Passed</Badge><Badge tone="warn">Near its cap</Badge><Badge tone="bad">Refused</Badge></div>],
    ["chips", <div className="chips flex flex-wrap gap-inline"><Chip>roles/builder.md</Chip><Chip onRemove={() => {}} removeLabel="Take reviewer off">reviewer</Chip></div>],
    ["empty", <Empty>No chips yet.</Empty>],
  ]],
];
export const AllStates: StoryObj<typeof Badge> = { render: drawn(BADGE_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Badge> = {
  render: () => (
    <States>
      <State name="an impact class"><div className="flex flex-wrap gap-gap"><ClassBadge name="internal and reversible" letter="D" /><ClassBadge name="what users see" letter="C" /><ClassBadge letter="B" /></div></State>
    </States>
  ),
};
