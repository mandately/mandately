import type { Meta, StoryObj } from "@storybook/react-vite";
import { BarList, EvidenceRow, Meter, Metric, Metrics, SplitBar, WeekBars } from "./figures";
import { Empty, Skeleton } from "./parts";
import { drawn, KitRow, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Metric> = { title: "Kit/Numbers and bars", component: Metric,
  args: { label: "Held for a word", value: "2", sub: "oldest 40 min" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;

export const Tile: StoryObj<typeof Metric> = {};

// The kit's page (/kit/states) draws these rows.
export const FIGURE_ROWS: Sample[] = [
  <KitRow name="Number tiles">
    <Metrics>
      <Metric label="Held for a word" value="2" sub="oldest 40 min" />
      <Metric label="Release to done" value="Not measured" none sub="Nothing in this period counts toward it yet" />
      <Metric label="Merges today" value="0" sub="0 alone, 0 on a go" />
    </Metrics>
  </KitRow>,
  ["Bars per week", [
    ["a baseline", <WeekBars label="Sample weeks with a baseline" baseline={{ share: 0.6, label: "baseline 6" }}
      bars={[["W44", 4], ["W45", 10], ["W46", 0], ["W47", 7]].map(([w, n]) => ({ key: String(w), label: w, value: n, share: Number(n) / 10 }))} />],
    ["done of each", <WeekBars label="Sample weeks, done of each list"
      bars={[["W45", 1, 4], ["W46", 3, 5], ["W47", 5, 5]].map(([w, d, s]) => ({ key: String(w), label: w, value: `${d}/${s}`,
        share: Number(s) / 5, done: Number(d) / Number(s), aria: `${w}: ${d} of ${s} done` }))} />],
    ["all zero", <WeekBars label="Sample weeks, all zero" bars={["W46", "W47"].map((w) => ({ key: w, label: w, value: 0, share: 0 }))} />],
    ["loading", <Skeleton lines={3} />],
  ]],
  ["A list of bars", [
    ["normal", <BarList label="Sample hours in each state" bars={[["in progress", 18], ["in review", 6], ["waiting for a go", 0]].map(([s, h]) => ({
      key: String(s), label: s, value: `${h} h`, share: Number(h) / 18 }))} />],
    ["quiet", <BarList label="Sample hours, a baseline beside this week" bars={[["baseline", 9, true], ["W47", 4, false]].map(([w, h, q]) => ({
      key: String(w), label: w, value: `${h} h`, share: Number(h) / 9, quiet: Boolean(q) }))} />],
    ["not measured", <BarList label="Sample hours, one week not measured" bars={[["baseline", 9, 9], ["W46", null, null], ["W47", 4, 4]].map(([w, h, n]) => ({
      key: String(w), label: w, value: h === null ? "Not measured" : `${h} h`, share: n === null ? null : Number(n) / 9 }))} />],
    ["empty", <Empty>No spell in a state ended this week.</Empty>],
  ]],
  ["Meter", [
    ["normal", <Meter label="Sample budget: 120 of 400 USD, warn at 320" value={0.3}
      marks={[{ at: 0.8, name: "warn", tone: "warn" }, { at: 1, name: "cap" }]} />],
    ["warning", <Meter label="Sample budget: 340 of 400 USD, on pace for 520" value={340 / 520} tone="warn"
      marks={[{ at: 320 / 520, name: "warn", tone: "warn" }, { at: 400 / 520, name: "cap" }, { at: 1, name: "pace", tone: "muted" }]} />],
    ["past its cap", <Meter label="Sample budget this month against its 400 USD" value={1} tone="bad" now={460} max={400}
      marks={[{ at: 0.8, name: "warn", tone: "warn" }]} />],
  ]],
  ["One bar split in parts", [
    ["normal", <SplitBar label="Sample open work in each state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 12 }, { key: "admitted", label: "admitted", n: 3, warn: 1, warns: "late" }, { key: "building", label: "building", n: 7, warn: 2, warns: "late" }, { key: "built", label: "built", n: 0 }, { key: "merged", label: "merged", n: 1 }]} />],
    ["one part", <SplitBar label="Sample open work, one state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 4, warn: 4, warns: "late" }]} />],
    ["empty", <SplitBar label="Sample open work, none" empty="Nothing is open." parts={[]} />],
  ]],
];
export const AllStates: StoryObj = { render: drawn(FIGURE_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj = {
  render: () => (
    <States>
      <State name="a rule's evidence on one line"><EvidenceRow facts={[["Projects", "4"], ["Median in stage", "6 days"]]} /></State>
      <State name="one bar split in parts, nothing in any">
        <SplitBar label="Open work in each state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 0 }]} />
      </State>
    </States>
  ),
};
