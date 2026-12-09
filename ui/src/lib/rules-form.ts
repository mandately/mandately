// A rules file's form and its change, as today's admin.js drew them (STK-3325, STK-4074): the schema's preparation for
// json-editor (`withOptIn`, `noRowsInRows`, `typesInWords`), the file's value in the form's shape and back (`toForm`,
// `rawFrom`, `fromForm`, `orderLike`), the edits that turn the file into what a tool or the form holds (`opsFor`, made
// on the file's text so its comments stay, POST /api/edit) and what each edit changes in words (`settingName`,
// `editWords`). Pure: the parts that read the page (`wrapsLong`, `everyField`, a help's first sentence) are
// kit/json-editor.tsx's.
import { isObj, type Obj } from "./obj";

export { isObj, type Obj };
export type Op = { op: "set" | "put" | "remove" | "rename"; key: string[]; value?: unknown; after?: string; to?: string };

export const clone = <T>(v: T): T => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
const canon = (v: unknown): unknown => (Array.isArray(v) ? v.map(canon)
  : isObj(v) ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v);
/** Key order is layout, not a change. */
export const same = (a: unknown, b: unknown) => JSON.stringify(canon(a)) === JSON.stringify(canon(b));

/** The keys of a file the form leaves out: `format` is mand upgrade's. */
export const UNSHOWN = ["format"];

// --- the edits: a tool's model against the file as read ------------------------------------------------------------
// A mapping of mappings (`states`, `models`) is changed key by key, and so is each item of a list of mappings that keeps
// its length (STK-3495: a set of the whole list wrote each item on one line and dropped its comments); any other value
// is set whole, a one-line mapping kept on its line.
const sameItems = (a: unknown, b: unknown): a is Obj[] => Array.isArray(a) && Array.isArray(b) && a.length > 0
  && a.length === b.length && a.every(isObj) && b.every(isObj);
export function opsFor(a: Obj, b: Obj, base: string[] = []): Op[] {
  const ops: Op[] = [];
  for (const k of Object.keys(a)) if (!(k in b)) ops.push({ op: "remove", key: [...base, k] });
  const keys = Object.keys(b);
  keys.forEach((k, i) => {
    const key = [...base, k];
    const x = a[k], y = b[k];
    if (!(k in a)) ops.push({ op: "put", key, value: y, after: i ? keys[i - 1] : undefined });
    else if (same(x, y)) return;
    else if (isObj(x) && isObj(y) && (!base.length || (Object.keys(x).length && Object.values(x).every(isObj))))
      ops.push(...opsFor(x, y, key));
    else if (sameItems(x, y))                          // a list of mappings (alerts' sources): item by item, by its number
      x.forEach((item, n) => ops.push(...opsFor(item, (y as Obj[])[n], [...key, String(n)])));
    else ops.push({ op: "set", key, value: y });
  });
  return ops;
}

// --- the form's value and the file's ------------------------------------------------------------------------------
// The file keeps its maps (`models: {claude-opus-5-5: {...}}`); the form shows each as a table whose column `x-map`
// holds the key. json-editor fills a field the file lacks with an empty or zero value: such a value never reaches the
// file, and a field emptied in the form leaves it. A key the schema does not name stays as the file has it.
const empty = (v: unknown) => v === "" || v === null || v === undefined || (Array.isArray(v) && !v.length)
  || (isObj(v) && !Object.keys(v).length);
// A field that holds one of several shapes (`oneOf`: a repository's one workflow file, or a list of workflows) is read by
// the branch for its value's shape, so that branch's maps are shown and kept as it says.
const shapeOf = (v: unknown) => (Array.isArray(v) ? "array" : isObj(v) ? "object" : "value");
type Sch = Obj | undefined;
const branch = (sch: Sch, v: unknown): Sch => (sch && Array.isArray(sch.oneOf)
  && (sch.oneOf as Obj[]).find((b) => (["array", "object"].includes(String(b.type)) ? b.type : "value") === shapeOf(v))) || sch;
