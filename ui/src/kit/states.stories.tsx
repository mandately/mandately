import type { Meta, StoryObj } from "@storybook/react-vite";
import { AsOf, NotRead, Skeleton } from "./parts";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Skeleton> = { title: "Kit/Reading, empty, error, not read", component: Skeleton,
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
// The kit's page (/kit/states) draws this row.
export const NOT_READ_ROWS: Sample[] = [
  ["Not read", [
    ["not read", <NotRead run="mand inbox" />],
    ["as of", <AsOf iso="2026-11-26T14:05:00Z" />],
  ]],
];
export const AllStates: StoryObj<typeof Skeleton> = { render: drawn(NOT_READ_ROWS) };
