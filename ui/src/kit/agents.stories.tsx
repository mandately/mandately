import type { Meta, StoryObj } from "@storybook/react-vite";
import { AgentsOf, RoleCards } from "./agents";
import { AGENTS, ROLES } from "./samples";
import { State, States } from "./story-states";

const meta: Meta<typeof RoleCards> = { title: "Kit/Who does the work", component: RoleCards, args: { roles: ROLES, verb: "build" } };
export default meta;
export const Roles: StoryObj<typeof RoleCards> = {};
export const AllStates: StoryObj<typeof RoleCards> = {
  render: () => (
    <States>
      <State name="roles that may build"><RoleCards roles={ROLES} verb="build" /></State>
      <State name="no role may"><RoleCards roles={ROLES} verb="ship" /></State>
      <State name="the agent behind each"><AgentsOf names={["Builder", "Reviewer", "Planner"]} agents={AGENTS} /></State>
    </States>
  ),
};
