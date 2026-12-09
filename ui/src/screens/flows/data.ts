// Flows · Issues' words and the facts it reads from the rules (today's flows.js and the studio.js parts it uses:
// GATES, DECISIONS, LIFECYCLES, the phase's gate, whose word, its states, the loops on it, the selection tables).
import { holdersIn, rightsIn } from "@/lib/rules";
import { LOOP_FACT, loopDoes, whoNames } from "@/lib/flows";
import { andList, pluralOf } from "@/lib/words";

import { isObj, type Obj } from "@/lib/obj";
export { isObj, type Obj };
export type Phase = { name: string; exit?: string[]; who?: string | Obj; produces?: string[]; optional?: string; appetite?: number;
  again?: Obj[]; exit_check?: Obj[] } & Obj;

export const phaseName = (n: string | null | undefined) => String(n || "").replace(/_/g, " ");
export const RUN_PHASES = ["plan", "build"];
export const books = (pb: Obj | null): Record<string, Obj> => (isObj(pb?.playbooks) ? (pb!.playbooks as Record<string, Obj>) : {});
export const phasesOf = (pb: Obj | null, b: string): Phase[] => ((books(pb)[b]?.phases as unknown[]) || []).filter(isObj) as Phase[];
export const classesOf = (cls: Obj | null): Record<string, Obj> => (isObj(cls?.classes) ? (cls!.classes as Record<string, Obj>) : {});

/** A phase that a person's word ends, as classes.yml keeps that word for each class: the engine's gate (core.policy). */
export function gateOf(pb: Obj | null, b: string, ph: Phase): "start" | "merge" | "ship" | null {
  const exit = ph.exit || [], first = phasesOf(pb, b)[0] === ph;
  return exit.includes("go") ? "merge" : exit.includes("ship") ? "ship" : first && exit.includes("release") ? "start" : null;
}
export const whoOf = (ph: Phase, k: string): string | null =>
  (isObj(ph.who) ? ((ph.who[k] !== undefined ? ph.who[k] : ph.who["*"]) as string | null) ?? null : null);

/** What the screen knows of who holds a right: the sign-in's names on the stack, else people.yml's (agents left out). */
export type People = { doc: Obj | null; signed: Record<string, { who: string[] } | undefined> | undefined };
export function whoPeople(p: People, w: string | null): string[] {
  if (!w || w === "alone" || (w !== "owner" && !rightsIn(p.doc).includes(w))) return [];
  const given = p.signed?.[w];
  const agents = (Array.isArray(p.doc?.agents) ? p.doc!.agents : []) as string[];
  return given ? given.who : holdersIn(p.doc, w).filter((x) => !agents.includes(x));
}
export function whoSays(p: People, w: string | null): string {
  if (!w) return "no word: it ends on its result";
  if (w === "alone") return "nobody: it moves on alone";
  if (w === "owner") return `the owner (${whoNames(whoPeople(p, w))})`;
  if (rightsIn(p.doc).includes(w)) return `whoever holds ${w} (${whoNames(whoPeople(p, w))})`;
  return `the ${w}`;
}
export function whoShort(p: People, w: string | null): string {
  if (!w) return "its result";
  if (w === "alone") return "alone";
  if (w !== "owner" && !rightsIn(p.doc).includes(w)) return `the ${w}`;
  const ps = whoPeople(p, w);
  return ps.length ? ps.join(", ") : "nobody yet";
}

/** The stage that turns an optional phase on by default (playbooks.yml `projects.stages`). */
export function stageSays(pb: Obj | null, b: string, ph: Phase): string {
  const stages = (isObj(pb?.projects) && Array.isArray((pb!.projects as Obj).stages) ? ((pb!.projects as Obj).stages as Obj[]) : []).filter(isObj);
  const on = stages.filter((st) => ((st.turns_on as string[]) || []).some((x) => x === ph.name || x === `${b}.${ph.name}`)).map((st) => String(st.name).replace(/_/g, " "));
  return on.length ? `On by default in ${andList(on)}, a stage of Flows · Projects.` : "No stage turns it on by default.";
}

export const GATES = {
  start: { q: "Whose word starts it", words: { release: "starts on a release", owner: "starts on the owner's release", alone: "starts alone" } as Record<string, string> },
  merge: { q: "Whose go merges it", words: { go: "merges on a go", owner: "merges on the owner's go", review: "merges on the Reviewer's pass", alone: "merges alone" } as Record<string, string> },
  ship: { q: "Whose word ships it", words: { ship: "ships on a ship", owner: "ships on the owner's ship", alone: "ships alone" } as Record<string, string> },
};
export const gateWord = (c: Obj | undefined, gate: string) => ((c || {})[gate] as string) || "alone";

