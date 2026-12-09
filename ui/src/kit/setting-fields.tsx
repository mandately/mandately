// The field each kind of setting draws (cli/admin.py `control`; today's shell.js `settingField`, `rulesField`,
// `settingRows`, `settingPairs`, studio.js `chipsEdit`): a number, a text (a box as tall as its text when it is long), a
// date, a switch, a native pick, a list of texts as chips or as toggles of its values, a list whose order counts, a list
// of rows, a row of columns, a list of path patterns, a table of names each with one value, and a table of when / then /
// why rows. Each keeps today's hooks and accessible names. `on(v)` takes each new value; `off` switches every control
// of it off (no right, no stack, or shut until Edit rules).
import * as React from "react";
import { cn } from "@/lib/cn";
import { isObj } from "@/lib/obj";
import { lowerFirst, settingRow, settingShown, settingTyped, settingUnset, type Column } from "@/lib/setting-words";
import { Button, Input, linkLook, NativeSelect, Segmented, Switch, Textarea } from "./controls";
import { Badge, Chip, Hint, Label, Row, RuleRef, Status, Table } from "./parts";
import type { Control } from "./setting";

export type InputProps = { c: Control; v: unknown; on: (v: unknown) => void; id: string; label: string; off?: boolean;
  /** shown at full contrast, its value unchangeable (the states page; a composite kind is drawn off) */
  readOnly?: boolean };

const SET_LONG = 40;                                  // a text longer than this wraps, as each text of a row list does
const CHANGES = { "data-starts-change": "" } as const;
// A person with no right changes nothing: the setting passes that as `off` (setting.tsx, Rights' `may(null)`), and each
// control carries `data-starts-change`, which the headless check reads.

const own = (c: Control, v: unknown) => (c.default && (v === null || v === undefined) ? c.default : null);
const shownDefault = (d: NonNullable<Control["default"]>) => (d.value !== null && d.value !== undefined ? settingShown(d.value) : d.says);

/** The field a control draws, at value `v`. */
export function SettingInput(given: InputProps): React.ReactElement {
  const { c } = given;
  const simple = ["integer", "number", "text", "date", "switch", "pick"].includes(c.kind);
  const p = given.readOnly && !simple ? { ...given, off: true } : given;
  switch (c.kind) {
    case "rules": return <RulesField {...p} />;
    case "integer":
    case "number": return <NumberField {...p} />;
    case "text":
    case "date": return <TextField {...p} />;
    case "switch": {
      const d = own(c, p.v);
      return <Switch id={p.id} on={d ? !!d.value : !!p.v} label={p.label} disabled={p.off} readOnly={p.readOnly} onChange={(x) => p.on(x)} {...CHANGES} />;
    }
    case "pick": return <PickField {...p} />;
    case "chips": return c.options ? <Toggles {...p} options={c.options} /> : <ChipsEdit {...p} />;
    case "rows": return <RowsField {...p} />;
    case "order": return <OrderField {...p} />;
    case "paths": return <PathsField {...p} />;
    case "pairs": return <PairsField {...p} />;
    default: return <RowField {...p} />;
  }
}

function NumberField({ c, v, on, id, off, readOnly }: InputProps) {
  const d = own(c, v);
  const num = (t: string) => (t.trim() === "" ? null : Number(t));
  return <Input type="number" id={id} className="num w-number" step={c.kind === "integer" ? 1 : "any"}
    inputMode={c.kind === "integer" ? "numeric" : "decimal"} min={c.min ?? undefined} max={c.max ?? undefined}
    placeholder={d ? shownDefault(d) : undefined} value={v === null || v === undefined ? "" : String(v)} disabled={off} readOnly={readOnly}
    onChange={(e) => on(num(e.target.value))} {...CHANGES} />;
}

function TextField({ c, v, on, id, off, readOnly }: InputProps) {
  const was = React.useRef(v);                        // a typed text stays a number only where the file held one
  const d = own(c, v);
  const take = (t: string) => on(t === "" ? null : c.typed ? settingTyped(t, was.current) : t);
  const value = v === null || v === undefined ? "" : String(v);
  if (c.kind === "text" && (c.wraps || (typeof v === "string" && v.length > SET_LONG))) {
    return <Textarea id={id} rows={1} data-wraps="" minLength={c.min ?? undefined} maxLength={c.max ?? undefined} value={value}
      disabled={off} readOnly={readOnly} className="font-code text-code [field-sizing:content] resize-none"
      onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }}          // one line of the file: no new line in it
      onChange={(e) => take(e.target.value)} {...CHANGES} />;
  }
  return <Input id={id} type={c.kind === "date" ? "date" : "text"} className={cn(c.kind === "text" && "mono font-code text-code")}
    pattern={c.pattern ?? undefined} minLength={c.min ?? undefined} maxLength={c.max ?? undefined}
    placeholder={c.kind === "text" && d ? shownDefault(d) : undefined} value={value} disabled={off} readOnly={readOnly}
    onChange={(e) => take(e.target.value)} {...CHANGES} />;
}

