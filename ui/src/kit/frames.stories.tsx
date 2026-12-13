import type { Meta, StoryObj } from "@storybook/react-vite";
import { FramePair } from "./frames";
import { Hint } from "./parts";
import { drawn, type Sample } from "./story-states";

/** Two small frames for the look kit's pair (kit/frames.tsx): the same picture, one pixel changed in the second. */
const SAMPLE_FRAME_BEFORE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABgAAAAQCAIAAACDRijCAAAAIUlEQVR4nGM4cenOpUt37ly6QyGDYdSgUYNGDRo1iDIGAFfiwC4vIJ6xAAAAAElFTkSuQmCC";
const SAMPLE_FRAME_NOW = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABgAAAAQCAIAAACDRijCAAAAKElEQVR4nGM4cenOpUt37ly6QyGDYdSgUYMIKJKP9xpkLho1aJAZBADCc76AGxyeHQAAAABJRU5ErkJggg==";

const meta: Meta<typeof FramePair> = { title: "Kit/Frame pair", component: FramePair,
  args: { name: "shots-01-390.png", title: "/ at 390 px", now: { caption: "Now", src: SAMPLE_FRAME_NOW },
    before: { caption: "Before", src: SAMPLE_FRAME_BEFORE } }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Beside: StoryObj<typeof FramePair> = {};
// The kit's page (/kit/states) draws this row.
export const FRAME_ROWS: Sample[] = [
  ["A frame beside its frame before", [
    ["normal", <FramePair name="s-now.png" title="/ at 390 px" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
      before={{ caption: "Before", src: SAMPLE_FRAME_BEFORE }}><Hint>1 of 384 pixels changed, in row 9.</Hint></FramePair>],
    ["loading", <FramePair name="s-loading.png" title="Loading" now={{ caption: "Now", loading: true }} before={{ caption: "Before", loading: true }} />],
    ["error", <FramePair name="s-missing.png" title="Not given" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
      before={{ caption: "Before", missing: "Your board did not give this frame." }} />],
    ["empty", <FramePair name="s-none.png" title="No frame before" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
      before={null} none="No frame before: no look on this work was answered before." />],
  ]],
];
export const AllStates: StoryObj<typeof FramePair> = { render: drawn(FRAME_ROWS) };