export const LIFECYCLES: Record<string, [string, string]> = { build: ["Builds", "One piece of a request's work, a sub-issue on your board."],
  run: ["Agent runs", "One agent working on one issue, from its start to its finish."],
  step: ["Steps for a person", "Something only a person can do, such as a secret or a grant."],
  ship: ["Ships", "A release on its way out: its deploys, from the first to the last."] };
export const LC_KINDS = [["request", "Requests"], ["build", "Builds"], ["run", "Agent runs"], ["step", "Steps"]] as const;
export const LC_EVENTS: Record<string, [string, string[] | null][]> = {
  run: [["run.queued", null], ["run.started", null], ["run.refused", null], ["run.finished", ["ok", "failed", "cancelled", "timed_out"]]],
  step: [["step.opened", null], ["step.closed", ["ok", "failed", "cancelled"]]], request: [], build: [] };

export type Lifecycle = { doc: Obj | null; pack: Obj | null };
export const lcBlock = (lc: Lifecycle, kind: string): Obj =>
  (isObj(lc.doc?.[kind]) ? (lc.doc![kind] as Obj) : isObj(lc.pack?.[kind]) ? (lc.pack![kind] as Obj) : {});
/** The engine's states a phase covers (lifecycle.yml): a request's state by the board status it maps, a change's, a
 *  ship's or an incident's own. */
export function statesOf(lc: Lifecycle, pb: Obj | null, b: string, ph: Phase): [string, Record<string, Obj>] {
  const block = (k: string) => ((lcBlock(lc, k).states as Record<string, Obj>) || {});
  const req = (isObj(lc.doc?.request) ? lc.doc!.request : {}) as Obj, bs = (isObj(req.board_status) ? req.board_status : {}) as Record<string, string>;
  const one = (state?: string): Record<string, Obj> => (state ? { [state]: block("request")[state] || {} } : {});
  const gate = gateOf(pb, b, ph);
  if (gate === "merge") return ["change", block("change")];
  if (b === "incident") return ["incident", block("incident")];
  if (b === "rollout" || ph.name === "ship") return ["ship", block("ship")];
  if (gate === "start") return ["request", one(bs.backlog)];
  if (ph.name === "plan") return ["request", one(bs.todo)];
  if (ph.name === "review") return ["request", one(bs.in_review)];
  if (ph.name === "follow_ups" || ph.name === "decide") return ["request", one(bs.done)];
  return ["request", { ...one(req.start as string), ...one(bs.blocked) }];
}
export { holderText } from "@/lib/flows";

// --- selection.yml's tables ------------------------------------------------------------------------------------------
export const SEL = "selection.yml";
export const DECISIONS: Record<string, [string, string]> = {
  admission: ["Holds a slot", "Who holds a slot, who gave one up, and who waits for one."],
  candidate: ["May be admitted", "Whether released work may be admitted, from its own row on the ledger."],
  admit: ["Starts now", "Start it now, in the order below, or wait."],
  class: ["Its class", "The class every table here reads."],
  auto_pass: ["The pass", "Whether the auto-release proposes one this pass, or settles the one waiting."],
  auto_rule: ["By which rule", "Why the auto-release may take it."],
  auto_candidate: ["Who it may propose", "Which work the auto-release may propose, in one lane."],
  expedite_ask: ["Expedite", "One release ask at once for a request filed as expedite."],
  train_departs: ["Departs", "When the day's trains form."],
  train_board: ["Who boards", "Which ship boards the day's train."],
  train_wait: ["Ask or wait", "Whether a ship asks alone or waits for the train."],
  filing: ["What a filing names", "Which kind of filing an issue is, so its playbook's template says what it names."],
  widen: ["Widening on evidence", "Whether a class's start is proposed to go ahead alone, from how often it was compared."],
  rework: ["Rework line", "Whether a playbook's rework asks a person if its plan changes reach them."],
  rollup: ["Sensitive roll-up", "Whether work reads as a higher class by its items merged on a sensitive path."],
  loop: ["Loop breaker", "Whether an agent started too often on one issue is woken there again."],
  stalled: ["Work a wake did not move", "Whether a person is asked once about work its state's limits woke an agent on."],
  refused: ["Refused merges", "What happens to a change whose checks passed when your forge still refuses to merge it."],
  train_file: ["Where a train's issue is filed", "A board project for each place's train issue, or none."],
  train_reuse: ["A train's issue taken again", "Whether a place's open train issue is taken again when its train forms."],
  train_ask: ["Which train issue asks", "Whether a place's issue carries the departure's ask."],
  train_close: ["When a train's issue closes", "Whether a train issue closes when its place moves on."],
};
export const SEL_AT: Record<string, string[]> = { start: ["auto_pass", "auto_rule", "auto_candidate", "expedite_ask", "filing", "widen"],
  plan: ["admission", "candidate", "admit", "class", "rework", "rollup"], build: ["loop", "stalled"], merge: ["refused"],
  ship: ["train_departs", "train_board", "train_wait", "train_file", "train_reuse", "train_ask", "train_close"] };
