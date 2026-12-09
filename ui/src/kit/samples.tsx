// Sample answers for the states page and the stories: a setting of each kind as /api/where gives it, a change as
// /api/setting gives it, and a path. Sample words only; nothing here is read from a stack.
import type { Step } from "./path";
import type { Control, Where } from "./setting";
import type { useSettingChange } from "./setting";
import type { Forming } from "./forming";
import type { Said as SaidWord } from "./said";

const LAYERS = (file: string, key: string, value: unknown) => [
  { layer: "default pack", file, key, set: true, value, counts: false },
  { layer: "company", file: null, key, set: false, value: null, counts: false },
  { layer: "team", file, key, set: true, value, counts: true },
];

export function where(title: string, control: Control | null, value: unknown, file = "lifecycle.yml", at = "timeouts.review"): Where {
  return { file, key: at.split("."), at, title, help: "", control, value, counts: "team", own_default: null,
    layers: LAYERS(file, at, value), docs: null, hash: "0", in_folder: true };
}

export const KINDS: [string, Where][] = [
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
export const CHANGES: [string, Change][] = [
  ["a change", { ...still, asked: { kind: "line", named: "timeouts.review", own: false, said: "Review timeout: 12, was 24.",
    r: { lines: LINE, ok: true, problem: null, missing: null, entry: ENTRY, changed: true } } }],
  ["the check refuses it", { ...still, asked: { kind: "line", named: "timeouts.review", own: false, said: "Review timeout: 0, was 24.",
    r: { lines: LINE, ok: false, problem: "lifecycle.yml: timeouts.review: 0 is less than the minimum of 1", missing: null, entry: ENTRY, changed: true } } }],
  ["refused", { ...still, asked: { kind: "refused", text: "lifecycle.yml has no key timeouts.reviews." } }],
  ["opened", { ...still, asked: { kind: "opened", named: "timeouts.review", own: false, said: "Review timeout: 12, was 24.",
    pr: { pull_request: "#41", title: "Rules: lifecycle.yml timeouts.review", url: "https://github.com/wexby/api/pull/41", held: false } } }],
];

export const STEPS: Step[] = [
  { kind: "Stage", name: "New development", sub: "ends on live", ev: "2 now" },
  { kind: "Stage", name: "Business as usual", sub: "ends on retire", ev: "5 now", on: true },
  { kind: "End", name: "Retire", sub: "the end", ev: "0 now" },
];

/** The merge check's rows as the page shows them (flows.js `OWN.merge`, shortened), and a trigger's rows. */
export const OWN_ROWS: { when: string[]; then: string; why: string; locked: true }[] = [
  { when: ["a path outside the issue's consent"], then: "fails", why: "Checked before any word is read.", locked: true },
  { when: ["someone said hold"], then: "waits: on hold", why: "It merges after a go or a release.", locked: true },
  { when: [], then: "its class's word, under Whose word, by class", why: "A go counts only from a person, after the latest commit.", locked: true },
];
export const TRIGGER_ROWS = [
  { when: ["incident", "severity=sev1"], then: "raise", why: "A sev1 incident raises the shift." },
  { when: ["not incident"], then: "none", why: "Anything else raises nothing." },
];

const FORMING_BASE = { rule: "classes.C.start", title: "Class C work starts without a release", word: "release", klass: "C",
  issues: ["WX-7", "WX-8", "WX-9"], by: "Ann Smith", at: "2026-11-26T14:05:00Z", can_propose: true, can_decide: true, count: 3, of: 3 };
// Rules forming in each state (kit/forming.tsx), for its stories and /kit/states.
export const SAMPLE_FORMING: Forming[] = [
  { ...FORMING_BASE, state: "ready" },
  { ...FORMING_BASE, rule: "classes.D.merge", title: "Class D changes merge on a passed review", word: "go", klass: "D", issues: ["WX-4", "WX-5"], count: 2, state: "forming" },
  { ...FORMING_BASE, rule: "classes.B.start", title: "Class B work starts on the Planner's draft", klass: "B", state: "deferred" },
  { ...FORMING_BASE, rule: "classes.E.merge", title: "Class E changes merge alone", word: "go", klass: "E", state: "open", url: "#", pull_request: "wexby/api#12" },
  { ...FORMING_BASE, rule: "classes.A.start", title: "Class A work starts without a release", klass: "A", state: "never" },
];

/** Roles as /api/state lists them, and agents as /api/agents reads them. */
export const ROLES = [
  { path: "roles/builder.md", title: "Builder", front: { does: "Builds a planned item and opens its change.", may: ["build"], identity: { agent: "Builder" }, model: "sonnet", capacity: 2, zone: "boxes" } },
  { path: "roles/reviewer.md", title: "Reviewer", front: { does: "Reviews a change before it merges.", may: ["review", "check"], identity: { agent: "Reviewer" }, model: "opus" } },
  { path: "roles/planner.md", title: "Planner", front: { does: "Shapes a request into a plan.", may: ["plan"], identity: "mandately" } },
];
export const AGENTS = [
  { name: "Builder", board: { runtime: { provider: "claude", name: "box-1", status: "online" }, model: "sonnet", tools: true }, signin: { state: "proven", at: "2026-11-26T10:00:00Z" } },
  { name: "Reviewer", board: { runtime: { provider: "claude", name: "box-2", status: "offline" } }, signin: null },
];

// The record of words (kit/said.tsx): a word waiting for its pass, one recorded, one refused.
export const SAMPLE_SAID: SaidWord[] = [
  { id: "w1", name: "Ann Smith", word: "release", issue: "WX-7", from: "ui", at: "2026-11-26T14:05:00Z", waiting: true },
  { id: "w2", name: "Bo Lind", word: "go", issue: "WX-21", from: "board", at: "2026-11-26T11:40:00Z", verdict: "proceed" },
  { id: "w3", name: "Cara Diaz", word: "ship", issue: "WX-30", from: "ui", at: "2026-11-25T09:15:00Z", verdict: "refuse",
    reason: "Only Ann Smith or Bo Lind may say ship, as people.yml roles.ship says." },
];

/** Two small frames for the look kit's pair (kit/frames.tsx): the same picture, one pixel changed in the second. */
export const SAMPLE_FRAME_BEFORE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABgAAAAQCAIAAACDRijCAAAAIUlEQVR4nGM4cenOpUt37ly6QyGDYdSgUYNGDRo1iDIGAFfiwC4vIJ6xAAAAAElFTkSuQmCC";
export const SAMPLE_FRAME_NOW = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABgAAAAQCAIAAACDRijCAAAAKElEQVR4nGM4cenOpUt37ly6QyGDYdSgUYMIKJKP9xpkLho1aJAZBADCc76AGxyeHQAAAABJRU5ErkJggg==";
