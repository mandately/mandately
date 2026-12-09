import type { Meta, StoryObj } from "@storybook/react-vite";
import { Tabs } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Tabs> = { title: "Kit/Tabs", component: Tabs,
  args: { label: "Sample tabs", value: "open", tabs: [{ value: "open", label: "Open", count: 3 }, { value: "closed", label: "Closed" }] } };
export default meta;
export const Chosen: StoryObj<typeof Tabs> = {};
export const AllStates: StoryObj<typeof Tabs> = {
  render: () => (
    <States>
      <State name="normal"><Tabs label="Normal" value="open" tabs={[{ value: "open", label: "Open", count: 3 }, { value: "closed", label: "Closed" }]} /></State>
      <State name="hover"><Tabs label="Hover" value="open" tabs={[{ value: "open", label: "Open" }, { value: "closed", label: "Closed", demo: "hover" }]} /></State>
      <State name="focus"><Tabs label="Focus" value="open" tabs={[{ value: "open", label: "Open", demo: "focus" }, { value: "closed", label: "Closed" }]} /></State>
      <State name="wrapped"><div className="max-w-tile"><Tabs label="Wrapped" value="off" wrap tabs={[{ value: "off", label: "What is off", count: 3 },
        { value: "sits", label: "Where work sits" }, { value: "controls", label: "Controls" }, { value: "said", label: "Said, 2 weeks" },
        { value: "adoption", label: "Adoption" }]} /></div></State>
      <State name="off"><Tabs label="Off" value="open" tabs={[{ value: "open", label: "Open" }, { value: "closed", label: "Closed", disabled: true }]} /></State>
    </States>
  ),
};