export const SEL_PARAMS: Record<string, string[][]> = {
  admission: [["order", "admission"], ["params", "unasked"], ["params", "slot_limit_h"], ["params", "waits_on_no_agent", "states"],
    ["params", "waits_on_no_agent", "kinds"],
    ["params", "waits_on_no_agent", "changes"], ["params", "waits_on_no_agent", "rows"], ["params", "control_plane"]],
  admit: [["params", "windows"], ["params", "timezone"], ["params", "wip"], ["params", "expedite_limit"], ["params", "split"], ["params", "harness_projects"]],
  auto_pass: [["params", "delegated_release"], ["params", "autorelease"]],
  auto_rule: [["params", "autorelease"], ["params", "auto_release", "sizes"]],
  auto_candidate: [["params", "auto_release", "projects"], ["params", "auto_release", "exclude"], ["params", "auto_release", "parked"],
    ["params", "auto_release", "defects_only"], ["params", "standing"], ["params", "review_timeout_min"],
    ["order", "auto_candidates"], ["order", "auto_release"]],
  widen: [["params", "widen", "compared"], ["params", "widen", "unexplained"]],
  loop: [["params", "loop", "runs"], ["params", "loop", "window_min"]],
};
export const SEL_FACTS: Record<string, [string, string][]> = {
  auto_rule: [["delegation_on", "holds when Delegation names every class that starts alone, by its key with a slash between"],
    ["impact_alone", "holds when the work's class starts alone"]],
  auto_candidate: [["impact_on_word", "holds when the work's class starts on a person's word"]],
};
export const SEL_SHUT = "Read-only. Edit rules opens it for a change.";

// --- the request template ------------------------------------------------------------------------------------------
export const FILING_ASKS: Record<string, string> = { project: "Which project is it in?", playbook: "Which playbook runs it?", class: "Which impact class is it?",
  outcome: "Which outcome item does it serve?", consent: "What may it change, with which keys?", check: "Which box check proves it?" };
export const FILING_KINDS = [["request", "Questions the Planner asks"], ["item", "An item released with its request names"],
  ["item_alone", "An item released alone names"]] as const;

// --- the loops that act in a phase ---------------------------------------------------------------------------------
const LOOP_ON: Record<string, string[] | null> = { "review.changes": ["review", "build"], "run.ended": ["plan", "build"], "run.committed": ["build"],
  "request.unplanned": ["plan"], "request.adoptable": ["plan"], "step.blocks": ["build", "act"], "change.waits": ["review", "merge"],
  "host.blocks": null, "after.closed": null, "wait.replied": null, "hold.stands": null, "hold.lifted": null, "agents.differ": [],
  "train.passed": ["verify"], "train.failed": ["verify"], "train.stalled": ["verify"], "train.fixed": ["verify"],
  "train.repin": ["pin", "verify"], "train.ship": ["ship"], "train.after_shipped": ["ship"], "train.after_failed": ["ship"],
  "train.after_stopped": ["ship"], "train.deploy_failed": ["ship", "live_check"], "train.smoke_failed": ["live_check"] };