const props = (sch: Sch): Obj => (sch && isObj(sch.properties) ? sch.properties : {});
const items = (sch: Sch): Sch => (sch && isObj(sch.items) ? sch.items : undefined);

// json-editor fills a number a new list item lacks (an alerts source's `reask_min`) with 0: where the field's minimum
// refuses 0 (json-editor reads `exclusiveMinimum: true` as above it), that 0 is its filler and never a value.
const zeroFill = (v: unknown, sch: unknown) => v === 0 && isObj(sch) && typeof sch.minimum === "number"
  && (sch.minimum > 0 || (sch.minimum === 0 && sch.exclusiveMinimum === true));

// A number or true/false in a text field (a deploy input) shows as its text, and keeps its type while that text is unchanged.
const asText = (v: unknown) => typeof v === "number" || typeof v === "boolean";

export function toForm(v: unknown, s: Sch): unknown {
  const sch = branch(s, v);
  if (!sch || v === undefined || v === null) return v;
  if (sch.type === "string" && asText(v)) return String(v);
  if (sch["x-map"] && isObj(v)) {            // by the value's shape: a field may hold one value or a map (a role's model)
    const k = String(sch["x-map"]), val = sch["x-map-value"] as string | undefined, ip = props(items(sch));
    return Object.entries(v).map(([name, x]) => (val ? { [k]: name, [val]: toForm(x, ip[val] as Sch) }
      : { [k]: name, ...(isObj(x) ? toForm(x, items(sch)) as Obj : {}) }));
  }
  if (sch.type === "array" && Array.isArray(v) && sch.items) return v.map((x) => toForm(x, items(sch)));
  if (isObj(v) && sch.properties) {
    const out: Obj = { ...v };
    for (const [k, ps] of Object.entries(props(sch))) if (k in v) out[k] = toForm(v[k], ps as Sch);
    return out;
  }
  return v;
}

/** The form's value in the file's shape, nothing dropped: what the form showed when it opened, to tell its fillers apart. */
export function rawFrom(v: unknown, s: Sch): unknown {
  const sch = branch(s, v);
  if (!sch || v === undefined || v === null) return v;
  if (sch["x-map"] && Array.isArray(v)) {
    const k = String(sch["x-map"]), val = sch["x-map-value"] as string | undefined, ip = props(items(sch)), out: Obj = {};
    for (const row of v) if (isObj(row) && !empty(row[k])) {
      const { [k]: name, ...rest } = row;
      out[String(name).trim()] = val ? rawFrom(row[val], ip[val] as Sch) : rawFrom(rest, items(sch));
    }
    return out;
  }
  if (sch.type === "array" && Array.isArray(v)) return v.map((x) => rawFrom(x, items(sch)));
  if (isObj(v)) return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, rawFrom(x, props(sch)[k] as Sch)]));
  return v;
}

export function orderLike(orig: unknown, out: unknown): unknown {
  if (!isObj(orig) || !isObj(out)) return out;
  const res: Obj = {};
  for (const k of Object.keys(orig)) if (k in out) res[k] = out[k];
  for (const k of Object.keys(out)) if (!(k in res)) res[k] = out[k];
  return res;
}

