// /kit/states: every part and control of the kit in every state it has (normal, hover, focus, read-only, off, error,
// loading, empty), in light or dark (the UI kit's plan, STK-4284, "The states page first"). Hover and focus are drawn on demand
// (`data-demo`, src/theme.css). The words here are sample labels; it reads nothing from the stack and needs no sign-in.
// Each sample is written once, in its part's story (`*_ROWS`, kit/story-states.tsx `Sample`): Storybook draws the same
// ones. This page holds only its header, the theme switch and the order of its sections.
import * as React from "react";
import { Segmented } from "@/kit/controls";
import { Page } from "@/kit/page";
import { Samples, type Sample } from "@/kit/story-states";
import { ADVANCED_ROWS } from "@/kit/advanced.stories";
import { AGENT_ROWS } from "@/kit/agents.stories";
import { BADGE_ROWS } from "@/kit/badge.stories";
import { BANNER_ROWS } from "@/kit/banner.stories";
import { BUTTON_ROWS } from "@/kit/button.stories";
import { CHECKBOX_ROWS } from "@/kit/checkbox.stories";
import { CONFIRM_ROWS } from "@/kit/confirm.stories";
import { CONTROL_ROWS } from "@/kit/control.stories";
import { DIFF_ROWS } from "@/kit/diff.stories";
import { DRAWER_ROWS } from "@/kit/drawer.stories";
import { FEED_CARD_ROWS } from "@/kit/feed-card.stories";
import { LABELLED_ROWS, TEXT_ROWS } from "@/kit/fields.stories";
import { FIGURE_ROWS } from "@/kit/figures.stories";
import { FORMING_ROWS } from "@/kit/forming.stories";
import { FRAME_ROWS } from "@/kit/frames.stories";
import { INLINE_CONFIRM_ROWS } from "@/kit/inline-confirm.stories";
import { JSON_EDITOR_ROWS } from "@/kit/json-editor.stories";
import { LAYOUT_ROWS } from "@/kit/layout.stories";
import { LINKS_OUT_ROWS } from "@/kit/links-out.stories";
import { LONG_ROWS } from "@/kit/long-values.stories";
import { OVERLAY_ROWS } from "@/kit/overlays.stories";
import { PAGE_PART_ROWS } from "@/kit/page-parts.stories";
import { READ_ROWS } from "@/kit/page.stories";
import { PATH_ROWS } from "@/kit/path.stories";
import { RIGHTS_ROWS, WHO_ROWS } from "@/kit/people.stories";
import { PROSE_ROWS } from "@/kit/prose.stories";
import { FILE_PR_ROWS } from "@/kit/pull-request.stories";
import { SEGMENTED_ROWS } from "@/kit/radio-group.stories";
import { RULE_REF_ROWS } from "@/kit/rule-ref.stories";
import { RULES_TABLE_ROWS } from "@/kit/rules-table.stories";
import { SELECT_ROWS } from "@/kit/select.stories";
import { CHANGE_ROWS, KIND_OFF_ROWS, KIND_ROWS, SETTING_ROWS } from "@/kit/setting.stories";
import { NOT_BUILT_ROWS } from "@/kit/states.stories";
import { SWITCH_ROWS } from "@/kit/switch.stories";
import { TABLE_ROWS } from "@/kit/table.stories";
import { TABS_ROWS } from "@/kit/tabs.stories";
import { WORD_ROWS } from "@/kit/word.stories";
import { STATE_PILL_ROWS } from "@/shell/Bar.stories";
import { FIRST_RUN_ROWS } from "@/shell/FirstRun.stories";
import { applyTheme, type Theme } from "@/lib/theme";

const STATES = ["normal", "hover", "focus", "read-only", "off", "error", "loading", "empty"] as const;

const SECTIONS: [string, Sample[]][] = [
  ["Buttons", BUTTON_ROWS],
  ["Fields", [...TEXT_ROWS, ...SELECT_ROWS, ...CHECKBOX_ROWS, ...SWITCH_ROWS, ...SEGMENTED_ROWS, ...LABELLED_ROWS]],
  ["A setting", SETTING_ROWS],
  ["A setting's kinds", [...KIND_ROWS, ...RULES_TABLE_ROWS, ...KIND_OFF_ROWS]],
  ["A setting's change", [...CHANGE_ROWS, ...FILE_PR_ROWS]],
  ["Who does the work", AGENT_ROWS],
  ["A path, its layers and the chosen step", [...PATH_ROWS, ...ADVANCED_ROWS]],
  ["Parts", [...TABS_ROWS, ...BADGE_ROWS, ...BANNER_ROWS, ...INLINE_CONFIRM_ROWS, ...NOT_BUILT_ROWS, ...RULE_REF_ROWS, ...PROSE_ROWS, ...DIFF_ROWS]],
  ["Frames", FRAME_ROWS],
  ["Numbers and bars", FIGURE_ROWS],
  ["People and words", [...WORD_ROWS, ...FEED_CARD_ROWS, ...LAYOUT_ROWS, ...WHO_ROWS, ...FIRST_RUN_ROWS, ...CONTROL_ROWS, ...RIGHTS_ROWS]],
  ["Long values", LONG_ROWS],
  ["Where the detail lives, and the record of words", LINKS_OUT_ROWS],
  ["A screen's read", [...READ_ROWS, ...TABLE_ROWS]],
  ["The page's parts", PAGE_PART_ROWS],
  ["Over the page", [...OVERLAY_ROWS, ...CONFIRM_ROWS, ...STATE_PILL_ROWS, ...FORMING_ROWS, ...DRAWER_ROWS]],
  ["A rules form (json-editor)", JSON_EDITOR_ROWS],
];

function Section({ title, of }: { title: string; of: Sample[] }) {
  return (
    <section className="grid gap-stack" aria-label={title}>
      <h2 className="m-0 text-heading">{title}</h2>
      <Samples of={of} />
    </section>
  );
}

export function States() {
  const [theme, setTheme] = React.useState<Theme>(() => (document.documentElement.dataset.theme as Theme) || "system");
  React.useEffect(() => applyTheme(theme), [theme]);
  return (
    <main className="grid min-w-0 gap-section px-card py-card-wide wide:px-card-wide" data-main="" data-shown="kit:states">
      <Page kicker="Kit" title="Every control in every state" lead="Each part of the kit in each of its states, in light and dark. Every screen is built from these parts.">
        <div className="flex flex-wrap items-center gap-gap">
          <Segmented label="Theme" options={[["light", "Light"], ["dark", "Dark"], ["system", "System"]]} value={theme} onPick={setTheme} />
        </div>
        {SECTIONS.map(([title, of]) => <Section key={title} title={title} of={of} />)}
      </Page>
      <p className="m-0 text-small text-muted">States: {STATES.join(", ")}.</p>
    </main>
  );
}
