import type { Meta, StoryObj } from "@storybook/react-vite";
import { SettingChange, SettingField, type Control, type useSettingChange, type Where } from "./setting";
import { drawn, type Sample } from "./story-states";

// Sample answers: a setting as /api/where gives it, one of each kind, and a change as /api/setting gives it.
export const WHERE: Where = {
  file: "lifecycle.yml", key: ["timeouts", "review"], at: "timeouts.review", title: "Review timeout",
  help: "How long a review may wait before the reviewer is asked again.",
  control: { kind: "integer", min: 1, max: null }, value: 24, counts: "team", own_default: null,
  layers: [
    { layer: "default pack", file: "lifecycle.yml", key: "timeouts.review", set: true, value: 48, counts: false },
    { layer: "company", file: null, key: "timeouts.review", set: false, value: null, counts: false },
    { layer: "team", file: "lifecycle.yml", key: "timeouts.review", set: true, value: 24, counts: true },
  ],
  docs: null, hash: "0", in_folder: true,
};
const PICK_WHERE: Where = { ...WHERE, key: ["merge"], at: "merge", title: "Merge", help: "",
  control: { kind: "pick", options: ["alone", "review", "go"] }, value: "review" };

const LAYERS = (file: string, key: string, value: unknown) => [
  { layer: "default pack", file, key, set: true, value, counts: false },
  { layer: "company", file: null, key, set: false, value: null, counts: false },
  { layer: "team", file, key, set: true, value, counts: true },
];

function where(title: string, control: Control | null, value: unknown, file = "lifecycle.yml", at = "timeouts.review"): Where {
  return { file, key: at.split("."), at, title, help: "", control, value, counts: "team", own_default: null,
    layers: LAYERS(file, at, value), docs: null, hash: "0", in_folder: true };
}

const KINDS: [string, Where][] = [
  ["whole number", { ...where("Review timeout", { kind: "integer", min: 1, max: null }, 24),
    help: "How long a review may wait before the reviewer is asked again." }],
  ["pick", where("Merge", { kind: "pick", options: ["alone", "review", "go"] }, "review", "lifecycle.yml", "merge")],
  ["switch", where("Writes", { kind: "switch" }, true, "connections.yml", "board.writes")],
  ["text", where("Prefix", { kind: "text", pattern: "^[A-Z]+$" }, "WX", "connections.yml", "git.issue_prefix")],
  ["long text", where("Why", { kind: "text", wraps: true }, "A change that touches the ledger waits for the owner's go.", "classes.yml", "classes.A.why")],
  ["date", where("Until", { kind: "date" }, "2026-12-04", "shift.yml", "shift.until")],
  ["chips", where("Ends on", { kind: "chips", options: null }, ["live", "retire"], "playbooks.yml", "projects.stages.0.exit")],
  ["toggles", where("Consent", { kind: "chips", options: ["scope", "keys", "spend", "visual"] }, ["scope", "keys"], "classes.yml", "classes.C.consent")],
  ["order", where("Admission order", { kind: "order", options: ["class", "age", "size", "project"] }, ["class", "age"], "selection.yml", "order.admission")],
  ["row", where("Zone api", { kind: "row", columns: [
    { key: "repo", title: "Repository", kind: "text" }, { key: "boxes", title: "Boxes", kind: "integer", min: 1 }] },
    { repo: "wexby/api", boxes: 2 }, "zones.yml", "zones.api")],
  ["rows", where("Standing", { kind: "rows", row: "Rule", columns: [
    { key: "when", title: "When", kind: "text" }, { key: "says", title: "Says", kind: "text" }] },
    [{ when: "a migration", says: "go" }], "classes.yml", "standing")],
  ["paths", where("Held paths", { kind: "paths", repos: ["api", "web"] }, ["api:alembic/*", "docs/**"], "sensitive.yml", "go_paths")],
  ["pairs", where("Fix fields", { kind: "pairs", name: "Field", value: "Value" }, { kind: "defect", layer: "L1" }, "lifecycle.yml", "fixes.metadata")],
  ["rules", where("Admission", { kind: "rules", rule: "selection.yml admission", facts: [["held", "the work is held"], ["expedite", "a person asked to expedite"]],
    terms: "^(not )?(metadata\\.[a-z_]+|mark\\.[a-z_]+|title) (is|in|starts) .+$", verdicts: [["admit", "admit"], ["wait", "wait"]], then_says: "",
    catch_all: true, locks: { held: "A held piece of work waits for a person's word." } },
    [{ when: ["held"], then: "wait", why: "A held piece waits." }, { when: ["expedite"], then: "admit", why: "Asked to go first." },
      { when: [], then: "admit", why: "Everything else goes in its order." }], "selection.yml", "admission")],
];

