// The vendored json-editor inside a kit component (decision 3): Settings > Files and a rules file's page keep its form,
// whose DOM 7 test files assert (`[data-schemapath]`, `.json-editor-opt-in`, `.je-table`), until a schema form of the
// kit's replaces it outside this work. The editor is the page's own `/vendor/jsoneditor.js` (a global script, loaded
// once), built with admin.js `schemaForm`'s options. `RulesForm` is a rules file's form as admin.js `schemaForm` drew it:
// the schema prepared for it (lib/rules-form.ts `formOf`, with `wrapsLong` here, which measures the page), a help's
// first sentence with Show all (`shortHelp`), a row json-editor made itself given every field (`everyField`), and what
// the form showed when it first opened kept by its name, so a filler never reaches the file (`fromForm`). Its fields
// take the kit's field look (json-editor.css).
import * as React from "react";
import { cn } from "@/lib/cn";
import { formOf, HELP_FIRST, isObj, rawFrom, type Obj } from "@/lib/rules-form";
import { Skeleton, Status } from "./parts";
import "./json-editor.css";

/** One of json-editor's own editors, as `everyField` reads it. */
type Part = { cached_editors?: Record<string, unknown>; editors?: Record<string, unknown>; addObjectProperty: (k: string) => void;
  onChange: (bubble: boolean) => void };
export type Editor = { on: (e: string, f: () => void) => void; getValue: () => unknown; destroy: () => void;
  editors?: Record<string, unknown>; getEditor?: (path: string) => Part | null };
type Theme = { getDescription: (text: string) => HTMLElement; wholeHelp?: (text: string) => HTMLElement };
type JSONEditorCtor = {
  new (el: HTMLElement, options: Record<string, unknown>): Editor;
  defaults: { editors: { string: { prototype: { purify: (v: string) => string } } }; themes?: { html?: { prototype: Theme } };
    languages?: Record<string, Record<string, string>> };
};
declare global { interface Window { JSONEditor?: JSONEditorCtor } }

let loading: Promise<JSONEditorCtor> | null = null;
export function loadJsonEditor(src = "/vendor/jsoneditor.js"): Promise<JSONEditorCtor> {
  if (window.JSONEditor) return Promise.resolve(window.JSONEditor);
  loading ??= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = () => (window.JSONEditor ? resolve(window.JSONEditor) : reject(new Error("json-editor did not load.")));
    s.onerror = () => { loading = null; reject(new Error("json-editor did not load.")); };
    document.head.append(s);
  });
  return loading;
}

/** admin.js `schemaForm`'s options: no JSON editing, no property picker, no delete-all, and no fold but the one a key's
 *  schema allows (a rules file's top-level keys: rules-form `foldsTop`). */
export const OPTIONS = {
  theme: "html", iconlib: null, disable_edit_json: true, disable_properties: true, disable_collapse: true,
  disable_array_delete_all_rows: true, disable_array_delete_last_row: true, prompt_before_delete: false,
  show_opt_in: false, use_default_values: true, no_additional_properties: false, required_by_default: false,
  array_controls_top: false,
} as const;

// --- a help's first sentence ---------------------------------------------------------------------------------------
// A field's help is its schema's description, which json-editor drew whole above the field: on a phone, the list of
// every fact and hold a reaction's `when` reads stood above each row's terms, three times on the `built` reaction
// (STK-4086). A help of more than one sentence shows its first, and Show all opens the rest in place. Code in it
// (`wake Conductor`) reads as code, as on the rest of the page.
const CODE = "ic rounded-control bg-page px-inline font-code text-code";
function codeIn(el: HTMLElement, text: string) {
  el.replaceChildren(...text.split(/(`[^`\n]+`)/).filter(Boolean).map((part) => (/^`[^`\n]+`$/.test(part)
    ? Object.assign(document.createElement("code"), { className: CODE, textContent: part.slice(1, -1) })
    : document.createTextNode(part))));
}
function shortHelp(p: HTMLElement, text: string): HTMLElement {
  const whole = String(text || "");
  const cut = whole.match(HELP_FIRST);
  codeIn(p, cut ? cut[1] : whole);
  if (!cut) return p;
  const rest = document.createElement("span");
  rest.className = "help-rest";
  rest.hidden = true;
  codeIn(rest, ` ${whole.slice(cut[0].length)}`);
  const all = document.createElement("button");
  Object.assign(all, { type: "button", className: "help-all", textContent: "Show all" });
  all.setAttribute("aria-expanded", "false");
  all.addEventListener("click", () => {
    const open = rest.hidden;
    rest.hidden = !open;
    all.setAttribute("aria-expanded", String(open));
    all.textContent = open ? "Show less" : "Show all";
  });
  p.append(rest, " ", all);
  return p;
}
function helpsShort(JSONEditor: JSONEditorCtor) {
  const theme = JSONEditor.defaults.themes?.html?.prototype;
  if (!theme || theme.wholeHelp) return;
  theme.wholeHelp = theme.getDescription;
  theme.getDescription = function (this: Theme, text: string) { return shortHelp(this.wholeHelp!(text), text); };
}

