import type { Meta, StoryObj } from "@storybook/react-vite";
import { FirstRows } from "./first-rows";
import { State, States } from "./story-states";

const meta: Meta = { title: "Kit/First rows, then Show all" };
export default meta;
const rows = (n: number) => Array.from({ length: n }, (_, i) => `WX-${i + 1}`);
const List = ({ n }: { n: number }) => (
  <FirstRows rows={rows(n)} first={5} noun="asks">
    {(shown, more) => <div className="grid gap-gap"><ol className="m-0 grid gap-inline pl-card">{shown.map((r) => <li key={r}>{r}</li>)}</ol>{more}</div>}
  </FirstRows>
);
export const AllStates: StoryObj = {
  render: () => (
    <States>
      <State name="more than five"><List n={8} /></State>
      <State name="five or fewer"><List n={4} /></State>
    </States>
  ),
};