function PickField({ c, v, on, id, label, off, readOnly }: InputProps) {
  const d = own(c, v);
  const given = c.options || [];
  const options = v === null || v === undefined || given.includes(v as string) ? given : [...given, v as string];   // the file's own value stays
  // the empty choice takes the key out: a row of a table goes, a key the file must hold is the check's to refuse
  const none = c.none || (d ? `${shownDefault(d)}, Mandately's own default` : settingUnset(c.help));
  return <NativeSelect id={id} aria-label={label} disabled={off} readOnly={readOnly} {...CHANGES}
    options={[["", none], ...options.map((o, i) => [String(i), String(o)] as const)]}
    value={v === null || v === undefined ? "" : String(options.indexOf(v as string))}
    onChange={(e) => on(e.target.value === "" ? null : options[Number(e.target.value)])} />;
}

/** A list of texts with set values as toggles, those it holds first; the order stays as drawn while it is changed. */
function Toggles({ v, on, id, label, off, options }: InputProps & { options: string[] }) {
  const list = Array.isArray(v) ? (v as string[]) : [];
  const [first] = React.useState(() => [...list, ...options.filter((o) => !list.includes(o))]);
  const order = [...first, ...options.filter((o) => !first.includes(o))];
  return (
    <div className="chips setting-tog flex flex-wrap gap-inline" role="group" aria-label={label} id={id}>
      {order.map((o) => {
        const pressed = list.includes(o);
        return (
          <button key={o} type="button" aria-pressed={pressed} data-chip={o} disabled={off} {...CHANGES}
            onClick={() => on(pressed ? list.filter((x) => x !== o) : [...list, o])}
            className={cn("tog rounded-button border border-solid px-control-x py-inline font-text text-small font-medium leading-none cursor-pointer transition-colors",
              pressed ? "on border-accent bg-accent text-on-accent hovered:bg-accent-hover" : "border-input-border bg-input text-muted hovered:text-text hovered:border-text",
              "disabled:cursor-not-allowed disabled:border-border disabled:bg-disabled disabled:text-disabled-text")}>{o}</button>
        );
      })}
    </div>
  );
}

/** A list of words: chips, each with a remove button, and a field to add one (studio.js `chipsEdit`). */
export function ChipsEdit({ v, on, id, label, off }: InputProps) {
  const list = Array.isArray(v) ? (v as unknown[]).map(String) : [];
  const [text, setText] = React.useState("");
  const add = () => { const t = text.trim(); if (t && !list.includes(t)) { on([...list, t]); setText(""); } };
  return (
    <div className="chips-edit grid min-w-0 gap-gap">
      {list.length ? (
        <div className="chips flex min-w-0 flex-wrap gap-inline">
          {list.map((x) => <Chip key={x} onRemove={off ? undefined : () => on(list.filter((y) => y !== x))} removeLabel={`Take ${x} off`}>{x}</Chip>)}
        </div>
      ) : null}
      <Row className="flex-nowrap">
        <Input id={id} placeholder="Add one" aria-label={`Add to ${label}`} value={text} disabled={off} {...CHANGES}
          onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
        <Button disabled={off} onClick={add} {...CHANGES}>Add</Button>
      </Row>
    </div>
  );
}

/** A list of rows (classes.yml `standing`): each a row of its columns, with its own Remove, and Add a row; each text
 *  wraps, so a row is as tall as its text. On a phone its fields take the row's whole width and Remove goes under them
 *  (STK-4144: beside them it left an id or an email less room than the row has). */
