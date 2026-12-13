import type { Meta, StoryObj } from "@storybook/react-vite";
import { Banner, Hint, Status, TitledCard } from "./parts";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Banner> = { title: "Kit/Banner", component: Banner, args: { title: "Writes are off", tone: "warn", children: "Nothing is written to the board." },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Warning: StoryObj<typeof Banner> = {};
// The kit's page (/kit/states) draws this row.
export const BANNER_ROWS: Sample[] = [
  ["Banners and status lines", [
    ["quiet", <Banner quiet title="The watch read the board">2 minutes ago.</Banner>],
    ["warning", <Banner tone="warn" title="Writes are off">Nothing is written to the board.</Banner>],
    ["error", <Banner tone="bad" title="The stack does not answer">The page reads again in a minute.</Banner>],
    ["titled card", <TitledCard title="Deploys per week" data-part="sample"><Hint>Counted from the ship rows.</Hint></TitledCard>],
    ["hint", <><p className="m-0 font-semibold">Deploys per week</p><Hint>Counted from the ship rows of the last 8 weeks.</Hint></>],
    ["status", <><Status tone="ok">Saved.</Status><Status tone="warn">Near its cap.</Status><Status tone="bad">Refused: no right.</Status></>],
  ]],
];
export const AllStates: StoryObj<typeof Banner> = { render: drawn(BANNER_ROWS) };
