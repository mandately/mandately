import type { Meta, StoryObj } from "@storybook/react-vite";
import { AsOf, Empty, ErrorState, NotBuilt, NotBuiltSays, NotRead, Skeleton } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Skeleton> = { title: "Kit/Reading, empty, error, not read, not built", component: Skeleton };
export default meta;
export const AllStates: StoryObj<typeof Skeleton> = {
  render: () => (
    <States>
      <State name="skeleton"><Skeleton lines={3} /></State>
      <State name="empty"><Empty>Nothing waits here.</Empty></State>
      <State name="error"><ErrorState error="The stack refused this read: its ledger is busy." /></State>
      <State name="not read yet"><NotRead run="mand inbox" /></State>
      <State name="not built yet"><NotBuilt label="Add a milestone" keyName="milestones" what="milestones on a project" issue="STK-3822" /></State>
      <State name="not built yet, alone"><NotBuiltSays what="issue age and burn-up" issue="STK-3667" /></State>
      <State name="as of"><AsOf iso="2026-11-26T14:05:00Z" /></State>
    </States>
  ),
};