// --- a top-level key's fold ---------------------------------------------------------------------------------------
// A rules file's form starts folded at its top-level keys (rules-form `foldsTop`): json-editor's own toggle, in the kit's
// words (Show, Hide: its `button_expand` and `button_collapse`), drawn at the end of the key's heading as the kit's Fold
// draws them (json-editor.css). For a screen reader it names its key and says whether it is open; a key opened stays
// open while the page is open, as a Fold does (`OPEN`, by the screen shown and the key's path). The key's box says it is
// folded (`data-folded`), so what a screen adds to the key (Files' lines) folds with it.
function foldsSay(JSONEditor: JSONEditorCtor) {
  const en = JSONEditor.defaults.languages?.en;
  if (en) Object.assign(en, { button_expand: "Show", button_collapse: "Hide" });
}
const OPEN = new Set<string>();
/** What json-editor marked in an element's own style attribute: a toggle it hid, a tab it did not choose. Read, never
 *  set: the page's look is its classes (json-editor.css). */
const marked = (el: HTMLElement, rule: RegExp) => rule.test(el.getAttribute("style") || "");
export function foldsNamed(holder: HTMLElement, schema: Obj) {
  tabsNamed(holder);
  const shown = holder.closest<HTMLElement>("[data-shown]")?.dataset.shown || "";
  const ps = (isObj(schema.properties) ? schema.properties : {}) as Record<string, Obj>;
  for (const b of holder.querySelectorAll<HTMLButtonElement>(".json-editor-btntype-toggle")) {
    const path = b.closest<HTMLElement>("[data-schemapath]")?.dataset.schemapath || "";
    const key = path.split(".")[1] || "";
    if (marked(b, /display:\s*none/) || b.dataset.fold !== undefined || path.split(".").length !== 2) continue;
    const name = String(ps[key]?.title || key), at = `${shown} ${path}`;
    const box = holder.querySelector<HTMLElement>(`[data-schemapath="${CSS.escape(path)}"]`);   // a key of several shapes: its own
    const say = () => {
      const open = b.textContent?.trim() === "Hide";
      if (open) OPEN.add(at); else OPEN.delete(at);
      if (box) box.dataset.folded = String(!open);
      b.setAttribute("aria-expanded", String(open));
      b.setAttribute("aria-label", `${open ? "Hide" : "Show"} ${name}`);
    };
    b.dataset.fold = key;
    if (OPEN.has(at)) b.click();
    say();
    b.addEventListener("click", say);
  }
}

