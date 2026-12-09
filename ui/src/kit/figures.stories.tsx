import type { Meta, StoryObj } from "@storybook/react-vite";
import { BarList, EvidenceRow, Meter, Metric, Metrics, SplitBar, WeekBars } from "./figures";
import { Empty, Skeleton } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Metric> = { title: "Kit/Numbers and bars", component: Metric,
  args: { label: "Held for a word", value: "2", sub: "oldest 40 min" } };
export default meta;

export const Tile: StoryObj<typeof Metric> = {};

export const AllStates: StoryObj = {
  render: () => (
    <div className="grid gap-card">
      <Metrics>
        <Metric label="Held for a word" value="2" sub="oldest 40 min" />
        <Metric label="Release to done" value="Not measured" none sub="Nothing in this period counts toward it yet" />
        <Metric label="Merges today" value="0" sub="0 alone, 0 on a go" />
      </Metrics>
      <States>
        <State name="weeks, with a baseline">
          <WeekBars label="Merged changes per week" baseline={{ share: 0.6, label: "baseline 6" }}
            bars={[["W44", 4], ["W45", 10], ["W46", 0], ["W47", 7]].map(([w, n]) => ({ key: String(w), label: w, value: n, share: Number(n) / 10 }))} />
        </State>
        <State name="weeks, done of each list">
          <WeekBars label="Outcome items over time"
            bars={[["W45", 1, 4], ["W46", 3, 5], ["W47", 5, 5]].map(([w, d, s]) => ({ key: String(w), label: w, value: `${d}/${s}`,
              share: Number(s) / 5, done: Number(d) / Number(s), aria: `${w}: ${d} of ${s} done` }))} />
        </State>
        <State name="a list of bars">
          <BarList label="Time in each state" bars={[["in progress", 18], ["in review", 6], ["waiting for a go", 0]].map(([s, h]) => ({
            key: String(s), label: s, value: `${h} h`, share: Number(h) / 18 }))} />
        </State>
        <State name="quiet bars beside this week">
          <BarList label="Hours to a first review" bars={[["baseline", 9, true], ["W47", 4, false]].map(([w, h, q]) => ({
            key: String(w), label: w, value: `${h} h`, share: Number(h) / 9, quiet: Boolean(q) }))} />
        </State>
        <State name="a week not measured">
          <BarList label="Hours to a first review, one week not measured" bars={[["baseline", 9, 9], ["W46", null, null], ["W47", 4, 4]].map(([w, h, n]) => ({
            key: String(w), label: w, value: h === null ? "Not measured" : `${h} h`, share: n === null ? null : Number(n) / 9 }))} />
        </State>
        <State name="a rule's evidence on one line">
          <EvidenceRow facts={[["Projects", "4"], ["Median in stage", "6 days"]]} />
        </State>
        <State name="a meter">
          <Meter label="Team budget: 120 of 400 USD, warn at 320" value={0.3}
            marks={[{ at: 0.8, name: "warn", tone: "warn" }, { at: 1, name: "cap" }]} />
        </State>
        <State name="a meter that warns">
          <Meter label="Team budget: 340 of 400 USD, on pace for 520" value={340 / 520} tone="warn"
            marks={[{ at: 320 / 520, name: "warn", tone: "warn" }, { at: 400 / 520, name: "cap" }, { at: 1, name: "pace", tone: "muted" }]} />
        </State>
        <State name="a meter past its cap">
          <Meter label="Team budget this month against its 400 USD" value={1} tone="bad" now={460} max={400}
            marks={[{ at: 0.8, name: "warn", tone: "warn" }]} />
        </State>
        <State name="one bar split in parts, a part of 0 left out">
          <SplitBar label="Open work in each state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 12 }, { key: "admitted", label: "admitted", n: 3, warn: 1, warns: "late" }, { key: "building", label: "building", n: 7, warn: 2, warns: "late" }, { key: "built", label: "built", n: 0 }, { key: "merged", label: "merged", n: 1 }]} />
        </State>
        <State name="one bar split in parts, nothing in any">
          <SplitBar label="Open work in each state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 0 }]} />
        </State>
        <State name="loading"><Skeleton lines={3} /></State>
        <State name="empty"><Empty>No spell in a state ended this week.</Empty></State>
      </States>
    </div>
  ),
};
