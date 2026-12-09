import type { Meta, StoryObj } from "@storybook/react-vite";
import { RuleRef } from "./parts";
import { OWN_ROWS, TRIGGER_ROWS } from "./samples";
import { RulesTable } from "./setting-fields";
import { State, States } from "./story-states";

const meta: Meta<typeof RulesTable> = { title: "Kit/Rules, read-only", component: RulesTable,
  args: { caption: "The merge check", numbered: true, rows: OWN_ROWS } };
export default meta;
export const Locked: StoryObj<typeof RulesTable> = {};
export const AllStates: StoryObj<typeof RulesTable> = {
  render: () => (
    <States>
      <State name="locked, numbered"><RulesTable caption="The merge check" numbered rows={OWN_ROWS} /></State>
      <State name="each row's rule">
        <RulesTable caption="A trigger's rows" locks={false} rows={TRIGGER_ROWS.map((r, i) => ({ ...r,
          under: <RuleRef rule={{ file: "shift.yml", key: `triggers.sev1.rows[${i}]` }} /> }))} />
      </State>
      <State name="stacked on a phone"><RulesTable caption="A trigger's rows, stacked" locks={false} stack rows={TRIGGER_ROWS} /></State>
      <State name="empty"><RulesTable caption="No rows" rows={[]} /></State>
    </States>
  ),
};
