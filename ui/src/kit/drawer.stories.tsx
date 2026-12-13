import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { DetailDrawer, DrawerLink, useDrawer, type DrawerAt } from "./drawer";
import { Metric, Metrics } from "./figures";
import { drawn, KitRow, State, States, type Sample } from "./story-states";

const FIGURES = (
  <Metrics>
    <Metric label="Outcome items" value="3/5" sub="2 left" />
    <Metric label="Stage" value="Build" sub="since Monday" />
  </Metrics>
);
const ITEMS = [["mobile-app", "Mobile app"], ["billing", "Billing"]] as const;
// The drawer at its own address under the kit's page: a link to each item, and the drawer they open.
function AtItsAddress() {
  const drawer = useDrawer("/kit/states/<item>");
  return (
    <>
      <KitRow name="A drawer with its own address">
        <States four>
          {ITEMS.map(([item, words]) => (
            <State key={item} name={item}>
              <DrawerLink drawer={drawer} item={item} data-sample-item={item}
                className="text-accent underline underline-offset-2 hovered:text-accent-hover">{words}</DrawerLink>
            </State>
          ))}
        </States>
      </KitRow>
      <DetailDrawer drawer={drawer} name="sample" kicker="Project" title={(item) => ITEMS.find(([i]) => i === item)?.[1] || item}
        about="A sample item: its address is this page's and its name.">
        {() => <>{FIGURES}<p className="m-0 text-muted">Back closes it; a link to its address opens it.</p></>}
      </DetailDrawer>
    </>
  );
}
// The kit's page (/kit/states) draws this row and its drawer.
export const DRAWER_ROWS: Sample[] = [<AtItsAddress />];

// A story with no address to keep: its drawer is held in the story's own state, as `useDrawer` holds it in the address.
function Held({ wide = false }: { wide?: boolean }) {
  const [item, setItem] = React.useState<string | null>(null);
  const drawer: DrawerAt = { item, href: (i) => `#${i}`, open: (i) => setItem(i), close: () => setItem(null), back: () => null };
  return (
    <main data-main="" className="grid gap-gap">
      <States>
        <State name="a long name"><DrawerLink drawer={drawer} item="the-checkout-and-the-receipts-it-sends" className="text-accent underline">The checkout and the receipts it sends</DrawerLink></State>
      </States>
      <DetailDrawer drawer={drawer} name="sample" wide={wide} kicker="Project" title={(i) => i.replace(/-/g, " ")} about="Its outcome items, its stage and what holds it.">
        {() => FIGURES}
      </DetailDrawer>
    </main>
  );
}

const meta: Meta<typeof Held> = { title: "Kit/A drawer with its own address", component: Held, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const AllStates: StoryObj = { render: drawn(DRAWER_ROWS) };
export const Drawer: StoryObj<typeof Held> = {};
export const Wide: StoryObj<typeof Held> = { args: { wide: true } };
