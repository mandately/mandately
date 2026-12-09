import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "./controls";
import { FeedCard, FeedDue, RuleTip } from "./feed-card";
import { IssueRef } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof FeedCard> = { title: "Kit/Feed card", component: FeedCard,
  args: { tag: "Your go", label: "Your go WX-3", title: "Merge the export change", children: <p className="m-0">A held path changed.</p> } };
export default meta;
export const AnAsk: StoryObj<typeof FeedCard> = {};
export const AllStates: StoryObj<typeof FeedCard> = {
  render: () => (
    <States>
      <State name="an ask: its key, its age, what happens with no answer, its reply and rule">
        <FeedCard tag="Your go" label="Your go WX-3" head={<IssueRef issue="WX-3" />} aside={<span className="hint text-small text-muted">2 h</span>}
          title="Merge the export change" due={<FeedDue>If no answer: it waits.</FeedDue>} acts={<Button tone="primary">Go</Button>}
          why={<RuleTip rule={{ file: "classes.yml", key: "go" }} />}><p className="m-0">A held path changed.</p></FeedCard>
      </State>
      <State name="late work: amber">
        <FeedCard tag="Work past its time limit" tone="warn" label="Late WX-4" head={<IssueRef issue="WX-4" />} title="Fix the sign-in"
          due={<FeedDue>Clears when a pass of the watch no longer finds it.</FeedDue>} acts={<Button tone="ghost">Open WX-4</Button>} />
      </State>
      <State name="something broke: red, with its detail box">
        <FeedCard tag="Main is red" tone="bad" label="Main is red" title="`ci` in api, failure since 18:40"
          box={<p className="m-0 text-small">Flaky on main: `ci` in web, 2 times.</p>} acts={<Button tone="ghost">Pull requests</Button>} />
      </State>
    </States>
  ),
};
