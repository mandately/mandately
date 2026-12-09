// A setting's value and its change in words (shell.js `settingShown`, `settingSaid`, `settingChange`,
// `settingRowsChange`, `rulesSays` and their helpers, STK-4063 to STK-4068), the same words today's page says.
import type { Control, Where } from "@/kit/setting";
import { isObj, type Obj } from "./obj";
import { pluralOf } from "./words";

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
const rowsOf = (n: number) => pluralOf(n, "row", "rows");

/** The value as the page says it: a row as its columns ("input 4, output 20"), a list of rows a row at a time, and a
 *  rule table (rows with a `when`) by how many rows it holds. */
export function settingShown(v: unknown): string {
  if (v === undefined || v === null || v === "") return "not set";
  if (Array.isArray(v)) {
    if (!v.length) return "none";
    if (v.every((x) => isObj(x) && "when" in x)) return rowsOf(v.length);
    return v.map(settingShown).join(v.some((x) => x && typeof x === "object") ? "; " : ", ");
  }
  if (typeof v === "boolean") return v ? "on" : "off";
  if (typeof v === "object") {
    const e = Object.entries(v as Obj);
    return e.length ? e.map(([k, x]) => `${k} ${settingShown(x)}`).join(", ") : "none";
  }
  return String(v);
}

export type Column = { key: string; title: string; kind?: string; default?: { value?: unknown; says?: string; file: string; key: string } | null } & Obj;

/** A row's value as its columns: a row written as its one value (`short`, a word's command) reads as that column. */
export function settingRow(c: Control | null, v: unknown): Obj {
  if (isObj(v)) return v;
  const short = c && "short" in c ? (c as Obj).short : undefined;
  return typeof short === "string" && v !== null && v !== undefined ? { [short]: v } : {};
}

/** A row by its name in its table (`services.api`: "api"), or a list's row by its place, counted from 1. */
export function settingRowKey(w: Pick<Where, "key">): string {
  const last = String(w.key[w.key.length - 1]);
  return /^\d+$/.test(last) ? String(Number(last) + 1) : last;
}
export function settingRowName(w: Pick<Where, "key" | "title">): string {
  return /^\d+$/.test(String(w.key[w.key.length - 1])) ? `${String(w.title).toLowerCase()} ${settingRowKey(w)}` : settingRowKey(w);
}

/** A value in the words its field shows: a row each column by its title, in the field's order. */
export function settingSaid(c: Control | null, v: unknown): string {
  const titled = (row: Obj) => {
    const cols = (c && Array.isArray((c as Obj).columns) ? (c as Obj).columns : []) as Column[];
    const known = cols.map((x) => x.key);
    return [...cols.filter((x) => row[x.key] !== undefined && row[x.key] !== null).map((x) => `${x.title}: ${settingShown(row[x.key])}`),
      ...Object.keys(row).filter((k) => !known.includes(k)).map((k) => `${k}: ${settingShown(row[k])}`)].join("; ");
  };
  if (c && c.kind === "row" && isObj(v)) return titled(v);
  if (c && c.kind === "rows" && Array.isArray(v)) return v.length ? v.map((r) => titled(isObj(r) ? r : {})).join(" · ") : "none";
  return settingShown(v);
}

/** A picker's empty choice in words: what an unset value means, from the schema's "Without it, ..." help. */
export function settingUnset(help?: string | null): string {
  const m = /Without it, (.+?)\.(?:\s|$)/.exec(help || "");
  return m ? `Not set: ${m[1]}` : "Not set";
}

const KEEPS_CAPITAL = ["I", "Mandately", "Multica"];
/** A sentence after a colon: "A request ..." reads "a request ...", a name keeps its capital. */
export function lowerFirst(s: string): string {
  const first = String(s).split(/\s/)[0];
  return /^[A-Z][a-z]*$/.test(first) && !KEEPS_CAPITAL.includes(first) ? s[0].toLowerCase() + s.slice(1) : s;
}

/** What a change does where the screen gives no words of its own: the title, the new value and the one it replaces. */
export function settingChange(w: Where, v: unknown): string {
  const c = w.control;
  if (c && c.kind === "rules") return rulesSays(w.title, w.value, v);
  if (c && c.kind === "row") {
    const cols = (c as Obj).columns as Column[];
    const name = settingRowKey(w), was = settingRow(c, w.value), now = settingRow(c, v);
    if (v === null) return `${w.title} ${name} is taken out.`;
    if (w.value === null || w.value === undefined) {
      const set = cols.filter((x) => now[x.key] !== null && now[x.key] !== undefined);
      return `${w.title} ${name} is added${set.length ? `: ${set.map((x) => `${lowerFirst(x.title)} ${settingShown(now[x.key])}`).join(", ")}` : ""}.`;
    }
    const old = (x: Column) => ((was[x.key] === null || was[x.key] === undefined) && x.default
      ? `${x.default.value !== null && x.default.value !== undefined ? settingShown(x.default.value) : x.default.says}, Mandately's own default`
      : settingShown(was[x.key]));
    const of = /^\d+$/.test(String(w.key[w.key.length - 1])) ? (x: Column) => `${w.title} ${name}'s ${lowerFirst(x.title)}` : (x: Column) => x.title;
    return cols.filter((x) => !same(now[x.key], was[x.key])).map((x) => `${of(x)}: ${settingShown(now[x.key])}, was ${old(x)}.`).join(" ");
  }
  if (c && c.kind === "rows") return settingRowsChange(w, v);
  return `${w.title}: ${settingSaid(c, v)}, was ${settingWas(w)}.`;
}

/** The value a change replaces in words: the file's, else Mandately's own default with its value where the default is
 *  a constant ("2, Mandately's own default"), else that default by name alone. */