// A list of more than five mappings shows one entry at a time (rules-form `foldsTop`: json-editor's `tabs-top`), its tabs
// drawn as the kit's Tabs (json-editor.css). json-editor's tab is a plain box it marks chosen by its style: each is a tab
// for a screen reader and the keyboard, chosen as json-editor chose it, and one listener on the form keeps that so for a
// tab a new entry adds.
const TAB = ".je-tab--top";
function tabsNamed(holder: HTMLElement) {
  for (const list of holder.querySelectorAll<HTMLElement>(".je-tabholder--top")) {
    const title = list.closest("[data-schemapath]")?.querySelector(":scope > .je-header > span:not(.je-header-button-holder)");
    const words = [...(title?.childNodes || [])].filter((n) => n.nodeType === Node.TEXT_NODE).map((n) => n.textContent).join("").trim();
    list.setAttribute("role", "tablist");
    if (words) list.setAttribute("aria-label", words);       // its title's words, never the opt-in box's hidden label
    for (const tab of list.querySelectorAll<HTMLElement>(`:scope > ${TAB}`)) {
      tab.setAttribute("role", "tab");
      tab.tabIndex = 0;
      tab.setAttribute("aria-selected", String(!marked(tab, /opacity:\s*0\.5/)));
    }
  }
  if (holder.dataset.tabs !== undefined) return;
  holder.dataset.tabs = "";
  holder.addEventListener("click", (e) => {
    const tab = (e.target as HTMLElement).closest<HTMLElement>(TAB);
    if (tab?.parentElement) for (const t of tab.parentElement.querySelectorAll(`:scope > ${TAB}`)) t.setAttribute("aria-selected", String(t === tab));
  });
  holder.addEventListener("keydown", (e) => {
    const tab = (e.target as HTMLElement).closest<HTMLElement>(TAB);
    if (tab && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tab.click(); }
  });
}

export function JsonEditorForm({ schema, startval, onChange, onReady, disabled, className }: {
  schema: Record<string, unknown>; startval: unknown; onChange?: (v: unknown) => void;
  onReady?: (editor: Editor, holder: HTMLElement) => void; disabled?: boolean; className?: string;
}) {
  const holder = React.useRef<HTMLDivElement>(null);
  const [state, setState] = React.useState<"loading" | "ready" | string>("loading");
  const latest = React.useRef({ onChange, onReady });
  React.useEffect(() => { latest.current = { onChange, onReady }; });
  React.useEffect(() => {
    let ed: Editor | null = null, gone = false;
    loadJsonEditor().then((JSONEditor) => {
      if (gone || !holder.current) return;
      JSONEditor.defaults.editors.string.prototype.purify = (v) => v;     // a pattern's `<name>` stays (STK-3877)
      helpsShort(JSONEditor);
      foldsSay(JSONEditor);
      ed = new JSONEditor(holder.current, { ...OPTIONS, schema, startval });
      ed.on("ready", () => { setState("ready"); if (ed && holder.current) latest.current.onReady?.(ed, holder.current); });
      ed.on("change", () => { if (ed && holder.current) { tabsNamed(holder.current); latest.current.onChange?.(ed.getValue()); } });
    }).catch((e: Error) => setState(e.message));
    return () => { gone = true; ed?.destroy(); };
  }, [schema, startval]);
  return (
    <div className={cn("grid min-w-0 gap-stack", className)}>
      {state === "loading" ? <Skeleton lines={4} /> : state !== "ready" ? <Status tone="bad">{state}</Status> : null}
      <fieldset disabled={disabled} className="m-0 min-w-0 border-0 p-0">
        <div ref={holder} className="form kit-form" />
      </fieldset>
    </div>
  );
}

// --- a rules file's form ---------------------------------------------------------------------------------------------
// A field shows its value on one line, cut where the field ends ("the issue it waited on closed: its holde", a reaction's
// why at 400 px on a real team's rules, STK-4079). A text field whose longest value in the file is wider than the field
// can be (the dialog's width at most, inside the page's and the card's padding) is a text box instead, which grows with
// its text (json-editor.css `textarea[data-wraps]`). `val` is the form's value, in the shape of `sch`.
const FIELD_PAD = 70;                                     // [data-main]'s side padding and the form card's
export function wrapsLong(sch: Obj, val: unknown): Obj {
  const root = getComputedStyle(document.documentElement);
  const most = parseFloat(root.getPropertyValue("--role-size-dialog")) || 440;
  const main = document.querySelector("[data-main]");
  const room = Math.min(most, main && main.clientWidth ? main.clientWidth - FIELD_PAD : most) - 20;   // less its own padding
  const pen = document.createElement("canvas").getContext("2d");
  if (!pen) return sch;
  const body = getComputedStyle(document.body);
  pen.font = `400 ${body.fontSize} ${body.fontFamily || "sans-serif"}`;
  const walk = (s: unknown, v: unknown) => {
    if (!isObj(s) || v === undefined || v === null) return;
    if (s.type === "string" && !s.enum && !s.format && typeof v === "string" && pen.measureText(v).width > room) {
      const options = isObj(s.options) ? s.options : {};
      s.format = "textarea";
      s.options = { ...options, inputAttributes: { ...(isObj(options.inputAttributes) ? options.inputAttributes : {}), "data-wraps": "" } };
    }
    if (Array.isArray(v) && isObj(s.items)) v.forEach((x) => walk(s.items, x));
    if (isObj(v) && isObj(s.properties)) Object.entries(v).forEach(([k, x]) => walk((s.properties as Obj)[k], x));
  };
  walk(sch, val);
  return sch;
}