function RowsField({ c, v, on, id, label, off }: InputProps) {
  const rows = (Array.isArray(v) ? v : []).map((r) => ({ ...(isObj(r) ? r : {}) }));
  const cols = (c.columns || []).map((col) => ({ ...col, wraps: true }));
  return (
    <div className="setting-rows grid min-w-0 gap-stack" data-setting-rows="">
      {rows.map((r, n) => (
        <div key={n} className="setting-rows-r flex flex-wrap items-end gap-gap" data-setting-rows-r={String(n)}>
          <div className="grow basis-0 max-wide:basis-full">
            <RowField c={{ kind: "row", columns: cols }} v={r} id={n ? `${id}-r${n}` : id} label={label} off={off}
              on={(x) => { const next = rows.map((y) => ({ ...y })); next[n] = x as Record<string, unknown>; on(next); }} />
          </div>
          <Button tone="ghost" disabled={off} aria-label={`Remove row ${n + 1} of ${label}`} {...CHANGES}
            onClick={() => on(rows.filter((_, j) => j !== n))}>Remove</Button>
        </div>
      ))}
      <Button disabled={off} data-setting-add-row="" {...CHANGES} onClick={() => on([...rows, {}])}>Add a row</Button>
    </div>
  );
}

/** A list whose order counts (selection.yml `order.admission`): its keys first to last, each moved earlier or later or
 *  taken off, and a key it lacks added at the end. */
function OrderField({ c, v, on, id, label, off }: InputProps) {
  const list = Array.isArray(v) ? (v as string[]) : [];
  const mv = (i: number, by: number) => { const next = [...list]; const [x] = next.splice(i, 1); next.splice(i + by, 0, x); on(next); };
  const left = (c.options || []).filter((o) => !list.includes(o));
  const x = "x shrink-0 cursor-pointer border-0 bg-transparent p-0 leading-none text-muted hovered:text-text disabled:cursor-not-allowed disabled:text-disabled-text";
  return (
    <div className="setting-order grid min-w-0 gap-gap" role="group" aria-label={label} id={id}>
      <ol className="okeys m-0 flex list-none flex-wrap gap-gap p-0">
        {list.map((k, i) => (
          <li key={k} className="okey inline-flex items-center gap-inline rounded-control border border-solid border-border bg-page px-gap py-inline text-small">
            <button type="button" className={x} aria-label={`Move ${k} earlier`} disabled={off || i === 0} onClick={() => mv(i, -1)} {...CHANGES}>←</button>
            <span className="mono font-code text-code">{`${i + 1}. ${k}`}</span>
            <button type="button" className={x} aria-label={`Move ${k} later`} disabled={off || i === list.length - 1} onClick={() => mv(i, 1)} {...CHANGES}>→</button>
            <button type="button" className={x} aria-label={`Take ${k} off`} disabled={off} onClick={() => on(list.filter((y) => y !== k))} {...CHANGES}>×</button>
          </li>
        ))}
      </ol>
      {left.length ? (
        <NativeSelect aria-label={`Add to ${label}`} disabled={off} value="" {...CHANGES}
          options={[["", "Add a key"], ...left.map((o) => [o, o] as const)]} onChange={(e) => { if (e.target.value) on([...list, e.target.value]); }} />
      ) : null}
    </div>
  );
}

/** A row of a table: each column its own field, the row's value the columns' (an object among them its own row); a row
 *  written as its one value while it holds no other (`short`) is sent so. A column of toggles, or a row inside the row,
 *  is a group named by its title, never inside a label. On a phone each field is a line of its own (STK-4144: two to a
 *  line ran a field off the edge). */
function RowField({ c, v, on, id, off }: InputProps) {
  const row = settingRow(c, v);
  const cols = (c.columns || []) as (Column & Control)[];
  const send = (next: Record<string, unknown>) => {
    const keys = Object.keys(next), order = cols.map((col) => col.key);
    const ordered = Object.fromEntries([...order.filter((k) => k in next), ...keys.filter((k) => !order.includes(k))].map((k) => [k, next[k]]));
    on(c.short && keys.length === 1 && keys[0] === c.short ? next[c.short] : ordered);
  };
  const idOf = (col: Column & Control, i: number) => (i || col.kind === "row" ? `${id}-${i}` : id);
  const group = (col: Control) => col.kind === "row" || (col.kind === "chips" && !!col.options);
  return (
    <div className="setting-row flex min-w-0 flex-wrap gap-x-stack gap-y-gap" data-setting-row="">
      {cols.map((col, i) => {
        const kids = (
          <>
            <Hint as="span">{col.title}</Hint>
            <SettingInput c={col} v={row[col.key]} id={idOf(col, i)} label={col.title} off={off}
              on={(x) => { const next = { ...row }; if (x === null) delete next[col.key]; else next[col.key] = x; send(next); }} />
            {col.default && (row[col.key] === null || row[col.key] === undefined) ? (
              <Hint as="span" className="setting-own" data-own-default={`${col.default.file} ${col.default.key}`}>
                Mandately's own default · {col.default.file} · {col.default.key}
              </Hint>
            ) : null}
          </>
        );
        return group(col)
          ? <div key={col.key} className="setting-c grid min-w-0 gap-inline max-wide:basis-full">{kids}</div>
          : <label key={col.key} className="setting-c grid min-w-0 gap-inline max-wide:basis-full" htmlFor={idOf(col, i)}>{kids}</label>;
      })}
    </div>
  );
}