export function settingWas(w: Where): string {
  const own = w.value === null && !w.counts ? w.own_default : null;
  if (!own) return settingSaid(w.control, w.value);
  return own.value !== null && own.value !== undefined ? `${settingSaid(w.control, own.value)}, Mandately's own default` : "Mandately's own default";
}

/** "not set" on its own line, with what it means: the screen's own words (`says(null)`), else the schema's `x-unset`. */
export function settingNotSet(w: Pick<Where, "unset">, mine?: string | null): string {
  const meaning = mine || w.unset;
  return meaning ? `not set: ${lowerFirst(meaning)}` : "not set";
}

/** What a change to a list of rows does, naming only what changed: a row added, taken out or moved, else each changed
 *  column of each row, then the rows added or taken out at the end. */
export function settingRowsChange(w: Where, v: unknown): string {
  const c = w.control as Obj;
  const cols = c.columns as Column[];
  const was = Array.isArray(w.value) ? (w.value as Obj[]) : [], now = Array.isArray(v) ? (v as Obj[]) : [];
  const nth = (i: number) => `${(c.row as string) || "Row"} ${i + 1}`;
  const without = <T>(xs: T[], i: number) => xs.filter((_, j) => j !== i);
  const holds = (r: Obj | undefined) => cols.filter((x) => r && r[x.key] !== undefined && r[x.key] !== null)
    .map((x) => `${lowerFirst(x.title)} ${settingShown(r![x.key])}`).join(", ");
  const added = (i: number) => `${nth(i)} is added${holds(now[i]) ? `: ${holds(now[i])}` : ""}.`;
  if (now.length === was.length + 1) {
    for (let i = 0; i < now.length; i++) if (same(without(now, i), was)) return added(i);
  }
  if (was.length === now.length + 1) {
    for (let i = 0; i < was.length; i++) if (same(without(was, i), now)) return `${nth(i)} is taken out.`;
  }
  if (was.length === now.length) {
    for (let i = 0; i < was.length; i++) {
      for (let j = 0; j < now.length; j++) {
        if (j !== i && same(now[j], was[i]) && same(without(now, j), without(was, i))) return `${nth(i)} moves to place ${j + 1}.`;
      }
    }
  }
  const said: string[] = [];
  for (let i = 0; i < Math.min(was.length, now.length); i++) {
    for (const x of cols) {
      const a = (now[i] || {})[x.key], b = (was[i] || {})[x.key];
      if (!same(a, b)) said.push(`${nth(i)}'s ${lowerFirst(x.title)}: ${settingShown(a)}, was ${settingShown(b)}.`);
    }
  }
  for (let i = was.length; i < now.length; i++) said.push(added(i));
  for (let i = now.length; i < was.length; i++) said.push(`${nth(i)} is taken out.`);
  return said.join(" ");
}

/** A rule table's change in words: the rows added, changed and removed, and whether the order moved. */
export function rulesSays(title: string, was: unknown, now: unknown): string {
  type R = { when?: string[]; then?: string; why?: string };
  const key = (r: R) => JSON.stringify([(r && r.when) || [], r && r.then, r && r.why]);
  const old = (Array.isArray(was) ? was : []).filter(isObj) as R[], next = (Array.isArray(now) ? now : []).filter(isObj) as R[];
  const before = old.map(key), after = next.map(key);
  const gone = old.filter((_, i) => !after.includes(before[i])), added = next.filter((_, i) => !before.includes(after[i]));
  const out: string[] = [];
  if (gone.length === 1 && added.length === 1 && old.length === next.length && old.indexOf(gone[0]) === next.indexOf(added[0])) {
    out.push(`row ${next.indexOf(added[0]) + 1} is now "${added[0].why}"`);
  } else {
    for (const r of gone) out.push(`the row "${r.why}" is removed`);
    for (const r of added) out.push(`a new row ${next.indexOf(r) + 1}, "${r.why}"`);
  }
  const kept = after.filter((k) => before.includes(k)), was2 = before.filter((k) => after.includes(k));
  const moved = kept.map((k, i) => (k !== was2[i] ? i : -1)).filter((i) => i >= 0);
  if (moved.length === 2 && moved[1] === moved[0] + 1 && kept[moved[0]] === was2[moved[1]]) {
    const a = JSON.parse(kept[moved[1]])[2], b = JSON.parse(kept[moved[0]])[2];
    out.push(`the row "${a}" moves below "${b}"`);
  } else if (moved.length) out.push("the rows are in a new order");
  if (!out.length) return `${title}: no row changes.`;
  return `${title}: ${out.join("; ")}.`;
}

/** A layer's value in its line: a list of rows by how many it holds ("5 rows"), never the whole table again. */
export function settingLayerValue(w: Where, v: unknown): string {
  if (!Array.isArray(v) || !v.some((x) => x && typeof x === "object")) return settingSaid(w.control, v);
  const word = String((w.control && (w.control as Obj).row) || "row").toLowerCase();
  return `${v.length} ${v.length === 1 ? word : `${word}s`}`;
}

/** A refusal that names the setting it is shown under, `<file>: <key>: ...`, without them: for a `bare` setting. */
export const settingOwnProblem = (file: string, at: string, problem: string) =>
  (String(problem).startsWith(`${file}: ${at}: `) ? String(problem).slice(`${file}: ${at}: `.length) : problem);

/** A typed text as the value it was: a number or true or false stays one where the file held one. */
export const settingTyped = (s: string, was: unknown): unknown => (typeof was === "number" && /^-?\d+(\.\d+)?$/.test(String(s).trim()) ? Number(s)
  : typeof was === "boolean" && (s === "true" || s === "false") ? s === "true" : s);
