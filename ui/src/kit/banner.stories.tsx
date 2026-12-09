import type { Meta, StoryObj } from "@storybook/react-vite";
import { Banner, Status } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Banner> = { title: "Kit/Banner", component: Banner, args: { title: "Writes are off", tone: "warn", children: "Nothing is written to the board." } };
export default meta;
export const Warning: StoryObj<typeof Banner> = {};
export const AllStates: StoryObj<typeof Banner> = {
  render: () => (
    <States>
      <State name="quiet"><Banner quiet title="The watch read the board">2 minutes ago.</Banner></State>
      <State name="warning"><Banner tone="warn" title="Writes are off">Nothing is written to the board.</Banner></State>
      <State name="error"><Banner tone="bad" title="The stack does not answer">The page reads again in a minute.</Banner></State>
      <State name="status lines"><Status tone="ok">Saved.</Status><Status tone="warn">Near its cap.</Status><Status tone="bad">Refused: no right.</Status></State>
    </States>
  ),
};
