import type { Meta, StoryObj } from "@storybook/react-vite";
import { FramePair } from "./frames";
import { Hint } from "./parts";
import { SAMPLE_FRAME_BEFORE, SAMPLE_FRAME_NOW } from "./samples";
import { State, States } from "./story-states";

const meta: Meta<typeof FramePair> = { title: "Kit/Frame pair", component: FramePair,
  args: { name: "shots-01-390.png", title: "/ at 390 px", now: { caption: "Now", src: SAMPLE_FRAME_NOW },
    before: { caption: "Before", src: SAMPLE_FRAME_BEFORE } } };
export default meta;
export const Beside: StoryObj<typeof FramePair> = {};
export const AllStates: StoryObj<typeof FramePair> = {
  render: () => (
    <States>
      <State name="beside its frame before, with what was said of it">
        <FramePair name="shots-01-390.png" title="/ at 390 px" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
          before={{ caption: "Before", src: SAMPLE_FRAME_BEFORE }}><Hint>1 of 384 pixels changed, in row 9.</Hint></FramePair>
      </State>
      <State name="loading"><FramePair name="a.png" title="a.png" now={{ caption: "Now", loading: true }} before={{ caption: "Before", loading: true }} /></State>
      <State name="one the board could not give">
        <FramePair name="b.png" title="b.png" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
          before={{ caption: "Before", missing: "Your board did not give this frame." }} />
      </State>
      <State name="no frame before">
        <FramePair name="c.png" title="c.png" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }} before={null}
          none="No frame before: no look on this work was answered before." />
      </State>
    </States>
  ),
};