export function fromForm(v: unknown, s: Sch, orig: unknown, start: unknown): unknown {
  const sch = branch(s, v);
  if (!sch) return v;
  if (sch.type === "string" && asText(orig) && String(orig) === v) return orig;
  if (sch["x-map"] && Array.isArray(v)) {
    const k = String(sch["x-map"]), val = sch["x-map-value"] as string | undefined, ip = props(items(sch)), out: Obj = {};
    for (const row of v) {
      if (!isObj(row) || empty(row[k])) continue;
      const name = String(row[k]).trim();
      const was = isObj(orig) ? orig[name] : undefined, first = isObj(start) ? start[name] : undefined;
      if (val) {
        const x = fromForm(row[val], ip[val] as Sch, was, first);
        if (!empty(x) || was !== undefined) out[name] = empty(x) && was !== undefined ? was : x;
      } else {
        const { [k]: _drop, ...rest } = row;
        void _drop;
        out[name] = fromForm(rest, { ...items(sch), properties: Object.fromEntries(Object.entries(ip).filter(([p]) => p !== k)) },
          was, first);
      }
    }
    return orderLike(orig, out);
  }
  if (sch.type === "array" && Array.isArray(v)) {
    return v.map((x, i) => fromForm(x, items(sch), Array.isArray(orig) ? orig[i] : undefined, Array.isArray(start) ? start[i] : undefined));
  }
  if (isObj(v)) {
    const ps = props(sch), out: Obj = {};
    const had = (k: string) => isObj(orig) && k in orig;
    const shape = (z: unknown) => (Array.isArray(z) ? "list" : isObj(z) ? "map" : "value");
    for (const [k, x] of Object.entries(v)) {
      const was = isObj(orig) ? orig[k] : undefined;
      const y = fromForm(x, ps[k] as Sch, was, isObj(start) ? start[k] : undefined);
      if (had(k) && shape(was) !== shape(y) && !empty(was)) { out[k] = was; continue; }  // a shape the form cannot hold
      if (had(k)) { if (!empty(y) || empty(was)) out[k] = empty(y) ? was : y; continue; }  // emptied: it leaves
      if (empty(y) || y === false || zeroFill(y, ps[k])) continue;                       // a filler the file never had
      if (isObj(start) && k in start && same(start[k], y)) continue;                     // shown when the form opened, untouched
      out[k] = y;
    }
    // a key the form never shows (`format`) is kept; any other that is gone was unticked, one no schema names too
    // (playbooks' zoom.rework.change: json-editor shows every key of the value, with its box)
    if (isObj(orig)) for (const [k, x] of Object.entries(orig)) if (!(k in v) && !(k in out) && UNSHOWN.includes(k)) out[k] = x;
    return orderLike(orig, out);
  }
  return v;
}

// --- the schema as json-editor draws it ---------------------------------------------------------------------------
/** Every key a mapping of the file may hold is in its form, a key the file lacks with a box to add it (json-editor's
 *  opt-in): each mapping reached by its keys alone, never a list's row, whose new rows show every field (STK-3325). */
export function withOptIn(sch: unknown): unknown {
  if (!isObj(sch) || sch.type !== "object" || !isObj(sch.properties)) return sch;
  return { ...sch, options: { ...(isObj(sch.options) ? sch.options : {}), show_opt_in: true },
    properties: Object.fromEntries(Object.entries(sch.properties).map(([k, v]) => [k, withOptIn(v)])) };
}

// A table's row is one line of fields: a list of mappings inside a row (a reaction's `rows`, a state's `limits`) drew a
// whole form in one cell, as narrow as the cell, and the row ran thousands of pixels tall with the rest of it blank
// (lifecycle.yml on a real team's rules, STK-3997). Such a list shows each row as a block of its fields instead.
const alts = (v: Obj): unknown[] => [v, ...(Array.isArray(v.oneOf) ? v.oneOf : []), ...(Array.isArray(v.anyOf) ? v.anyOf : [])];
const listOfMaps = (v: unknown) => isObj(v) && alts(v).some((b) => isObj(b) && b.type === "array"
  && isObj(b.items) && (b.items.type === "object" || isObj(b.items.properties)));
export function noRowsInRows(sch: unknown): unknown {
  if (Array.isArray(sch)) return sch.map(noRowsInRows);
  if (!isObj(sch)) return sch;
  const out: Obj = Object.fromEntries(Object.entries(sch).map(([k, v]) => [k, noRowsInRows(v)]));
  if (out.type === "array" && out.format === "table" && isObj(out.items)
    && alts(out.items).some((b) => isObj(b) && isObj(b.properties) && Object.values(b.properties).some(listOfMaps))) delete out.format;
  return out;
}