/** A list of path patterns, each as its repository and its path (`api:alembic/*` holds in api only, a path alone in
 *  every repository); a path is added or taken off as a whole. */
function PathsField({ c, v, on, id, off }: InputProps) {
  const split = (s: unknown) => { const t = String(s ?? ""); const i = t.indexOf(":"); return i < 0 ? { repo: null as string | null, path: t } : { repo: t.slice(0, i), path: t.slice(i + 1) }; };
  const list = (Array.isArray(v) ? v : []).map(split);
  const send = (next: typeof list) => on(next.map((x) => (x.repo ? `${x.repo}:${x.path ?? ""}` : x.path ?? "")));
  const repos = `${id}-repos`;
  return (
    <div className="setting-rows grid min-w-0 gap-stack" data-setting-paths="">
      {c.repos && c.repos.length ? <datalist id={repos}>{c.repos.map((r) => <option key={r} value={r} />)}</datalist> : null}
      {list.length ? null : <Hint data-setting-none="">None yet.</Hint>}
      {list.map((r, n) => (
        <div key={n} className="setting-rows-r flex min-w-0 items-end gap-gap" data-setting-item={String(n)}>
          <div className="setting-row flex min-w-0 grow basis-0 flex-wrap gap-x-stack gap-y-gap">
            {(["repo", "path"] as const).map((k, i) => {
              const fid = n || i ? `${id}-${n}-${i}` : id;
              const title = k === "repo" ? "Repository" : "Path";
              return (
                <label key={k} className="setting-c grid min-w-0 gap-inline" htmlFor={fid}>
                  <Hint as="span">{title}</Hint>
                  <Input id={fid} className="mono font-code text-code" list={k === "repo" ? repos : undefined}
                    placeholder={k === "repo" ? "Every repository" : undefined} aria-label={`${title}, path ${n + 1}`} disabled={off}
                    value={r[k] ?? ""} {...CHANGES}
                    onChange={(e) => { const next = list.map((x) => ({ ...x })); next[n][k] = (e.target.value === "" && k === "repo" ? null : e.target.value) as string; send(next); }} />
                </label>
              );
            })}
          </div>
          <button type="button" className="x shrink-0 cursor-pointer border-0 bg-transparent p-control-y leading-none text-muted hovered:text-danger disabled:cursor-not-allowed disabled:text-disabled-text"
            aria-label={`Take ${r.path || `path ${n + 1}`} off`} disabled={off} {...CHANGES}
            onClick={() => send(list.filter((_, j) => j !== n))}>×</button>
        </div>
      ))}
      <Row>
        <Button disabled={off} data-setting-add="" {...CHANGES} onClick={() => send([...list, { repo: null, path: "" }])}>Add a path</Button>
      </Row>
    </div>
  );
}

/** A table of names, each with one value (lifecycle.yml `fixes.metadata`), a name and its value a line; a line with no
 *  name writes nothing, and a name said twice is refused, naming it, with nothing sent. */
