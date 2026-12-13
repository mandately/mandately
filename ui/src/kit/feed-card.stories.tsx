import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "./controls";
import { FeedCard, FeedDue, RuleTip } from "./feed-card";
import { IssueRef } from "./parts";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof FeedCard> = { title: "Kit/Feed card", component: FeedCard,
  args: { tag: "Your go", label: "Your go WX-3", title: "Merge the export change", children: <p className="m-0">A held path changed.</p> },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const AnAsk: StoryObj<typeof FeedCard> = {};
// The kit's page (/kit/states) draws this row: an ask (its key, its age, what happens with no answer, its reply and
// rule); late work, amber; something broke, red, with its detail box.
export const FEED_CARD_ROWS: Sample[] = [
  ["A feed card (the Inbox's, Overview's What is off)", [
    ["an ask", <FeedCard tag="Your go" label="Your go WX-3" head={<IssueRef issue="WX-3" />} aside={<span className="hint text-small text-muted">2 h</span>}
      title="Merge the export change" due={<FeedDue>If no answer: it waits.</FeedDue>} acts={<Button tone="primary">Go</Button>}
      why={<RuleTip rule={{ file: "classes.yml", key: "go" }} />}><p className="m-0">A held path changed.</p></FeedCard>],
    ["late: amber", <FeedCard tag="Work past its time limit" tone="warn" label="Late WX-4" head={<IssueRef issue="WX-4" />}
      title="Fix the sign-in" due={<FeedDue>Clears when a pass of the watch no longer finds it.</FeedDue>} acts={<Button tone="ghost">Open WX-4</Button>} />],
    ["broke: red", <FeedCard tag="Main is red" tone="bad" label="Main is red" title="`ci` in api, failure since 18:40"
      box={<p className="m-0 text-small">Flaky on main: `ci` in web, 2 times.</p>} acts={<Button tone="ghost">Pull requests</Button>} />],
  ]],
];
export const AllStates: StoryObj<typeof FeedCard> = { render: drawn(FEED_CARD_ROWS) };