const ENTRY = { path: "lifecycle.yml", hash: "0", ops: [] };
const LINE = ["@@ -3,3 +3,3 @@", " timeouts:", "-  review: 24", "+  review: 12", "   build: 8"];
type Change = ReturnType<typeof useSettingChange>;
const still = { ask: () => {}, clear: () => {}, refuse: () => {}, opened: () => {} };
/** A setting's change in each of its states, as the hook holds it. */
const CHANGES: [string, Change][] = [
  ["a change", { ...still, asked: { kind: "line", named: "timeouts.review", own: false, said: "Review timeout: 12, was 24.",
    r: { lines: LINE, ok: true, problem: null, missing: null, entry: ENTRY, changed: true } } }],
  ["the check refuses it", { ...still, asked: { kind: "line", named: "timeouts.review", own: false, said: "Review timeout: 0, was 24.",
    r: { lines: LINE, ok: false, problem: "lifecycle.yml: timeouts.review: 0 is less than the minimum of 1", missing: null, entry: ENTRY, changed: true } } }],
  ["refused", { ...still, asked: { kind: "refused", text: "lifecycle.yml has no key timeouts.reviews." } }],
  ["opened", { ...still, asked: { kind: "opened", named: "timeouts.review", own: false, said: "Review timeout: 12, was 24.",
    pr: { pull_request: "#41", title: "Rules: lifecycle.yml timeouts.review", url: "https://github.com/wexby/api/pull/41", held: false } } }],
];

const meta: Meta<typeof SettingField> = { title: "Kit/Setting field", component: SettingField,
  args: { file: "lifecycle.yml", at: "timeouts.review", where: WHERE }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Editable: StoryObj<typeof SettingField> = {};

const at = { file: "lifecycle.yml", at: "timeouts.review" };
// The kit's page (/kit/states) draws these rows: a setting; each kind a schema names, and off; a change under its field.
export const SETTING_ROWS: Sample[] = [
  ["Setting field (from /api/where)", [
    ["normal", <SettingField {...at} where={WHERE} />],
    ["pick", <SettingField file="lifecycle.yml" at="merge" where={PICK_WHERE} />],
    ["read-only", <SettingField {...at} where={WHERE} readOnly />],
    ["off", <SettingField {...at} where={WHERE} off="no-stack" />],
    ["error", <SettingField {...at} where={WHERE} value={0} problem="The review timeout is at least 1 hour." />],
    ["loading", <SettingField {...at} />],
    ["refused", <SettingField {...at} error="lifecycle.yml has no key timeouts.reviews." />],
    ["not set", <SettingField {...at} where={{ ...WHERE, value: null, counts: null, layers: [] }} />],
  ]],
];
export const KIND_ROWS: Sample[] = [
  ["Every kind a schema names", KINDS.map(([name, w]) => [name, <SettingField file={w.file} at={w.at} where={w} />])],
];
export const KIND_OFF_ROWS: Sample[] = [
  ["Every kind, off", KINDS.map(([name, w]) => [`${name}, off`, <SettingField file={w.file} at={w.at} where={w} off="no-stack" />])],
];
export const CHANGE_ROWS: Sample[] = [
  ["The change under its field", CHANGES.map(([name, change]) => [name, <SettingChange change={change} file="lifecycle.yml" onDiscard={() => {}} />])],
];
export const AllStates: StoryObj<typeof SettingField> = { render: drawn(SETTING_ROWS, KIND_ROWS, KIND_OFF_ROWS, CHANGE_ROWS) };
