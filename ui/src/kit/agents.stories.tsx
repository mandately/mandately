import type { Meta, StoryObj } from "@storybook/react-vite";
import { AgentsOf, RoleCards } from "./agents";
import { drawn, type Sample } from "./story-states";

/** Roles as /api/state lists them, and agents as /api/agents reads them. */
const ROLES = [
  { path: "roles/builder.md", title: "Builder", front: { does: "Builds a planned item and opens its change.", may: ["build"], identity: { agent: "Builder" }, model: "sonnet", capacity: 2, zone: "boxes" } },
  { path: "roles/reviewer.md", title: "Reviewer", front: { does: "Reviews a change before it merges.", may: ["review", "check"], identity: { agent: "Reviewer" }, model: "opus" } },
  { path: "roles/planner.md", title: "Planner", front: { does: "Shapes a request into a plan.", may: ["plan"], identity: "mandately" } },
];
const AGENTS = [
  { name: "Builder", board: { runtime: { provider: "claude", name: "box-1", status: "online" }, model: "sonnet", tools: true }, signin: { state: "proven", at: "2026-11-26T10:00:00Z" } },
  { name: "Reviewer", board: { runtime: { provider: "claude", name: "box-2", status: "offline" } }, signin: null },
];

const meta: Meta<typeof RoleCards> = { title: "Kit/Who does the work", component: RoleCards, args: { roles: ROLES, verb: "build" },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Roles: StoryObj<typeof RoleCards> = {};
// The kit's page (/kit/states) draws this row.
export const AGENT_ROWS: Sample[] = [
  ["Roles and the agent behind each", [
    ["roles that may build", <RoleCards roles={ROLES} verb="build" />],
    ["no role may", <RoleCards roles={ROLES} verb="ship" />],
    ["the agent behind each", <AgentsOf names={["Builder", "Reviewer", "Planner"]} agents={AGENTS} />],
  ]],
];
export const AllStates: StoryObj<typeof RoleCards> = { render: drawn(AGENT_ROWS) };