// A value that takes several types (a metadata mark's, `type: [string, integer, boolean]`) drew a picker reading
// "string", "integer" and "boolean", the schema's own words (STK-4086). json-editor gets each type as a branch named in
// words; the value it holds, and what the form reads and saves (toForm, fromForm), stay as they were.
const TYPE_WORDS: Record<string, string> = { string: "Text", integer: "A whole number", number: "A number", boolean: "Yes or no" };
export function typesInWords(sch: unknown): unknown {
  if (Array.isArray(sch)) return sch.map(typesInWords);
  if (!isObj(sch)) return sch;
  const out: Obj = Object.fromEntries(Object.entries(sch).map(([k, v]) => [k, typesInWords(v)]));
  if (!Array.isArray(out.type) || out.type.length < 2) return out;
  const { type, title, description, options, default: given, ...test } = out;
  const own = Object.entries({ title, description, options, default: given }).filter(([, v]) => v !== undefined);
  return { ...Object.fromEntries(own), oneOf: (type as string[]).map((t) => ({ ...test, type: t, title: TYPE_WORDS[t] || t })) };
}

// A rules file's form at rest (STK-4287's final sweep): each top-level mapping or list folded to its title, its help and
// its lines, opened one at a time (json-editor's own fold: `collapsed`, the fold allowed on these keys alone), and a list
// of `MANY` mappings or more drawn one entry at a time (json-editor's `tabs-top`; a table's too: schedule.yml's 24 jobs
// ran 26,000 px), each entry's tab named by its name.
export const MANY = 5;
const NAMES = ["name", "id", "key", "title", "label"];
const nameOf = (items: Obj): string | undefined => (items["x-map"] ? String(items["x-map"])
  : NAMES.find((n) => isObj(items.properties) && n in items.properties));
function oneAtATime(sch: unknown, v: unknown): unknown {
  if (!isObj(sch)) return sch;
  if (Array.isArray(sch.oneOf)) {                      // every shape kept: only the one this value takes is walked
    const b = branch(sch, v);
    return { ...sch, oneOf: (sch.oneOf as unknown[]).map((x) => (x === b ? oneAtATime(x, v) : x)) };
  }
  if (sch.type === "array" && Array.isArray(v) && isObj(sch.items)) {
    const many = v.length >= MANY && (sch.items.type === "object" || isObj(sch.items.properties));
    let items: Obj = sch.items;
    for (const x of v) items = oneAtATime(items, x) as Obj;
    const name = many ? nameOf({ ...items, "x-map": sch["x-map"] }) : undefined;
    return { ...sch, items: many && name ? { ...items, headerTemplate: `{{ self.${name} }}` } : items, ...(many ? { format: "tabs-top" } : {}) };
  }
  if (isObj(v) && isObj(sch.properties)) {
    return { ...sch, properties: Object.fromEntries(Object.entries(sch.properties).map(([k, ps]) => [k, k in v ? oneAtATime(ps, v[k]) : ps])) };
  }
  return sch;
}
export function foldsTop(sch: Obj, v: unknown): Obj {
  const out = oneAtATime(sch, v) as Obj;
  if (!isObj(out.properties)) return out;
  const folds = (ps: unknown): boolean => isObj(ps) && (ps.type === "object" || ps.type === "array" || isObj(ps.properties)
    || isObj(ps.items) || (Array.isArray(ps.type) && ps.type.some((t) => t === "object" || t === "array"))
    || (Array.isArray(ps.oneOf) && ps.oneOf.some(folds)));     // a key of several shapes: each shape's own fold
  return { ...out, properties: Object.fromEntries(Object.entries(out.properties).map(([k, ps]) => [k, folds(ps)
    ? { ...(ps as Obj), options: { ...(isObj((ps as Obj).options) ? (ps as Obj).options as Obj : {}), disable_collapse: false, collapsed: true } }
    : ps])) };
}

