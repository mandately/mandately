import type { Meta, StoryObj } from "@storybook/react-vite";
import { Badge, Empty, ErrorState, Table, TableState } from "./parts";
import { drawn, KitRow, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Table> = { title: "Kit/Table", component: Table, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
// The kit's page (/kit/states) draws this card.
export const TABLE_ROWS: Sample[] = [
  <KitRow name="Table">
    <Table head={["Issue", "State", "Waits on"]} caption="Sample rows">
      <tr><td>WX-3</td><td><Badge tone="warn">Held</Badge></td><td>Ann Kim</td></tr>
      <tr><td>WX-7</td><td><Badge tone="ok">Merged</Badge></td><td>Nobody</td></tr>
    </Table>
    <State name="wide: it scrolls inside its own box">
      <Table data-kit-wide="" head={["Issue", "State", "Waits on", "Playbook", "Phase", "Class", "Opened", "Last word"]} caption="Sample wide rows">
        <tr><td>WX-3</td><td><Badge tone="warn">Held</Badge></td><td>Ann Kim</td><td>change</td><td>in_review</td><td>C</td><td>2026-11-19</td><td>release, by Ann Kim</td></tr>
        <tr><td>WX-7</td><td><Badge tone="ok">Merged</Badge></td><td>Nobody</td><td>defect</td><td>done</td><td>D</td><td>2026-11-20</td><td>go, by Bo Lind</td></tr>
      </Table>
    </State>
    <States>
      <State name="loading"><Table head={["Issue", "State"]}><TableState columns={2} state="loading" /></Table></State>
      <State name="empty"><Table head={["Issue", "State"]}><TableState columns={2} state="empty"><Empty>Nothing waits here.</Empty></TableState></Table></State>
      <State name="error"><Table head={["Issue", "State"]}><TableState columns={2} state="error"><ErrorState error="The stack refused this read." /></TableState></Table></State>
    </States>
  </KitRow>,
];
export const AllStates: StoryObj<typeof Table> = { render: drawn(TABLE_ROWS) };
