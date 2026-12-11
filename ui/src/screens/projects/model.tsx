// Projects' read (/api/projects, cli/projects.py) and what the list and a project's page say of it: each item's state
// as the list counts it, a project's health read from its outcome items (never typed), its next named event, and the
// change a person gives on the page (the list, the zoom, a move), kept on the ledger as their word.
import * as React from "react";
import { Button } from "@/kit/controls";
import type { Kept } from "@/kit/page";
import { Hint, IssueRef, Row, type Rule } from "@/kit/parts";
import { toasts } from "@/kit/overlays";
import { api } from "@/lib/api";
import type { Obj } from "@/lib/obj";
import { useInPlace } from "@/lib/query";
import { clockOf, dayOf, pluralOf } from "@/lib/words";

export type Phase = { name: string; on: boolean; state: string; optional?: boolean };
export type Item = { text: string; state: string; no_path?: string | null; served_by: string[]; waits: string[];
  phases?: { playbook: string; phases: Phase[] } | null };
export type Move = { from: string; to: string; may: boolean; why?: string | null; words: string[]; who?: string | null;
  holders?: string[]; class?: string | null };
export type Waiting = { name: string; at: string; word?: string | null; move?: string[]; outcomes?: unknown; zoom?: unknown };
export type Matrix = { request: string; title: string; outcome?: string | null; full: boolean; gaps: string[]; columns: string[];
  rows: { row: string; from?: string | null; cells: Record<string, string | null> }[]; rule: Rule; by?: string | null; at?: string | null };
/** A project's week so far (cli/projects.py `this_week`): its priced agent runs, their cost and the cost on its outcome
 *  items, the runs with no price, and its asks and rework as the By outcome report's first sentence says them. */
export type Week = { runs: number; cost: number; outcome: number; unpriced: number; asks: string; rework: string };
export type Project = {
  name: string; stage?: string | null; stage_name?: string | null; items: Item[]; listed: string[]; true: number; flagged: number;
  open: number; requests: string[]; stuck?: string | null; move?: Move | null; waiting?: Waiting[]; unwritten?: string | null;
  moves: { rule: string; verdict: string; by: string; to: string; at: string; reason?: string }[];
  burnup?: { weeks: { week: string; since?: string; done: number; scope: number }[]; rule: Rule } | null; matrices?: Matrix[];
  asks: { id: string; what: string; found: string; if_no_answer: string; issue: string; options: [string, string][] }[];
  findings: Record<string, string[]>; zoom: string[];
  block?: { stage?: string | null; stage_name?: string | null; old: boolean; rule: Rule } | null;
  changes: { rule: string; by?: string | null; reason?: string | null; request: string; at: string }[];
  week?: Week | null;
};
export type Stage = { name: string; exit?: string | string[]; who?: string | Obj; turns_on?: string[]; stay?: number };
export type Data = Kept & { read: boolean; projects: Project[]; stages: Stage[]; change?: { may: boolean; why: string };
  /** every agent run that finished this week so far, whatever its project (cli/projects.py `week`) */
  week?: { since: string; until: string; runs: number; cost: number; unpriced: number; currency: string; rule: Rule };
  rules?: { stages?: Rule; change?: Rule; moved?: Rule; item?: Rule; matrix?: Rule; zoom?: Rule; burnup?: Rule; week?: Rule;
    checks?: Record<string, Rule> } };

/** A change to a project's list, as its line says it. */
export const changeTitle = (c: Project["changes"][number]) => c.rule === "outcomes.agreed" ? (c.by ? `${c.by} agreed the list` : "The list was agreed")
  : c.rule === "projects.dropped" ? "A change from this page was not written"
  : c.by ? `${c.by} changed the list on this page` : "The list changed on the board";

export const PLAYBOOKS_DOCS = "https://mandately.dev/reference/rules/playbooks#projects-on-your-board";
export const RECORDS = "Mandately records the move on its next pass.";
export const NEXT_PASS = "Mandately writes it on your board on its next pass.";
export const NO_LIST_YET = "This project has no outcome list. Write one in its description on your board, with its stage, and the watch reads it on its next pass.";

/** An item's state as the list counts it: an item whose wait lapsed has no path, whatever its issues say. */
export const stateOf = (it: Item) => (it.no_path ? "no path" : it.state);

/** The states in the order the list and the page show them, each with its words and its mark: done a filled bar,
 *  in work a lighter one, waiting a grey one, no path dashed in amber, no request yet a plain outline. */
export const KINDS: readonly { key: string; words: string; bar: string; dot: string; ink: string }[] = [
  { key: "true", words: "Done", bar: "bg-accent", dot: "bg-accent", ink: "text-accent" },
  { key: "in work", words: "In work", bar: "bg-accent/40", dot: "border-2 border-solid border-accent bg-[linear-gradient(90deg,var(--color-accent)_50%,transparent_50%)]", ink: "text-text" },
  { key: "waiting", words: "Waiting", bar: "bg-muted/50", dot: "border-2 border-solid border-muted/60", ink: "text-text" },
  { key: "no path", words: "No path", bar: "border border-dashed border-warning", dot: "border border-dashed border-warning", ink: "text-warning" },
  { key: "no request", words: "No request yet", bar: "border border-solid border-muted", dot: "border border-solid border-muted", ink: "text-muted" },
  { key: "dropped", words: "Dropped", bar: "", dot: "border border-solid border-border", ink: "text-muted" },
];
export const kindOf = (key: string) => KINDS.find((k) => k.key === key) || { key, words: key, bar: "", dot: "", ink: "text-muted" };

