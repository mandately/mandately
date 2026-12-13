// The issue page's read (GET /api/issue, cli/issue.py over core.issues) and the words issue.js keeps for it: the kinds
// of node, where a class was read from, how it starts, and the small helpers the page writes with (`mins`,
// `ipMoney`, `classSays`). The view is `issue:page:<key>`.
import * as React from "react";
import type { Kept } from "@/kit/page";

export type RuleAt = { file: string; key: string; rule?: string } | null | undefined;
/** Who said or did it, and when. */
type ByAt = { by: string; at: string };

export type Node = { key: string; kind: string; issue?: string | null; level: number; here?: boolean; open?: boolean;
  says?: string; state?: string; title?: string; by?: string; rule?: RuleAt; fold?: string | null; who?: string[] };
export type Ask = { id: string; what: string; open: boolean; who: string[]; may: string[]; agent?: string | null;
  asked_by?: string; since?: string | null; word?: string | null; by?: string; said_at?: string; state?: string;
  replies: string[]; recommended?: string | null; on?: string | null; rule?: RuleAt;
  appetite?: { word: string; does: string } | null;
  status?: { state: string; label: string; says: string; rule: RuleAt } | null };
export type Draft = { playbook: string; playbook_from?: string; class: string; class_from?: string; kind: string;
  kind_from?: string; scope: string[]; keys: string[]; lines: [string, string][]; done?: string | null; name?: string;
  by?: string; at?: string };
type Klass = { name: string; key: string; start?: string; merge?: string; reach?: string; needs?: string[];
  rule?: RuleAt };
type Issue = {
  title?: string; kind: string; parent?: string | null; filed_by?: string | null; filed_at?: string | null; state?: string;
  closed?: boolean | string | null; after?: string | null; host?: boolean; plan: { key: string; title: string; role: string }[];
  draft: Draft | null; released?: boolean | string | null;
  confirmed: (ByAt & { edited: string[] } & Partial<Record<"playbook" | "class" | "kind", string>>) | null;
  confirming: { name: string; at: string; playbook: string; class: string; kind: string } | null;
  drafting: (ByAt & { role?: string; name?: string }) | null;
  draft_word: (ByAt & { waiting?: boolean; verdict?: string; reason?: string }) | null;
  consent: { scope: string[] | null; keys: string[] | null; other: [string, string][]; missing: string[] };
  class: { name: string; key: string; read?: string } | null; playbook?: string | null; work_kind?: string;
  start?: string | null; holders: string[];
};
type Stands = { scenario: string; head: string; tone?: string; rule?: RuleAt; train?: number | string;
  at?: string; smoke: { passed?: number; of?: number }; by?: string; asks?: number; who: string[]; to?: string;
  since?: string; drafted?: boolean; change?: string; said?: string; owner?: boolean; needs?: string; failed?: boolean;
  agent?: string; issue?: string; assignee?: string; landed?: Said | null };
type Budget = { budget: string; read?: boolean; day?: string; over: { cost: number; runs: number } | null;
  task_cap: number | null; cap: number | null; mtd: number | null; pace: number | null; warn: number | null;
  task_rule?: RuleAt; month_rule?: RuleAt };
export type Line = { at: string; who: string; unit: string; what: string; from?: string; cite?: RuleAt; rule?: string | null };
export type Change = { ref: string; title?: string; on?: string | null; outcome?: string; state?: string; closed?: boolean;
  verdict: { verdict: string; reason?: string; at: string } | null; counts_here?: boolean; via?: string; rule?: RuleAt };
export type Oversight = { kind: string; minutes: number };
// What the commands and the engine know of the issue (cli/issue.py `_readings`, STK-4496): each a line of the ledger
// with when, what the engine said and its rule.
export type Said = { at: string; said: string; by?: string; rule?: RuleAt };
type Hears = { words: string; state: string; class: string; start: string; merge: string; waits_for: string | null;
  hold_by: string | null; consent: { scope: string[] | null; keys: string[] | null; other: string[] }; go_paths: string[];
  asks: { what?: string | null; state: string; reply?: string | null; by?: string | null }[];
  spends: { pot?: string; kind: string; usd: number; what: string; approved: boolean }[]; rule?: RuleAt; words_rule?: RuleAt };
type ConsentRead = { block: string | null; fixed: string | null; comments: { by?: string; at?: string; text?: string }[];
  filing: Said[]; checked: boolean; lacks: string[]; parent: string | null; rule?: RuleAt; filing_rule?: RuleAt;
  needs_rule?: RuleAt; parent_rule?: RuleAt };
type PlanRead = { items: { key: string; title?: string; role?: string; order?: number; after?: string | null; state?: string | null;
  closed?: boolean }[]; of: { request: string; order?: number; items: number } | null; planners: { role: string; agent?: string | null }[];
  checks: { check: string; why: string; found: string[] }[]; rule?: RuleAt; planners_rule?: RuleAt; checks_rule?: RuleAt };
export type Typed = { value?: string | null; from: string; mark?: string; rule?: RuleAt };
type StartsRead = { waiting: { agent: string; name?: string; via?: string; since?: string; missed?: string | null; tries: number }[];
  missed: Said[]; twins: { keys: string[]; at?: string } | null; environment: string[]; notes: string[]; rule?: RuleAt;
  twins_rule?: RuleAt; environment_rule?: RuleAt };
type HostRead = { host: boolean; take: ByAt | null; covers: string[];
  covered_by: (ByAt & { issue: string }) | null; rule?: RuleAt; covers_rule?: RuleAt };
type AfterRead = { said: string | null; names: { key: string; state?: string | null; closed: boolean; read: boolean }[];
  dates: string[]; lifted: Said[]; rule?: RuleAt; lift_rule?: RuleAt; dates_rule?: RuleAt };