/** The schema and value one form opens with: the page names the setting already, and `format` is mand upgrade's, so
 *  the form shows neither; json-editor shows every key of its value, so a key the form never shows is left out of it
 *  as well as the schema. `wraps` (the page's measure, kit/json-editor.tsx) turns a long text field into a text box. */
export function formOf(sch: Obj, doc: unknown, wraps: (sch: Obj, val: unknown) => Obj = (s) => s): { schema: Obj; startval: unknown } {
  const shown = { ...sch, title: " ", description: undefined, options: { ...(isObj(sch.options) ? sch.options : {}), compact: true },
    properties: Object.fromEntries(Object.entries(props(sch)).filter(([k]) => !UNSHOWN.includes(k))) };
  const prepared = withOptIn(noRowsInRows(shown)) as Obj;
  const start = isObj(doc) ? Object.fromEntries(Object.entries(doc).filter(([k]) => !UNSHOWN.includes(k))) : doc;
  const startval = toForm(start, prepared);
  return { schema: typesInWords(foldsTop(wraps(prepared, startval), startval)) as Obj, startval };
}

// --- each edit in words ---------------------------------------------------------------------------------------------
/** A setting by its titles in the file's schema (a table's row by its key) (STK-3325: the person reads what a change
 *  does before the lines it makes). */
export function settingName(sch: unknown, key: string[]): string {
  const names: string[] = [];
  let node: unknown = sch;
  for (const k of key) {
    if (isObj(node) && node["x-map"] && isObj(node.items)) {
      names.push(k);
      const ip = props(node.items);
      node = node["x-map-value"] ? ip[String(node["x-map-value"])] : node.items;
    } else if (isObj(node) && isObj(node.properties) && k in node.properties) {
      node = node.properties[k];
      const title = isObj(node) && typeof node.title === "string" ? node.title : "";
      names.push(title.trim() ? title : k);
    } else if (isObj(node) && node.type === "array" && /^\d+$/.test(k)) {
      names.push(`entry ${Number(k) + 1}`);
      node = node.items;
    } else { names.push(k); node = null; }
  }
  return names.join(" › ");
}
const valueWords = (v: unknown): string => (v === undefined ? "unset" : Array.isArray(v) ? (v.length ? v.map(valueWords).join(", ") : "none")
  : isObj(v) ? JSON.stringify(v) : String(v));
function valueOf(doc: unknown, key: string[]): unknown {
  let x = doc;
  for (const k of key) { if (x === null || typeof x !== "object") return undefined; x = (x as Obj)[k]; }
  return x;
}

/** What each edit changes, in words: the setting by its titles and its value before and after. */
export function editWords(ops: Op[], sch: unknown, orig: unknown): string[] {
  const said = (key: string[], was: unknown, now: unknown): string[] => {
    const name = settingName(sch, key);
    if ((isObj(was) || was === undefined) && isObj(now) && (isObj(was) || Object.keys(now).length)) {
      // a mapping set whole (a row on one line) or added: each of its keys that changed
      const w = isObj(was) ? was : {};
      return [...new Set([...Object.keys(w), ...Object.keys(now)])].filter((k) => !same(w[k], now[k]))
        .flatMap((k) => said([...key, k], w[k], now[k]));
    }
    if (now === undefined) return [`${name}: taken out (it was ${valueWords(was)}).`];
    return [was === undefined ? `${name}: set to ${valueWords(now)}.` : `${name}: ${valueWords(was)} becomes ${valueWords(now)}.`];
  };
  return ops.filter((o) => isObj(o) && Array.isArray(o.key)).flatMap((o) => (o.op === "rename"
    ? [`${settingName(sch, o.key)}: renamed to ${o.to}.`]
    : said(o.key, valueOf(orig, o.key), o.op === "remove" ? undefined : o.value)));
}

/** A help's first sentence (admin.js `HELP_FIRST`), the rest behind Show all (STK-4086). */
export const HELP_FIRST = /^(.+?[.?!])\s+(?=[A-Z`])/s;
