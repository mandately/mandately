import type { Meta, StoryObj } from "@storybook/react-vite";
import { AsOf, NotBuilt, NotBuiltSays, NotRead, Skeleton } from "./parts";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Skeleton> = { title: "Kit/Reading, empty, error, not read, not built", component: Skeleton,
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
// The kit's page (/kit/states) draws this row.
export const NOT_BUILT_ROWS: Sample[] = [
  ["Not built, not read", [
    ["not built", <NotBuilt label="Add a milestone" keyName="milestones" what="milestones on a project" issue="STK-3822" />],
    ["not built, alone", <NotBuiltSays what="issue age and burn-up" issue="STK-3667" />],
    ["not read", <NotRead run="mand inbox" />],
    ["as of", <AsOf iso="2026-11-26T14:05:00Z" />],
  ]],
];
export const AllStates: StoryObj<typeof Skeleton> = { render: drawn(NOT_BUILT_ROWS) };