type Closing = { closed_by: Said | null; held: Said | null; merged: Said[]; rule?: RuleAt; holds_rule?: RuleAt };
type Landing = { lands: { change: string; head?: string; branch?: string; from?: string; at?: string; said: string; rule?: RuleAt }[];
  refused: Said[]; rule?: RuleAt; zone_rule?: RuleAt };
type Rounds = { state: string; by: string[]; rounds: number; cap: number; over: number | null; rule?: RuleAt; by_rule?: RuleAt };
/** What happened (/api/issue-history, cli/issue.py `HISTORY`): the issue's history and its lineage's, a read of its own. */
export type History = Kept & { key: string; timeline: Record<string, Line[]>; timeline_gap?: Record<string, { at: number; lines: number }> | null };
export type IssueRead = {
  key: string; as_of?: string; reading?: boolean; names?: Record<string, string>; issue: Issue; stands: Stands;
  klass: Klass | null; tree: Node[]; tree_cut?: boolean; wish?: string | null; asks: Ask[];
  form: { may_release: boolean; playbooks: { name: string; when?: string; kind?: string | null }[]; classes: Klass[];
    kinds: string[]; keys?: string[]; typical: Record<string, { n: number; low?: number | null; high?: number; currency?: string }>;
    typical_min: number };
  rules: Record<string, RuleAt>;
  runs: { count: number; minutes: number; cost: number | null; currency?: string; unpriced?: number;
    items: { job: string; agent?: string; outcome?: string; state?: string; minutes?: number | string | null; tokens?: number;
      woken_by_word?: boolean; agent_version?: string; skill_versions: Record<string, string>; seat?: string | null }[] };
  agents: { agent: string; runs: number; cost: number | null }[];
  oversight: { here: Oversight[]; lineage: Oversight[]; caps: { ask: number; step: number; review: number } };
  steps: { step: string; state: string; by?: string; sha?: string; change?: string; rule?: RuleAt }[];
  reviews: { cap: number; rounds: number; items: { word: string; sha?: string; at: string }[] };
  spend: { currency: string; budgets: Budget[]; rule?: RuleAt; said_rule?: RuleAt; said?: string | null };
  words: { last: Record<string, ByAt & { verdict?: string }>; waiting: { word: string; name: string; at: string }[] };
  changes: Change[]; pr_link?: string | null;

  phase: { playbook: string; now?: string | null; steps: { name: string; state: string }[]; rule?: RuleAt } | null;
  /** `class <name>`: classes.yml `work_classes` to pick from, the class of work it has now and who set it by a word */
  work_class?: { choices: string[]; now?: string | null; by?: string | null; at?: string | null; rule: RuleAt;
    right: string | null; right_rule: RuleAt } | null;
  hears: Hears; consent_read: ConsentRead; plan: PlanRead; typed: { kind: Typed; playbook: Typed; history: Said[] };
  starts: StartsRead; host: HostRead; after: AfterRead; closing: Closing; landing: Landing; rounds: Rounds[];
};

// The words for what the ledger keeps as names.
export const NODE_KINDS: Record<string, string> = { project: "Project", request: "Request", item: "Build", ask: "Ask",
  step: "Step", host: "Host step", review: "Review", change: "Pull request" };
export const KIND_ABOUT: Record<string, string> = { request: "A request", item: "A build", ask: "An ask",
  step: "A step for a person", host: "Host-session work" };
export const VIA: Record<string, string> = { title: "its title", branch: "its branch", run: "the board's run its branch names" };
export const READ: Record<string, string> = { impact: "the issue's impact", label: "a label", standing: "a standing row in classes.yml",
  "first line": "its first line", default: "your default class", request: "its request",
  confirmed: "a person's confirmation of the Planner's draft" };
export const START: Record<string, string> = { release: "It starts on a release", standing: "It is standing work: it starts without a release",
  parent: "It starts with its parent's release", alone: "It starts without anyone's word",
  review: "It starts once the Reviewer agrees, or on a release", take: "It starts when a host session takes it" };

export const state = (s?: string | null) => String(s || "").replace(/_/g, " ");
export const mins = (m: number) => (m >= 90 ? `${Math.round((m / 60) * 10) / 10} h` : `${Math.round(m)} min`);
export const ipMoney = (n: number, cur?: string) => `${Number(n).toFixed(2)} ${cur || ""}`.trim();
export const ipPct = (share: number) => `${Math.round(share * 100)}%`;

// How a class starts and merges, from classes.yml `start` and `merge`.
const IP_STARTS: Record<string, string> = { alone: "starts alone", release: "starts on release" };
const IP_MERGES: Record<string, string> = { alone: "merges alone", go: "merges on go", review: "merges on the Reviewer's pass" };
export const classSays = (c?: Klass | null) => (c && c.start ? `${IP_STARTS[c.start] || `starts on ${c.start}`}, ${IP_MERGES[c.merge || ""] || (c.reach
  ? `merges once it reaches ${c.reach}` : `merges on ${c.merge}`)}` : "");
export const ipClassName = (c?: { name: string; key: string } | null) => (c ? `${c.name} (${c.key})` : "");

/** What every part of the page reads: the issue's read, a person by name where it gives one (cli/issue.py `renamed`),
 *  what is unfolded while the page is open, the node lit after a click in the tree, and a read again after a word. */
export type IssueCtx = {
  d: IssueRead; name: (id: string) => string; names: (ids?: string[]) => string;
  unfolded: Set<string>; toggle: (key: string) => void; lit: string | null; again: () => void;
};
export const Ctx = React.createContext<IssueCtx | null>(null);
export const useIssue = () => React.useContext(Ctx)!;