function PairsField({ c, v, on, id, off }: InputProps) {
  type Line = { k: string; x: string; was: unknown; n: number };
  const [lines, setLines] = React.useState<Line[]>(() => Object.entries(isObj(v) ? v : {})
    .map(([k, x], n) => ({ k, x: x === null || x === undefined ? "" : String(x), was: x, n })));
  const [twice, setTwice] = React.useState<string | null>(null);
  const count = React.useRef(lines.length);
  const [focus, setFocus] = React.useState<number | null>(null);
  const send = (next: Line[]) => {
    setLines(next);
    const named = next.filter((r) => r.k), dup = named.find((r, i) => named.findIndex((y) => y.k === r.k) !== i);
    setTwice(dup ? dup.k : null);
    if (!dup) on(Object.fromEntries(named.map((r) => [r.k, settingTyped(r.x, r.was)])));
  };
  const name = c.name || "Name", value = c.value || "Value";
  return (
    <div className="setting-rows grid min-w-0 gap-stack" data-setting-pairs="">
      <div className="setting-rows grid min-w-0 gap-stack">
        {lines.length ? null : <Hint data-setting-none="">None yet.</Hint>}
        {lines.map((r, n) => (
          <div key={r.n} className="setting-rows-r flex min-w-0 items-end gap-gap" data-setting-item={String(n)}>
            <div className="setting-row flex min-w-0 grow basis-0 flex-wrap gap-x-stack gap-y-gap">
              {[name, value].map((col, i) => {
                const fid = n || i ? `${id}-${n}-${i}` : id;
                return (
                  <label key={col} className="setting-c grid min-w-0 gap-inline" htmlFor={fid}>
                    <Hint as="span">{col}</Hint>
                    <Input id={fid} className="mono font-code text-code" aria-label={`${col}, line ${n + 1}`} disabled={off}
                      autoFocus={i === 0 && focus === r.n} value={i ? r.x : r.k} {...CHANGES}
                      onChange={(e) => send(lines.map((y) => (y.n === r.n ? { ...y, [i ? "x" : "k"]: e.target.value } : y)))} />
                  </label>
                );
              })}
            </div>
            <button type="button" className="x shrink-0 cursor-pointer border-0 bg-transparent p-control-y leading-none text-muted hovered:text-danger disabled:cursor-not-allowed disabled:text-disabled-text"
              aria-label={`Take ${r.k || `line ${n + 1}`} off`} disabled={off} {...CHANGES}
              onClick={() => send(lines.filter((y) => y.n !== r.n))}>×</button>
          </div>
        ))}
      </div>
      {twice ? <Status tone="bad" data-setting-twice="">{`Two lines name ${twice}: a name is said once. Change one, or take one off.`}</Status> : null}
      <Row>
        <Button disabled={off} data-setting-add="" {...CHANGES} onClick={() => {
          const n = count.current++;                      // a new line writes nothing until named
          setFocus(n);
          setLines([...lines, { k: "", x: "", was: null, n }]);
        }}>{`Add ${lowerFirst(name)}`}</Button>
      </Row>
    </div>
  );
}

// --- when / then / why rows, read-only (flows.js `ownTable`; flowrules.js the refused rows and a trigger's rows) -------
/** A fact a row's `when` names, a `not` one dashed in the danger colour. */
export function Fact({ term, title }: { term: string; title?: string }) {
  const not = String(term).startsWith("not ");
  return <span title={title} className={cn("fact mb-inline mr-inline inline-block rounded-button border border-solid border-border bg-page px-gap font-code text-code", not && "not border-dashed text-danger")}>{term}</span>;
}
/** What a row decides. */
export function Verdict({ then, title }: { then: string; title?: string }) {
  return <span className="verdict inline-block rounded-control bg-accent px-gap font-code text-code text-on-accent" title={title}>{then}</span>;
}

export type RuleRow = {
  when: readonly string[]; then: string; why: React.ReactNode;
  /** a must-have: why it is locked (its badge's title), or true for Mandately's own rule */
  locked?: string | boolean | null;
  /** under its why: where it comes from (ValueFrom) or the rule it is (RuleRef) */
  under?: React.ReactNode;
  hooks?: { [k: `data-${string}`]: string | undefined };
};
export const OWN_LOCK = "Mandately's own rule: no file changes it.";

/** Rows of when / then / why that the page shows and nobody changes here: Otherwise for a row with no fact, a locked row
 *  with its Must-have badge. `numbered` puts each row's place first; `locks` the badge's column last. */
// On a phone, `stack` draws each row as its facts and its verdict on one line and its why under them, as tall as its
// text (flowrules.css: three columns left the why a word a line, a row 200 px tall at 400 px).
const STACK_ROWS = "max-wide:[&_thead]:hidden max-wide:[&_tr]:grid max-wide:[&_tr]:gap-x-gap "
  + "max-wide:[&_tr]:px-control-x max-wide:[&_tr]:py-gap max-wide:[&_tr]:border-0 max-wide:[&_tr]:border-b max-wide:[&_tr]:border-solid "
  + "max-wide:[&_tr]:border-border max-wide:[&_tr:last-child]:border-b-0 max-wide:[&_td]:block max-wide:[&_td]:p-0 max-wide:[&_td]:border-b-0 ";
