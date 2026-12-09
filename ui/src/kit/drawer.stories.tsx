import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { DetailDrawer, DrawerLink, type DrawerAt } from "./drawer";
import { Metric, Metrics } from "./figures";
import { State, States } from "./story-states";

// A story has no address to keep: its drawer is held in the story's own state, as `useDrawer` holds it in the address.
function Sample({ wide = false }: { wide?: boolean }) {
  const [item, setItem] = React.useState<string | null>(null);
  const drawer: DrawerAt = { item, href: (i) => `#${i}`, open: (i) => setItem(i), close: () => setItem(null), back: () => null };
  return (
    <main data-main="" className="grid gap-gap">
      <States>
        <State name="closed"><DrawerLink drawer={drawer} item="mobile-app" className="text-accent underline">Mobile app</DrawerLink></State>
        <State name="a long name"><DrawerLink drawer={drawer} item="the-checkout-and-the-receipts-it-sends" className="text-accent underline">The checkout and the receipts it sends</DrawerLink></State>
      </States>
      <DetailDrawer drawer={drawer} name="sample" wide={wide} kicker="Project" title={(i) => i.replace(/-/g, " ")} about="Its outcome items, its stage and what holds it.">
        {() => (
          <Metrics>
            <Metric label="Outcome items" value="3/5" sub="2 left" />
            <Metric label="Stage" value="Build" sub="since Monday" />
          </Metrics>
        )}
      </DetailDrawer>
    </main>
  );
}

const meta: Meta<typeof Sample> = { title: "Kit/A drawer with its own address", component: Sample };
export default meta;
export const Drawer: StoryObj<typeof Sample> = {};
export const Wide: StoryObj<typeof Sample> = { args: { wide: true } };
