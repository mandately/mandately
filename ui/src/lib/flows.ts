// What the Flows screens and Projects say of a stage and of whose word (today's projects.js `STAGE_TITLE`,
// `STAGE_ABOUT`; flows.js `WHO_EACH`, `whoPick`).
import { docOf, holdersIn, rightsIn, useRulesFile } from "./rules";
import { useSession } from "./session";
import { orList } from "./words";

/** A stage's name as a title: `new_development` reads "New development". */
export const stageTitle = (s: string | null | undefined) => { const t = String(s || "").replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
export const STAGE_ABOUT: Record<string, string> = {
  new_development: "New work: its outcome items are built, each by its playbook.",
  business_as_usual: "The work runs as usual: each change follows its playbook, with the phases below on.",
  retire: "The project ends: its last work follows its playbook, with the phases below on.",
};
/** What the `*` row unset means, on Issues and Projects alike: every class names its own. */
export const WHO_EACH = "Only the classes named below have a word. The check refuses a class with none.";
/** The words whose word may take: alone, the owner, each right and each role the register holds. */
export const whoPick = (people: Record<string, unknown> | null, roles: string[]) =>
  ["alone", "owner", ...rightsIn(people), ...roles.filter((r) => !rightsIn(people).includes(r))];

export type WhoIs = { says: string; people: string[]; agent: string | null };
/** Whose word a value names (stages.js `fpWho`): the people who hold it (on the stack as a sign-in names them, else as
 *  people.yml writes them), or a role's agent. */
export function useWhoOf(): (w: string) => WhoIs {
  const { session } = useSession();
  const people = docOf(useRulesFile("people.yml").data);
  return (w: string) => {
    if (w === "alone") return { says: "nobody: it moves on alone", people: [], agent: null };
    const r = session?.rights?.[w];
    if (r || w === "owner" || rightsIn(people).includes(w)) {
      const ppl = r ? r.who : holdersIn(people, w);
      return { says: ppl.length ? orList(ppl) : `nobody holds ${w} yet`, people: ppl, agent: null };
    }
    return { says: `the ${w}`, people: [], agent: w };
  };
}

/** An impact class by its name and key, "Money (B)". */
export const klassName = (c: { key: string; name: string }) => `${c.name.charAt(0).toUpperCase()}${c.name.slice(1)} (${c.key})`;
/** The people who may say a word, or "nobody yet" (flows.js and projects.js `names`). */
export const whoNames = (people: string[]) => (people.length ? orList(people) : "nobody yet");
/** Who holds work in a state, in words (studio.js `holderText`). */
export const holderText = (o?: string | null) => (!o || o === "owner" ? "the owner" : o === "assignee" ? "the assignee" : `whoever holds ${o}`);
/** A state's wait in one sentence (studio.js `waitSays`). */
export function waitSays(st: { timeout_h?: number | null; repeat_h?: number | null; owner?: string | null; escalate_to?: string | null }): string {
  if (st.timeout_h === undefined || st.timeout_h === null) return "No due time: it waits here until someone moves it, and nobody is asked.";
  let s = `Late after ${st.timeout_h} h: ${holderText(st.owner)} is asked`;
  if (st.repeat_h !== undefined && st.repeat_h !== null) {
    s += `, and again ${st.repeat_h} h later`;
    if (st.escalate_to) s += `; ${st.repeat_h} h after that, ${holderText(st.escalate_to)} instead`;
  } else if (st.escalate_to) s += " once. Then ask needs Ask again every: without it there is no third round";
  return `${s}.`;
}

// Mandately's own rules, which no file changes: shown read-only, every row a must-have (UI4; flows.js `OWN`). Their
// words follow the code they describe: core.checks (the plan's three checks), core.gate `merge_check` (its order).
type OwnRow = { when: string[]; then: string; why: string; locked: true };
const own = (rows: [string[], string, string][]): OwnRow[] => rows.map(([when, then, why]) => ({ when, then, why, locked: true }));
export const OWN: Record<"plan" | "build" | "merge", [string, string, OwnRow[]]> = {
  plan: ["The plan's checks", "What every plan change passes before its items go to an agent.", own([
    [["an item names nothing it serves"], "ask a person once; no agent gets it until someone says release on it", "Every item serves the outcome."],
    [["an outcome item has no live path"], "ask a person once", "Each outcome item is done, in work, or waiting on an event with an owner and a day."],
    [["building work waits on a ship or an outside party"], "ask a person once", "Building waits only on building, a person or main."],
    [[], "dispatch, asking nothing", "A plan that passes asks nothing."]])],
  build: ["What it may change", "What a change may touch, from the consent its issue carries.", own([
    [["a path outside the consent's scope"], "the merge check fails: ask to widen it", "The person who released it decides a wider scope."],
    [["a credential name outside the consent's keys"], "the merge check fails: ask to widen it", "A key is used only where it was agreed."],
    [[], "allowed", "Inside the consent."]])],
  merge: ["The merge check", "In order: the first row that holds decides whether the change may merge now.", own([
    [["a path outside the issue's consent"], "fails", "Checked before any word is read."],
    [["a credential name outside the consent's keys"], "fails", "Checked before any word is read."],
    [["the test box's check failed"], "fails", "A failed check on the box stops the merge."],
    [["someone said hold"], "waits: on hold", "It merges after a go or a release."],
    [["a check main requires is red"], "waits", "Nothing merges onto a red main."],
    [["a file in the owner's paths"], "waits for the owner's go", "These paths always need the owner."],
    [[], "its class's word, under Whose word, by class", "A go counts only from a person, after the latest commit."]])],
};

// What a loop on an event starts on, in words (flows.js `LOOP_FACT`; core.policy FACTS, which tests/screens/test_flows.py
// holds it to), and what it does (`loopDoes`).
export const LOOP_FACT: Record<string, string> = { "review.changes": "a review asks for changes", "run.ended": "a run ends",
  "run.committed": "a run ends with a new commit", "request.unplanned": "a released request has no plan",
  "request.adoptable": "another system filed its sub-issues", "step.blocks": "a person's step blocks it", "change.waits": "its change waits",
  "host.blocks": "host-session work is blocked", "after.closed": "what it waits on closes", "wait.replied": "a person replies to it",
  "hold.stands": "a hold stands", "hold.lifted": "a hold is lifted", "state.entered": "it enters a state",
  "agents.differ": "an agent's file differs from the board",
  "train.passed": "a train's release candidate passes", "train.failed": "a train's release candidate fails",
  "train.stalled": "a train's release candidate has no verdict in time",
  "train.fixed": "a fix merges for a train's failed release candidate",
  "train.after_shipped": "the deploy a train goes after ships", "train.after_failed": "the deploy a train goes after fails",
  "train.after_stopped": "the deploy a train goes after stops", "train.deploy_failed": "a train's deploy fails",
  "train.smoke_failed": "a train's smoke check fails", "train.repin": "a person says repin on a train",
  "train.ship": "a person says ship on a train" };
export function loopDoes(r: Record<string, unknown>): string {
  const out: string[] = [];
  if (r.move) out.push(`move it to ${r.move}`);
  if (r.wake) out.push(`wake the ${r.wake}`);
  if (r.ask) out.push(`ask the ${r.ask}`);
  if (r.assign) out.push(`give it to the ${r.assign}`);
  if (r.adopt) out.push(`adopt them as its ${r.adopt}`);
  if (r.stop) out.push(`stop its ${r.stop}`);
  if (r.restore) out.push(`put its ${r.restore} back`);
  return out.join(", ") || "record it";
}