const STACKED = STACK_ROWS + "max-wide:[&_tr]:grid-cols-[minmax(0,1fr)_auto] max-wide:[&_td:nth-child(3)]:col-span-full";
// A rule table's field on a phone: each row its place, then its facts, verdict, why and controls under each other, as
// tall as its text (STK-4144: as five columns the table scrolled, and its why, out of sight, made each row tall).
const RULES_STACKED = STACK_ROWS + "max-wide:[&_tr]:grid-cols-[auto_minmax(0,1fr)] max-wide:[&_tr]:gap-y-inline "
  + "max-wide:[&_td:nth-child(n+3)]:col-start-2";

export function RulesTable({ rows, caption, head, numbered = false, locks = true, stack = false, className, ...rest }: {
  rows: readonly RuleRow[]; caption: string; head?: readonly string[]; numbered?: boolean; locks?: boolean;
  /** on a phone, each row stacked: its facts and verdict, then its why (for a table with no # and no lock column) */
  stack?: boolean; className?: string;
} & { [k: `data-${string}`]: string | undefined }) {
  const cols = head || ["When", "Then", "Why"];
  return (
    <Table className={cn("rtable", stack && STACKED, className)} caption={caption} head={[...(numbered ? ["#"] : []), ...cols, ...(locks ? [""] : [])]} {...rest}>
      {rows.map((r, i) => (
        <tr key={i} className={cn(r.locked && "locked bg-page")} {...r.hooks}>
          {numbered ? <td className="muted mono font-code text-code text-muted">{i + 1}</td> : null}
          <td>{r.when.length ? r.when.map((t) => <Fact key={t} term={t} />) : <strong>Otherwise</strong>}</td>
          <td><Verdict then={r.then} /></td>
          <td className="muted text-muted"><div className="grid gap-inline">{typeof r.why === "string" ? <span>{r.why}</span> : r.why}{r.under}</div></td>
          {locks ? <td className="acts whitespace-nowrap">{r.locked ? <Badge data-must-have="" title={r.locked === true ? OWN_LOCK : r.locked}>Must-have</Badge> : null}</td> : null}
        </tr>
      ))}
    </Table>
  );
}

// --- a table of when / then / why rows as one setting's field (STK-4067) ----------------------------------------------
// cli/admin.py `_rules` says what the table takes: its facts with their titles, the terms over an issue's metadata where
// it reads them, its verdicts, whether its last row catches all, and its must-have rows' terms with why (`locks`). A
// must-have is locked, with why. Any other row moves past rows that are not must-haves, changes in place and goes; a new
// row goes directly above the catch-all, below every other must-have. Each change is the whole table, one pull request.
type Rule = { when: string[]; then?: string; why?: string; until?: string } & Record<string, unknown>;
const RULES_HOST = /^(?:not )?(?:holder\.)?metadata\.host_session\b/;
const RULES_ALL = "The last row catches everything: without it the table decides nothing.";
const rulesNot = (t: string) => String(t).startsWith("not ");
const rulesFact = (t: string) => (rulesNot(t) ? String(t).slice(4) : String(t)).trim();
// A must-have names a locked fact (not `not` it), or a term as the locks write it (Loops' `writes`: `not declared`), on a
// row with the locks' verdict where they name one.
function rulesLock(c: Control, r: Rule): string | null {
  const when = (r && r.when) || [];
  if (!when.length) return c.catch_all ? RULES_ALL : null;
  if (c.lock_then && r.then !== c.lock_then) return null;
  const locks = c.locks || {};
  const of = (t: string) => locks[String(t).trim()] ?? (rulesNot(t) ? undefined : locks[rulesFact(t)]);
  const held = when.find((t) => of(t) !== undefined);
  return held === undefined ? null : of(held)!;
}
function rulesNewAt(c: Control, rows: Rule[]): number {
  const last = rows[rows.length - 1];
  return c.catch_all && last && !(last.when || []).length ? rows.length - 1 : rows.length;
}