/** A reaction row (`when / then / why`, or `rows` whose last is the act's) as the keys these loops read. */
export function rowKeys(r: Obj): Obj & { states?: string[]; work?: string[]; on?: string } {
  const row = (Array.isArray(r.rows) ? (r.rows as Obj[])[(r.rows as Obj[]).length - 1] || {} : r) as Obj;
  const out: Obj & { states?: string[]; work?: string[]; on?: string } = { ...r };
  for (const t of Array.isArray(row.when) ? (row.when as string[]) : []) {
    const m = /^(state|work) (is|in) (.*)$/.exec(String(t));
    if (m) out[m[1] === "state" ? "states" : "work"] = m[3].replace(/[[\]]/g, "").split(",").map((x) => x.trim());
    else if (LOOP_FACT[String(t).replace("_", ".")]) out.on = String(t).replace("_", ".");
  }
  for (const a of ([] as unknown[]).concat(row.then || [])) { const [k, ...v] = String(a).split(" "); if (k !== "nobody") out[k] = v.join(" "); }
  return out;
}
export type LoopLine = { name: string; says: string; file: string; key: string };
export function loopsOf(lc: Lifecycle, pb: Obj | null, b: string, ph: Phase): [LoopLine[], LoopLine[]] {
  const reactions = (isObj(lc.doc?.reactions) ? lc.doc!.reactions : isObj(lc.pack?.reactions) ? lc.pack!.reactions : {}) as Record<string, unknown>;
  const run = (isObj(lc.doc?.run) ? lc.doc!.run : isObj(lc.pack?.run) ? lc.pack!.run : {}) as Obj;
  const mine = Object.keys(statesOf(lc, pb, b, ph)[1]), here: LoopLine[] = [], every: LoopLine[] = [];
  for (const [name, raw] of Object.entries(reactions)) {
    if (!isObj(raw)) continue;
    const r = rowKeys(raw);
    const named = [...(r.states || []), ...(r.work || [])], at = LOOP_ON[r.on || ""];
    const fact = r.on === "state.entered" && (r.states || []).length ? `it enters ${andList(r.states!)}` : LOOP_FACT[r.on || ""] || r.on || "";
    const loop = { name, says: `${fact}${r.after_min ? `, after ${r.after_min} min` : ""}: ${loopDoes(r)}`, file: "lifecycle.yml", key: `reactions.${name}` };
    if (named.length) { if (named.some((st) => mine.includes(st))) here.push(loop); }
    else if (at === null || at === undefined) every.push(loop);
    else if (at.includes(ph.name)) here.push(loop);
  }
  const at = `playbooks.${b}.phases.${ph.name}`;
  if (RUN_PHASES.includes(ph.name) && Number.isInteger(ph.appetite)) here.push({ name: "Hold at the run budget", says: `past ${pluralOf(ph.appetite!, "run", "runs")}: hold it and ask whoever holds release`, file: "playbooks.yml", key: `${at}.appetite` });
  const why = (rows: unknown, then: string) => ((Array.isArray(rows) ? rows : []).find((x) => isObj(x) && x.then === then) as Obj | undefined)?.why as string | undefined;
  if (why(ph.again, "again")) here.push({ name: "Send it back", says: `${why(ph.again, "again")}: back to ${phaseName(ph.name)}, wake the planning role`, file: "playbooks.yml", key: `${at}.again` });
  if (why(ph.exit_check, "wait")) here.push({ name: "Wait for what it produces", says: `${why(ph.exit_check, "wait")}: its word waits until it holds`, file: "playbooks.yml", key: `${at}.exit_check` });
  if (RUN_PHASES.includes(ph.name)) {
    const starts = run.starts as Obj | undefined;
    if (isObj(starts)) here.push({ name: "Start a run again", says: `no run within ${starts.within_min} min: wake it again, ${pluralOf(Number(starts.retries || 0), "more time", "more times")}`, file: "lifecycle.yml", key: "run.starts" });
    for (const wk of Array.isArray(run.wakes) ? (run.wakes as Obj[]).map(rowKeys) : []) if (isObj(wk)) here.push({ name: String(wk.name), says: `a run ends ${andList((wk.states as string[]) || [])}: wake the ${wk.wake}`, file: "lifecycle.yml", key: `run.wakes.${wk.name}` });
  }
  return [here, every];
}

// --- the plan checks -------------------------------------------------------------------------------------------------
export const CHECK_OF: Record<string, string> = { "not serves_outcome": "serves_outcome", "not live_path": "live_path", "not build_waits_on_building": "build_waits_on_building" };
export const CHECK_SAYS: Record<string, string> = { "not serves_outcome": "an item names nothing it serves", "not live_path": "an outcome item has no live path",
  "not build_waits_on_building": "building work waits on a ship or an outside party" };
export const CHECK_THEN: Record<string, string> = { ask_serves: "ask a person once; no agent gets it until someone says release on it", ask_live: "ask a person once",
  ask_builds: "ask a person once", none: "dispatch, asking nothing" };
export const FL_MARKS = ["kind", "playbook", "serves", "due", "after", "waits_on", "parked", "until", "more_lands", "land_after", "after_kind",
  "zoom", "type", "released_at", "held_at", "release_pos", "signature", "severity"];   // copy-lint: allow (the marks' keys, not copy)
export const WHAT = { verbs: { plan: "plan", build: "build", review: "review", check: "check", verify: "check", measure: "build", fix: "build", diagnose: "build" } as Record<string, string> };
