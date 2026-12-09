import type { Meta, StoryObj } from "@storybook/react-vite";
import { SampleSession } from "@/lib/rights";
import { LinkCard } from "./link-card";
import { FileLink } from "./link";
import { RuleRef } from "./parts";
import { AS_BO, State, States } from "./story-states";

const meta: Meta<typeof RuleRef> = { title: "Kit/The rule that decides it", component: RuleRef,
  args: { rule: { file: "classes.yml", key: "classes.C.merge" } } };
export default meta;
export const Rule: StoryObj<typeof RuleRef> = {};
// A rules file links its docs page after its name (DocsLink, row 2.118): the sample session's `rules_docs`.
export const AllStates: StoryObj<typeof RuleRef> = {
  render: () => (
    <SampleSession.Provider value={AS_BO}>
      <States>
        <State name="normal"><RuleRef rule={{ file: "classes.yml", key: "classes.C.merge" }} /></State>
        <State name="with its definition"><RuleRef rule={{ file: "core/metrics.py", key: "release_to_done_median_h" }} said="median hours from release to done" /></State>
        <State name="with a why"><RuleRef rule={{ file: "roles/builder.md", key: "capacity" }} sep=": " said="2 of 2 slots taken" /></State>
        <State name="a long path"><RuleRef as="p" rule={{ file: ".mandately/roles/reviewers/security-reviewer.md", key: "front.capacity" }} /></State>
        <State name="a skill"><RuleRef rule={{ file: "skills/review/SKILL.md", key: "name" }} /></State>
        <State name="no docs page"><RuleRef rule={{ file: "standards.yml", key: "rows" }} /></State>
        <State name="inside a link"><LinkCard to="/inbox"><RuleRef rule={{ file: "people.yml", key: "roles.release" }} /></LinkCard></State>
        <State name="inside a button"><button type="button"><RuleRef rule={{ file: "lifecycle.yml", key: "asks" }} /></button></State>
        <State name="a file in Files"><FileLink path="people.yml">people.yml</FileLink></State>
        <State name="no rule"><RuleRef rule={null} /></State>
      </States>
    </SampleSession.Provider>
  ),
};