function RulesField({ c, v, on, id, label, off }: InputProps) {
  const rows: Rule[] = (Array.isArray(v) ? v : []).filter(isObj).map((r) => ({ ...r, when: [...((r.when as string[]) || [])] }));
  const [ed, setEd] = React.useState<{ at: number | null; row: Rule; problem: string } | null>(null);
  const [term, setTerm] = React.useState("");
  const facts = c.facts || [], verdicts = c.verdicts || [];
  const factTitle = Object.fromEntries(facts), verdictTitle = Object.fromEntries(verdicts);
  const set = (next: Rule[]) => { setEd(null); on(next.map((r) => ({ ...r, when: [...r.when] }))); };
  const move = (i: number, by: number) => { const next = [...rows]; const [x] = next.splice(i, 1); next.splice(i + by, 0, x); set(next); };
  const canMove = (i: number, by: number) => i + by >= 0 && i + by < rows.length && !rulesLock(c, rows[i]) && !rulesLock(c, rows[i + by]);
  const x = "x cursor-pointer border-0 bg-transparent px-inline leading-none text-muted hovered:text-text disabled:cursor-not-allowed disabled:text-disabled-text";
  const edit = (next: Partial<NonNullable<typeof ed>>) => setEd((e) => (e ? { ...e, ...next } : e));
  const editor = () => {
    const r = ed!.row;
    const mine = (f: string) => (r.when.includes(f) ? "yes" : r.when.includes(`not ${f}`) ? "not" : "");
    const terms = r.when.filter((t) => !facts.some(([f]) => f === rulesFact(t)));
    const row = (next: Partial<Rule>) => edit({ row: { ...r, ...next } });
    const addTerm = () => {
      const t = term.trim();
      if (!t) return;
      if (!new RegExp(c.terms || "").test(t)) { edit({ problem: `${t} is no term this table reads: metadata.<key>, mark.<name> or title, then is, in or starts.` }); return; }
      setTerm("");
      edit({ problem: "", row: { ...r, when: r.when.includes(t) ? r.when : [...r.when, t] } });
    };
    const done = () => {
      if (!String(r.why || "").trim()) { edit({ problem: "Say why, in one sentence." }); return; }
      if (!r.when.length) { edit({ problem: c.catch_all ? "Name at least one fact: the table has its Otherwise already." : "Name at least one term." }); return; }
      const made = { ...r, why: String(r.why).trim() }, next = [...rows];
      if (ed!.at === null) next.splice(rulesNewAt(c, rows), 0, made); else next[ed!.at] = made;
      set(next);
    };
    return (
      <div className="rules-ed s-card grid min-w-0 gap-gap rounded-card border border-solid border-border bg-card p-card" role="group"
        aria-label={ed!.at === null ? "New row" : `Row ${ed!.at + 1}`} data-rules-edit={ed!.at === null ? "new" : String(ed!.at)}>
        <Label>{ed!.at === null ? "New row" : `Row ${ed!.at + 1} · ${c.rule}[${ed!.at}]`}</Label>
        <Hint>The row holds when every fact it names holds, and each fact marked Not does not.</Hint>
        {facts.length ? (
          <div className="facts grid gap-inline">
            {facts.map(([f, title]) => (
              <div key={f} className="fact-row flex flex-wrap items-center justify-between gap-gap" data-fact={f}>
                <span><span className="mono font-code text-code">{f}</span><Hint as="span">{` ${title}`}</Hint></span>
                <Segmented label={f} className="fseg" value={mine(f)} options={[["", "Off"], ["yes", "Yes"], ["not", "Not"]]}
                  onPick={(y) => row({ when: [...r.when.filter((t) => rulesFact(t) !== f), ...(y ? [y === "not" ? `not ${f}` : f] : [])] })} />
              </div>
            ))}
          </div>
        ) : null}
        {c.terms ? (
          <div className="d-field grid min-w-0 gap-inline">
            <span className="d-label text-small font-medium">Terms over the issue's metadata</span>
            {terms.length ? (
              <div className="chips flex min-w-0 flex-wrap gap-inline">
                {terms.map((t) => <Chip key={t} onRemove={() => row({ when: r.when.filter((y) => y !== t) })} removeLabel={`Take ${t} off`}>{t}</Chip>)}
              </div>
            ) : null}
            <Row className="flex-nowrap">
              <Input className="mono font-code text-code" aria-label="A term over the issue's metadata" placeholder="such as metadata.kind is defect"
                value={term} onChange={(e) => setTerm(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addTerm(); } }} />
              <Button onClick={addTerm}>Add the term</Button>
            </Row>
          </div>
        ) : null}
        <label className="d-field grid min-w-0 gap-inline">
          <span className="d-label text-small font-medium">Then</span>
          {verdicts.length
            ? <NativeSelect aria-label="Then" value={r.then || ""} options={verdicts.map(([y, t]) => [y, t === y ? y : `${y}: ${t}`] as const)} onChange={(e) => row({ then: e.target.value })} />
            : <Input className="mono font-code text-code" aria-label="Then" placeholder={c.then_says} value={r.then || ""} onChange={(e) => row({ then: e.target.value.trim() })} />}
        </label>
        <label className="d-field grid min-w-0 gap-inline">
          <span className="d-label text-small font-medium">Why</span>
          <Input aria-label="Why" placeholder="One sentence the ledger keeps" value={r.why || ""} onChange={(e) => row({ why: e.target.value })} />
        </label>
        {ed!.problem ? <Status tone="bad" data-rules-problem="">{ed!.problem}</Status> : null}
        <Row>
          <Button tone="primary" data-rules-done="" disabled={off} onClick={done} {...CHANGES}>{ed!.at === null ? "Add the row" : "Change the row"}</Button>
          <Button tone="ghost" onClick={() => setEd(null)}>Cancel</Button>
        </Row>
      </div>
    );
  };
  return (
    <div className="rules-f grid min-w-0 gap-gap" data-rules={c.rule} id={id}>
      <Table className={cn("rtable wide:[&_table]:min-w-reading", RULES_STACKED)} caption={label} head={["#", "When", "Then", "Why", ""]}>
        {rows.length ? rows.map((r, i) => {
          const lock = rulesLock(c, r), host = (r.when || []).some((t) => RULES_HOST.test(t));
          return (
            <tr key={i} className={cn(lock && "locked bg-page")} data-row={String(i)} data-host-session={host ? "" : undefined}>
              <td className="muted mono font-code text-code text-muted">{i + 1}</td>
              <td>{(r.when || []).length ? r.when.map((t) => <Fact key={t} term={t} title={factTitle[rulesFact(t)] || undefined} />) : <strong>Otherwise</strong>}</td>
              <td><Verdict then={String(r.then)} title={verdictTitle[r.then || ""] || undefined} /></td>
              <td className="muted text-muted">
                <span>{r.why || ""}</span>
                {lock && c.lock_says ? <Hint as="span" className="block" data-must-why="">{lock}</Hint> : null}
                {r.until ? <span className="hint text-small" data-until="">{` Until ${r.until}`}</span> : null}
                {host ? <Badge data-host-badge="" title="It reads metadata.host_session: work a person's session takes (STK-3014)." className="ml-inline">Host-session work</Badge> : null}
                <RuleRef className="mt-inline block" rule={{ file: String(c.rule).split(" ")[0], key: `${String(c.rule).split(" ").slice(1).join(" ")}[${i}]` }} />
              </td>
              <td className="acts whitespace-nowrap">
                {lock ? <Badge data-must-have="" title={c.lock_says ? undefined : lock}>Must-have</Badge> : off ? null : (
                  <>
                    <button type="button" className={x} aria-label={`Move up: ${r.why}`} disabled={!canMove(i, -1)} onClick={() => move(i, -1)} {...CHANGES}>↑</button>
                    <button type="button" className={x} aria-label={`Move down: ${r.why}`} disabled={!canMove(i, 1)} onClick={() => move(i, 1)} {...CHANGES}>↓</button>
                    <button type="button" className={linkLook("text-small font-medium")} aria-label={`Change: ${r.why}`} {...CHANGES}
                      onClick={() => setEd({ at: i, row: { ...r, when: [...r.when] }, problem: "" })}>Change</button>
                    <button type="button" className={x} aria-label={`Remove: ${r.why}`} {...CHANGES} onClick={() => set(rows.filter((_, j) => j !== i))}>×</button>
                  </>
                )}
              </td>
            </tr>
          );
        }) : <tr><td colSpan={5} className="muted text-muted">No rows yet.</td></tr>}
      </Table>
      {ed ? editor() : off ? null : (
        <Row>
          <Button data-rules-add="" {...CHANGES} onClick={() => setEd({ at: null, row: { when: [], then: (verdicts[0] || [""])[0], why: "" }, problem: "" })}>+ Add a row</Button>
          <Hint as="span">{c.catch_all ? "A new row goes just above Otherwise, below every other must-have. The first row that matches decides." : "A new row goes at the end. The first row that matches decides."}</Hint>
        </Row>
      )}
    </div>
  );
}
