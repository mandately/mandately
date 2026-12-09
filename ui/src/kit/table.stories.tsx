import type { Meta, StoryObj } from "@storybook/react-vite";
import { Badge, Empty, ErrorState, Table, TableState } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Table> = { title: "Kit/Table", component: Table };
export default meta;
export const AllStates: StoryObj<typeof Table> = {
  render: () => (
    <div className="grid gap-card">
      <Table head={["Issue", "State", "Waits on"]} caption="Sample rows">
        <tr><td>WX-3</td><td><Badge tone="warn">Held</Badge></td><td>Ann Kim</td></tr>
        <tr><td>WX-7</td><td><Badge tone="ok">Merged</Badge></td><td>Nobody</td></tr>
      </Table>
      <States>
        <State name="loading"><Table head={["Issue", "State"]}><TableState columns={2} state="loading" /></Table></State>
        <State name="empty"><Table head={["Issue", "State"]}><TableState columns={2} state="empty"><Empty>Nothing waits here.</Empty></TableState></Table></State>
        <State name="error"><Table head={["Issue", "State"]}><TableState columns={2} state="error"><ErrorState error="The stack refused this read." /></TableState></Table></State>
      </States>
    </div>
  ),
};