export type Health = { tone: "ok" | "warn" | "quiet"; words: string };
export type Next = { day: string | null; item: string; wait: string };
/** What the list's row and the page's facts read of a project: its items by state, done of listed (a dropped item is
 *  off the list), its health and its next named event. */
export type Shape = { counts: Record<string, number>; listed: number; done: number; dropped: number; nopath: number;
  health: Health; next: Next | null };

// The day a wait names: its own ISO day first ("2026-12-13: the window closes"), else the day it should pass by
// ("..., by 13 December 2026", core.outcomes `_wait_words`).
function dayIn(wait: string): Date | null {
  const iso = /^(\d{4}-\d{2}-\d{2})\b/.exec(wait), by = /\bby (\d{1,2} [A-Z][a-z]+ \d{4})\s*$/.exec(wait);
  const d = iso ? new Date(`${iso[1]}T00:00:00Z`) : by ? new Date(`${by[1]} 00:00 UTC`) : null;
  return d && !isNaN(d.getTime()) ? d : null;
}

export function shapeOf(p: Project): Shape {
  const counts: Record<string, number> = {};
  for (const it of p.items) counts[stateOf(it)] = (counts[stateOf(it)] || 0) + 1;
  const dropped = counts.dropped || 0, listed = p.items.length - dropped, done = counts.true || 0;
  const nopath = counts["no path"] || 0, noreq = counts["no request"] || 0;
  const health: Health = nopath ? { tone: "warn", words: `${pluralOf(nopath, "item has", "items have")} no path` }
    : !p.listed.length || !listed ? { tone: "quiet", words: "No outcome list" }
    : noreq === listed ? { tone: "quiet", words: "No request yet" } : { tone: "ok", words: "On track" };
  // the earliest named event an item waits on: a dated wait first, else the first wait that names none
  let next: (Next & { at: number }) | null = null;
  for (const it of p.items) {
    if (stateOf(it) !== "waiting") continue;
    for (const w of it.waits) {
      const d = dayIn(w), at = d ? d.getTime() : Infinity;
      if (!next || at < next.at) next = { at, item: it.text, wait: w, day: d ? dayOf(d.toISOString(), { month: "short", timeZone: "UTC" }) : null };
    }
  }
  return { counts, listed, done, dropped, nopath, health, next: next ? { day: next.day, item: next.item, wait: next.wait } : null };
}

/** An amount of money as Reports writes it: "0.74 USD". */
export const money = (v: number, currency = "") => `${v.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${currency ? ` ${currency}` : ""}`;

/** A sentence of the By outcome report (cli/dashboards `_outcome_line`) after its label: "Asks: 1, answered in 9 min
 *  (median). Given unchanged: 100%." as "1, answered in 9 min (median). Given unchanged: 100%". */
export const afterLabel = (said: string, label: RegExp) => {
  const s = said.replace(label, "").replace(/\.$/, "");
  return s.charAt(0).toUpperCase() + s.slice(1);
};

/** Words as the rules write them, read: "follow_ups" as "follow ups", with a capital where it starts a sentence. */
export const words = (name: string, capital?: boolean) => { const w = String(name || "").replace(/_/g, " "); return capital ? w.charAt(0).toUpperCase() + w.slice(1) : w; };

export const keys = (ks: string[]) => ks.map((k, i) => <React.Fragment key={k}>{i ? ", " : ""}<IssueRef issue={k} /></React.Fragment>);

// "after WX-1, by 20 Nov" (core.outcomes `_wait_words`) is "waits on WX-1 to close, by 20 Nov"; any other wait as it reads.
export function waitSaid(w: string): React.ReactNode {
  const m = /^after (.+?)(?:, by (.+))?$/.exec(w);
  if (!m) return `waits on ${w}`;
  return <>waits on {keys(m[1].split(", "))} to close{m[2] ? `, by ${m[2]}` : ""}</>;
}

// A change to the project, kept as the person's word: a toast says it was said, as a word's does (kit/word.tsx), the
// control shows its new state, and the project is read again, which says what waits for the next pass.
export function useProjectChange(said: (at: string) => [string, string], onDone: (at: string) => void) {
  return useInPlace((body: Obj) => api<{ at: string }>("/api/project", body), (r) => {
    const [title, description] = said(clockOf(r.at));
    toasts.add({ title, description });
    onDone(r.at);
  }, ["/api/projects"]);
}

// --- a change to the list or the zoom, as the person's word (STK-3106): its button, then the change and its
// confirmation in place, then the recorded state; off for a person without `release`, naming who may. --------------------
export function EditButton({ what, label, d, onOpen }: { what: "outcomes" | "zoom"; label: string; d: Data; onOpen: () => void }) {
  const off = !d.change?.may;
  return (
    <Row>
      <Button data-edit={what} disabled={off} aria-describedby={off ? `pj-why-${what}` : undefined} onClick={onOpen}>{label}</Button>
      {off && d.change?.why ? <Hint as="span" id={`pj-why-${what}`} data-no-right="">{d.change.why}</Hint> : null}
    </Row>
  );
}

export function WaitingSays({ p, what }: { p: Project; what: "outcomes" | "zoom" }) {
  const mine = (p.waiting || []).filter((w) => w[what] !== null && w[what] !== undefined);
  return <>{mine.map((w, i) => <Hint key={i} data-change-waits={what}>{w.name} {what === "zoom" ? "set the zoom" : "changed the outcome list"} at {clockOf(w.at)}. {NEXT_PASS}</Hint>)}</>;
}