// json-editor sets a row's value without a field the value lacks, but its Add button builds a new row with every
// field. A file started from nothing has rows json-editor made itself (a required list's first row: zones.yml's first
// zone showed only its name): each mapping in such a row gets its missing fields as json-editor's own Add property does,
// so it shows every field too, and the blank ones never reach the file (fromForm).
export function everyField(ed: Editor) {
  const inRow = (path: string) => path.split(".").some((p) => /^\d+$/.test(p));
  for (const path of Object.keys(ed.editors || {}).filter(inRow).sort((a, b) => a.split(".").length - b.split(".").length)) {
    const part = ed.getEditor?.(path);
    if (!part || !part.cached_editors || !part.editors) continue;
    const missing = Object.keys(part.cached_editors).filter((k) => !(k in part.editors!));
    for (const k of missing) part.addObjectProperty(k);
    if (missing.length) part.onChange(true);
  }
}

/** What each form of a file showed when it first opened, by its name, kept while the file is open. */
export type Starts = Map<string, unknown>;

/**
 * One form of a rules file. `schema` is the file's (or a part of it), `doc` its value when the form opens; `name` keeps
 * what it first showed in `starts`. `onChange(value, start)` hands on the form's value and that first look; `flushes`
 * gets a call that hands on what the fields hold now, before json-editor's frame, so Review reads the field just left
 * (STK-3765). `fresh`: the file is started from nothing (`everyField`).
 */
export function RulesForm({ schema, doc, name, starts, fresh, onChange, onReady, flushes, disabled, className }: {
  schema: Obj; doc: unknown; name: string; starts: Starts; fresh?: boolean;
  onChange: (value: unknown, start: unknown) => void; onReady?: (holder: HTMLElement) => void;
  flushes?: Set<() => void>; disabled?: boolean; className?: string;
}) {
  const [form] = React.useState(() => formOf(schema, doc, wrapsLong));       // once: the form keeps its own fields
  const at = React.useRef<{ ed: Editor | null; last: string | undefined; holder?: HTMLElement }>({ ed: null, last: undefined });
  const latest = React.useRef({ onChange, onReady, starts });
  React.useEffect(() => { latest.current = { onChange, onReady, starts }; });
  // json-editor says a change a frame after it. A field's blur says its change again, which changes nothing and is no
  // change: it no longer drops the review asked for since.
  const changed = React.useCallback(() => {
    const ed = at.current.ed;
    if (!ed) return;
    if (at.current.holder) foldsNamed(at.current.holder, form.schema);   // a shape chosen since: its key's fold named
    const v = ed.getValue(), text = JSON.stringify(v);
    if (text === at.current.last) return;
    at.current.last = text;
    latest.current.onChange(v, latest.current.starts.get(name));
  }, [name, form.schema]);
  React.useEffect(() => {
    if (!flushes) return;
    flushes.add(changed);
    return () => { flushes.delete(changed); };
  }, [flushes, changed]);
  const ready = React.useCallback((ed: Editor, holder: HTMLElement) => {
    if (fresh) everyField(ed);
    const kept = latest.current.starts;
    if (!kept.has(name)) kept.set(name, rawFrom(ed.getValue(), form.schema));
    foldsNamed(holder, form.schema);
    at.current.ed = ed;
    at.current.holder = holder;
    latest.current.onReady?.(holder);
  }, [fresh, name, form.schema]);
  return <JsonEditorForm schema={form.schema} startval={form.startval} disabled={disabled} className={className}
    onReady={ready} onChange={changed} />;
}
