import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { NameFirst } from "./name-first";
import { State, States } from "./story-states";

function Named({ start = "", taken = () => null }: { start?: string; taken?: (name: string) => string | null }) {
  const [name, setName] = React.useState(start);
  return (
    <NameFirst id={`story-${start || "new"}`} label="The new zone's name" placeholder="agents" name={name} onName={setName}
      onCancel={() => setName("")} taken={taken}>
      {(n) => <p className="m-0">{`zones.yml gains ${n}.`}</p>}
    </NameFirst>
  );
}

const meta: Meta<typeof Named> = { title: "Kit/Name first", component: Named };
export default meta;
export const Normal: StoryObj<typeof Named> = {};
export const AllStates: StoryObj<typeof Named> = {
  render: () => (
    <States>
      <State name="blank"><Named /></State>
      <State name="named"><Named start="builders" /></State>
      <State name="taken"><Named start="agents" taken={(n) => `zones.yml names ${n} already: Change on its row changes it.`} /></State>
    </States>
  ),
};
