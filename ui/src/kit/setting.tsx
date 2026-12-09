// The setting pattern (UI21, UI30, UI35; STK-4063 to STK-4068; today's shell.js `setting`, `drawSetting`,
// `settingTail`, `settingNew`): any key a rules file's schema names, drawn from the stack's answer (GET /api/where,
// cli/admin.py `where`: its title and help, its field by the schema's type, its value and where that comes from), then
// a change: the line it makes in the file as it is on main (POST /api/setting), with what it changes in words and what
// the check says, opened as a pull request of that one file, or Discard. Today's hooks and words are kept.
import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useRights } from "@/lib/rights";
import { orList } from "@/lib/words";
import { lowerFirst, settingChange, settingLayerValue, settingNotSet, settingOwnProblem, settingRowKey, settingRowName, type Column } from "@/lib/setting-words";
import { Button, Input } from "./controls";
import { FileLink } from "./link";
import { MayNot } from "./people";
import { Diff, Hint, Row, Said, Skeleton, Status } from "./parts";
import { FilePr, type Entry, type Opened } from "./pull-request";
import { SettingInput } from "./setting-fields";
import { toasts } from "./overlays";

export type Layer = { layer: string; file: string | null; key: string; set: boolean; value: unknown; counts: boolean };
/** The field a key draws (cli/admin.py `control`), its kind and what that kind takes. */
export type Control = {
  kind: "pick" | "date" | "text" | "switch" | "integer" | "number" | "chips" | "rows" | "row" | "pairs" | "paths" | "rules" | "order" | string;
  options?: string[] | null; none?: string; help?: string; pattern?: string | null; min?: number | null; max?: number | null;
  typed?: boolean; wraps?: boolean; columns?: Column[]; row?: string; short?: string; text_is?: string; name?: string;
  value?: string; repos?: string[]; rule?: string; facts?: [string, string][]; terms?: string | null;
  verdicts?: [string, string][]; then_says?: string; catch_all?: boolean; locks?: Record<string, string>;
  /** a rule table's locks hold only on a row with this verdict (Loops' `writes`: a must-have skips) */
  lock_then?: string;
  /** a locked row says why once, under its why, beside a plain Must-have badge (Loops' `writes`, STK-4156) */
  lock_says?: boolean;
  default?: { value?: unknown; says?: string; file: string; key: string } | null;
};
/** `unset`: what the key unset means, its schema's `x-unset`; `own_default.value`: the value Mandately's own default
 *  gives, where it is a constant of its file (cli/page.py `own_default`). */
export type Where = {
  file: string; key: string[]; at: string; title: string; help: string; unset?: string | null; control: Control | null;
  value: unknown; counts: string | null; own_default: { file: string; key: string; value?: unknown } | null;
  layers: Layer[]; docs: string | null; hash: string; in_folder: boolean;
};
/** One change a setting asks for, where a value changes several lines at once. */
export type Op = { op: string; key: string[]; value?: unknown } & Record<string, unknown>;

/** Why the field is off: no field fits the value, no stack answers, the person lacks the right (the screen says why
 *  once), or the screen holds it shut until Edit rules. */
export type Off = null | "no-field" | "no-stack" | "no-right" | { shut: string };

export const SETTING_NO_STACK = "Read-only here: a setting changes by a pull request your stack opens, and no stack answers.";
const SET_WAIT = 250;                                         // ms after the last key before the stack is asked for the line
const SET_NAME: Control = { kind: "text", pattern: "^[A-Za-z_][A-Za-z0-9_-]*$", min: 1, max: null };   // a state's name
// a value no field fits, read only: it wraps inside its box, a long path or list at 400 px included (STK-4156)
const VALUE = "mono m-0 min-w-0 max-w-full font-code text-code [overflow-wrap:anywhere]";

/** Each layer that holds the file, the farthest first, its value or "no value" where it holds the file but not the key,
 *  and the one whose value counts (UI30). The company layer is a line only where it holds a value. */
export function SettingLayers({ w }: { w: Where }) {
  return (
    <ul className="hint setting-layers m-0 grid list-none gap-px p-0 text-small text-muted [overflow-wrap:anywhere]" data-setting-layers=""
      aria-label="Where this value comes from">
      {w.own_default ? (
        <li data-layer-of="own" data-counts={w.counts ? undefined : ""} className={cn(!w.counts && "text-text")}>
          Mandately's own default · {w.own_default.file} · {w.own_default.key}{w.counts ? "" : " · this one counts"}
        </li>
      ) : null}
      {w.layers.filter((l) => l.layer !== "company" || l.set).map((l, i) => (
        <li key={i} data-layer-of={l.layer} data-counts={l.counts ? "" : undefined} className={cn(l.counts && "text-text")}>
          {`${l.layer === "default pack" ? "the default pack" : l.layer}${l.file ? ` · ${l.file}` : ""} · ${l.set ? settingLayerValue(w, l.value) : "no value"}${l.counts ? " · this one counts" : ""}`}
        </li>
      ))}
    </ul>
  );
}

/** The company layer while it is empty (UI30), said once by a screen that draws settings, never on each field. */
export function SettingCompany() {
  return <Hint data-setting-company="">The company layer above your team's is empty until a second team joins, so no setting below shows it.</Hint>;
}

// --- the change half --------------------------------------------------------------------------------------------------
type Line = { lines: string[]; ok: boolean; problem: string | null; missing: string | null; entry: Entry; changed: boolean };
type Asked = { kind: "none" } | { kind: "refused"; text: string } | { kind: "line"; r: Line; said: string | null; own: boolean; named: string }
  | { kind: "opened"; pr: Opened; said: string | null; own: boolean; named: string };
export type SettingAsk = { ops: Op[] } | { key: string[]; value: unknown } | { body: string };

/** The change half of a setting, for a field or a screen's own control (a right's switch on People, Add a person):
 *  `ask(body, said, own, named)` asks the stack for the lines `body` makes in `file` as the page read it (`hash`), then
 *  the view shows them with what they change in words, what the check says, Open as a pull request and Discard. `at`
 *  names the key in the pull request's title ("<file> <at>"), or `named` for one change; `own` says `said` is the
 *  screen's own words, which the opened line repeats. */
export function useSettingChange({ file, hash, at }: { file: string; hash: string; at: string }) {
  const [asked, setAsked] = React.useState<Asked>({ kind: "none" });
  const seq = React.useRef(0);
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  React.useEffect(() => () => clearTimeout(timer.current), []);
  const clear = React.useCallback(() => { clearTimeout(timer.current); seq.current++; setAsked({ kind: "none" }); }, []);
  const refuse = React.useCallback((text: string) => { clearTimeout(timer.current); seq.current++; setAsked({ kind: "refused", text }); }, []);
  const ask = React.useCallback((body: SettingAsk, said: string | null, own = false, named = at) => {
    clearTimeout(timer.current);
    const mine = ++seq.current;
    timer.current = setTimeout(async () => {
      let r: Line;
      try { r = await api<Line>("/api/setting", { file, hash, ...body }); } catch (e) {
        if (mine === seq.current) setAsked({ kind: "refused", text: (e as Error).message });
        return;
      }
      if (mine !== seq.current) return;
      setAsked(r.changed ? { kind: "line", r, said, own, named } : { kind: "none" });
    }, SET_WAIT);
  }, [file, hash, at]);
  return { asked, ask, clear, refuse, opened: (pr: Opened) => setAsked((a) => (a.kind === "line" ? { ...a, kind: "opened", pr } : a)) };
}

/** What a setting's change shows under it (`data-setting-change`): the line, its words, the check, then Open as a pull
 *  request and Discard; once opened, what opened. `bare`: a refusal that opens with this setting's own file and key says
 *  the rest. */
export function SettingChange({ change, file, onDiscard, onOpened, bare }: {
  change: ReturnType<typeof useSettingChange>; file: string; onDiscard: () => void; onOpened?: (pr: Opened) => void; bare?: boolean;
}) {
  const a = change.asked;
  const discard = <Button tone="ghost" data-setting-discard="" onClick={() => { change.clear(); onDiscard(); }}>Discard</Button>;
  return (
    <div className="setting-t grid min-w-0 gap-gap empty:hidden" data-setting-change="">
      {a.kind === "refused" ? <><Status tone="bad" data-setting-refused=""><Said text={a.text} /></Status>{discard}</> : null}
      {a.kind === "line" ? (
        <>
          {a.r.missing ? <p className="note m-0 text-muted" data-setting-missing=""><Said text={a.r.missing} /></p> : null}
          <Diff lines={a.r.lines} wrap />
          {a.said ? <p className="setting-says m-0" data-setting-says="">{a.said}</p> : null}
          {a.r.ok ? null : <Status tone="bad" data-setting-problem=""><Said text={`The check refuses it: ${bare ? settingOwnProblem(file, a.named, String(a.r.problem)) : a.r.problem}`} /></Status>}
          <Row>
            <FilePr entry={() => a.r.entry} what={`${file} ${a.named}`} from="setting" notes={[a.said]} ready={a.r.ok}
              empty="Change the value until the check passes." hooks={{ "data-setting-open": "" }}
              done={(pr) => {
                change.opened(pr);
                toasts.add({ title: `Opened ${pr.pull_request || "the pull request"}`, description: a.said || undefined });
                onOpened?.(pr);
              }} />
            {discard}
          </Row>
        </>
      ) : null}
      {a.kind === "opened" ? <SettingOpened file={file} at={a.named} pr={a.pr} said={a.own ? a.said : null} change={a.said || ""} /> : null}
    </div>
  );
}

/** The pull request a setting opened: the change in words first, then its file and key, and when the new value counts. */
export function SettingOpened({ file, at, pr, said, change }: { file: string; at: string; pr: Opened; said: string | null; change: string }) {
  const ref = pr.pull_request || "the pull request";
  return (
    <div className="posted grid gap-inline text-accent" role="status" data-pr-opened={pr.pull_request || ""}>
      <p className="m-0" data-setting-opened="">{said ? `Opened ${ref}: ${lowerFirst(said)}` : `Opened ${ref}. ${change}`}</p>
      <Hint className="mono font-code text-code">{`${file} · ${at}`}</Hint>
      <p className="m-0">
        {pr.held ? "The new value counts once the owner's go merges the pull request. " : "The new value counts once the pull request merges. "}
        {pr.url ? <a href={pr.url} target="_blank" rel="noopener noreferrer">Open the pull request</a> : null}
      </p>
    </div>
  );
}

// --- a setting ------------------------------------------------------------------------------------------------------
// A change a screen keeps across its own redraws (`keep`, its place on the screen): the value typed, while the file is
// the one it was typed against. A read the stack pushes leaves a mounted field as it is.
const KEPT = new Map<string, { hash: string; now: unknown }>();
/** Drop the changes kept for the settings whose `keep` starts with `prefix` (Loops' Turn it off replaces any change
 *  waiting in the loop's own fields); whether one was waiting. */
export function dropKept(prefix: string): boolean {
  let pending = false;
  for (const k of [...KEPT.keys()]) if (k.startsWith(prefix)) { KEPT.delete(k); pending = true; }
  return pending;
}

export type SettingProps = {
  file: string;
  /** the key's path, a list of names or a text with dots */
  at: string | string[];
  /** what a change does in the screen's own words, and `says(null)` what unset means; null for no words of its own */
  says?: ((v: unknown) => string | null) | null;
  /** a value that changes several lines at once: its list of changes to the same file */
  ops?: ((v: unknown, key: string[]) => Op[]) | null;
  title?: string;
  /** the stack's answer, for a screen that read it already (`useWheres`, one read per file); null while that read is
   *  out, so the setting asks nothing of its own */
  where?: Where | null;
  /** that read's refusal */
  error?: string | null;
  /** the file's version as the screen's read saw it: a setting that reads its own answer asks again once it moves, so a
   *  change never goes against a file that has merged past it (flowrules.js `frSet` `seen`) */
  version?: string | null;
  keep?: string;
  /** the values a picker offers where the schema leaves a text open: a list for the field, {column: [...]} for a row's */
  choices?: string[] | Record<string, string[]> | null;
  /** the screen said once why a person with no right changes nothing (`readOnlySays`): the field says no more */
  whySaid?: boolean;
  /** a picker's empty choice in the screen's words (a change's state: taking the key out) */
  none?: string;
  /** opens the field with this value as its change */
  start?: unknown;
  discarded?: () => void;
  opened?: (pr: Opened) => void;
  /** draws a mapping's entry by its name, so a change renames it */
  name?: boolean;
  /** why an emptied field asks nothing (a state needs a name) */
  required?: string;
  bare?: boolean;
  /** the screen shows it read-only until the person opens it for a change (Edit rules) */
  shut?: string | null;
  /** the values whose word, a state or a holder may take, where the schema leaves a text open: the field is a pick of
   *  them, the value the file holds among them (today's flows.js `flSet`) */
  pick?: readonly string[] | null;
  /** a list where one value or a list of them is written (a mark's values): drawn as chips, one value as a list of one */
  chips?: boolean;
  /** the stack's answer as the screen draws it, given or read (Record leaves a key's `made` column to Files) */
  shape?: (w: Where) => Where;
};

/** Who may change settings, in the setting's own words (shell.js `settingWho`). */
const settingWho = (names: string[]) => (names.length ? `Only ${orList(names)} can change settings.`
  : "Nobody can change settings yet: people.yml names nobody.");

const listed = (x: unknown) => (x === null || x === undefined || Array.isArray(x) ? x : [x]);
/** The stack's answer with the field a screen draws it as: by its name, a pick of given values, or chips. */
function shaped(w: Where, p: SettingProps): Where {
  if (p.name) return { ...w, control: w.control && SET_NAME, value: w.key[w.key.length - 1], help: "" };
  if (p.pick) return { ...w, control: { kind: "pick", options: [...new Set([...p.pick, ...(w.value === null || w.value === undefined ? [] : [String(w.value)])])] } };
  if (p.chips) return { ...w, control: { kind: "chips", options: null, pattern: null }, value: listed(w.value), layers: w.layers.map((l) => ({ ...l, value: listed(l.value) })) };
  return p.shape ? p.shape(w) : w;
}

/** Several settings of one file in one read (GET /api/where?file=&keys=, today's company.js `readWhere`), as a screen
 *  with many fields reads them: `of(key)` is each one's answer to pass as `where`, null while the read is out. */
export function useWheres(file: string, keys: readonly (readonly string[])[], enabled = true) {
  const q = JSON.stringify(keys);
  const read = useQuery<{ where: Where[] }, Error>({
    queryKey: ["/api/where", { file, keys: q }],
    queryFn: () => api<{ where: Where[] }>(`/api/where?file=${encodeURIComponent(file)}&keys=${encodeURIComponent(q)}`),
    enabled: enabled && keys.length > 0,
  });
  const by = new Map((read.data?.where || []).map((w) => [JSON.stringify(w.key), w]));
  return { of: (key: readonly string[]) => by.get(JSON.stringify(key)) ?? null, error: read.isError ? read.error.message : null };
}

/** One setting: read from the stack unless given, then its field and its change. */
export function Setting(p: SettingProps) {
  const key = Array.isArray(p.at) ? p.at : String(p.at);
  const q = Array.isArray(key) ? JSON.stringify(key) : key;
  const read = useQuery<Where, Error>({
    queryKey: ["/api/where", { file: p.file, key: q, version: p.version ?? null }],
    queryFn: () => api<Where>(`/api/where?file=${encodeURIComponent(p.file)}&key=${encodeURIComponent(q)}`),
    enabled: p.where === undefined,
  });
  const at = Array.isArray(p.at) ? p.at.join(".") : String(p.at);
  const box = (kids: React.ReactNode) => <div className="setting grid min-w-0 gap-gap" data-setting={`${p.file} ${at}`}>{kids}</div>;
  const w = p.where || read.data;
  if (!w) {
    const refused = p.error || (read.isError ? read.error.message : null);
    if (refused) return box(<Status tone="bad" data-setting-refused=""><Said text={refused} /></Status>);
    return box(<><Skeleton lines={2} /><Hint data-setting-reading="">Reading this setting…</Hint></>);
  }
  return box(<SettingWith key={w.hash} {...p} w={shaped(w, p)} />);
}

function withChoices(c: Control | null, choices: SettingProps["choices"]): Control | null {
  if (!c || !choices) return c;
  const by: Record<string, string[]> = Array.isArray(choices) ? { "": choices } : choices;
  const given = (col: Control, key: string): Control => {
    const o = by[key];
    if (!o) return col;
    if (col.kind === "text") return { ...col, kind: "pick", options: o };
    return col.kind === "chips" ? { ...col, options: o } : col;
  };
  if (c.kind === "row" || c.kind === "rows") return { ...c, columns: (c.columns || []).map((col) => given(col as Control, col.key) as Column) };
  return given(c, "");
}

function SettingWith({ w, says, ops, title, keep, choices, whySaid, none, start, discarded, opened, required, bare, shut }:
  SettingProps & { w: Where }) {
  const rights = useRights();
  const off: Off = !w.control ? "no-field" : !rights.team ? "no-stack" : !rights.may(null) ? "no-right" : shut ? { shut } : null;
  const chosen = withChoices(w.control, choices);
  const given = chosen && chosen.kind !== "row" && chosen.kind !== "rows" && !chosen.help ? { ...chosen, help: w.help } : chosen;
  const control = none && given && given.kind === "pick" ? { ...given, none } : given;
  const kept = keep && KEPT.get(keep)?.hash === w.hash ? KEPT.get(keep) : undefined;
  const [now, setNow] = React.useState<unknown>(() => (kept ? kept.now : start !== undefined && !off ? start : w.value));
  const [gen, setGen] = React.useState(0);           // Discard draws the field afresh, its value back
  const field = React.useRef<HTMLDivElement>(null);
  const change = useSettingChange({ file: w.file, hash: w.hash, at: w.at });
  const words = (v: unknown) => (says ? says(v) ?? settingChange(w, v) : settingChange(w, v));
  const ask = (v: unknown) => {
    if (JSON.stringify(v ?? null) === JSON.stringify(w.value ?? null)) { if (keep) KEPT.delete(keep); return change.clear(); }
    if (required && (v === null || v === undefined)) return change.refuse(required);
    if (keep) KEPT.set(keep, { hash: w.hash, now: v });
    return change.ask(ops ? { ops: ops(v, w.key) } : { key: w.key, value: v }, words(v), !!says);
  };
  const take = (v: unknown) => { setNow(v); ask(v); };
  React.useEffect(() => { if (kept || (start !== undefined && !off)) ask(now); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  React.useEffect(() => { if (gen) field.current?.querySelector<HTMLElement>("input, select, textarea, button")?.focus(); }, [gen]);
  const row = control?.kind === "row" && w.value !== null && w.value !== undefined;    // a row the file holds
  const gone = row && now === null;                   // Remove took it out: said, and Discard brings it back
  const id = `set-${React.useId().replace(/[^A-Za-z0-9_-]+/g, "-")}`;
  const label = title || w.title;
  const isOff = off !== null;
  return (
    <>
      <label className="setting-f grid gap-inline font-medium" htmlFor={id}><span className="strong font-semibold">{label}</span></label>
      {w.help ? <Hint data-setting-help="">{w.help}</Hint> : null}
      <div ref={field} className="setting-in flex min-w-0 flex-wrap items-start gap-gap">
        {control ? (gone
          ? <Hint data-setting-gone="">{`${w.title} ${settingRowKey(w)} is taken out of ${w.file}.`}</Hint>
          : <div className="min-w-0 grow"><SettingInput key={gen} c={control} v={now} on={take} id={id} label={label} off={isOff} /></div>)
          : w.value !== null && w.value !== undefined ? <p className={VALUE} data-setting-value="">{settingLayerValue(w, w.value)}</p> : null}
        {row && !gone ? <Button tone="ghost" data-setting-remove="" data-starts-change="" disabled={isOff} onClick={() => take(null)}>{`Remove ${settingRowName(w)}`}</Button> : null}
      </div>
      {!w.counts && !w.own_default ? <Hint data-setting-unset="">{settingNotSet(w, says ? says(null) : null)}</Hint> : null}
      {w.counts === "default pack" && w.in_folder ? (
        <Hint data-setting-pack="">Your file leaves this out, so the default pack's value counts. A change writes it into your file.</Hint>
      ) : null}
      <SettingLayers w={w} />
      <Hint className="setting-l">
        {w.docs ? <><a href={w.docs} target="_blank" rel="noopener noreferrer" data-setting-docs="">{`Read about ${w.file}`}</a>{" · "}</> : null}
        <FileLink path={w.file} docs={false} data-setting-file="">{`${w.file} in Files`}</FileLink>
      </Hint>
      {off === "no-field" ? <Hint data-setting-off="no-field">No field fits this value yet: change it in Files.</Hint>
        : off === "no-stack" ? <Hint data-setting-off="no-stack">{SETTING_NO_STACK}</Hint>
        : off && typeof off === "object" ? <Hint data-setting-off="shut">{off.shut}</Hint>
        // the screen said why once (`ReadOnlySays`): the field is off, and says no more
        : off === "no-right" && !whySaid ? <div data-setting-off="no-right"><MayNot label="Change it" right={null} says={settingWho} /></div>
        : null}
      <SettingChange change={change} file={w.file} bare={bare}
        onDiscard={() => { setNow(w.value); if (keep) KEPT.delete(keep); setGen((g) => g + 1); discarded?.(); }}
        onOpened={(pr) => { if (keep) KEPT.delete(keep); opened?.(pr); }} />
    </>
  );
}

/** A row of a table its file does not hold yet (an alias, a label, a level): its name first, then the setting for it.
 *  `label` names the button ("Add an alias"), `titled(name)` the setting's title as its siblings' are. */
export function SettingNew({ file, at, label, placeholder = "", titled, ...rest }: Omit<SettingProps, "at" | "title"> & {
  at: string | string[]; label: string; placeholder?: string; titled?: (name: string) => string;
}) {
  const key = Array.isArray(at) ? at : String(at).split(".");
  const rights = useRights();
  const [name, setName] = React.useState("");
  const [made, setMade] = React.useState<string | null>(null);
  const off = !rights.team || !rights.may(null);
  return (
    <div className="setting-new grid min-w-0 gap-gap" data-setting-new={`${file} ${key.join(".")}`}>
      {made ? <Setting file={file} at={[...key, made]} {...rest} {...(titled ? { title: titled(made) } : {})} /> : (
        <Row>
          <Input className="mono font-code text-code" placeholder={placeholder} aria-label={`${label}: its name`} value={name} disabled={off}
            data-starts-change="" onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (name.trim()) setMade(name.trim()); } }} />
          <Button disabled={off} data-starts-change="" onClick={() => { if (name.trim()) setMade(name.trim()); }}>{label}</Button>
        </Row>
      )}
    </div>
  );
}

/** A setting drawn from an answer the screen holds, its change left to the screen: the field and its states, for the
 *  states page and a screen's own control. */
export function SettingField({ file, at, where, error, value, onChange, off = null, readOnly, problem, whySaid, children }: {
  file: string; at: string; where?: Where | null; error?: string | null; value?: unknown;
  onChange?: (v: unknown) => void; off?: Off; readOnly?: boolean; problem?: React.ReactNode; whySaid?: boolean; children?: React.ReactNode;
}) {
  const id = `set-${React.useId().replace(/[^A-Za-z0-9_-]+/g, "-")}`;
  const box = (kids: React.ReactNode) => <div className="setting grid min-w-0 gap-gap" data-setting={`${file} ${at}`}>{kids}</div>;
  if (error) return box(<Status tone="bad" data-setting-refused="">{error}</Status>);
  if (!where) return box(<><Skeleton lines={2} /><p className="sr-only" data-setting-reading="">Reading this setting…</p></>);
  const w = where;
  const now = value === undefined ? w.value : value;
  const reason = !w.control ? "no-field" : off;
  return box(
    <>
      <label className="setting-f font-medium" htmlFor={id}><span className="strong font-semibold">{w.title}</span></label>
      {w.help ? <Hint data-setting-help="">{w.help}</Hint> : null}
      <div className="setting-in min-w-0" data-read-only={readOnly ? "" : undefined}>
        {w.control ? <SettingInput c={w.control} v={now} on={(v) => onChange?.(v)} id={id} label={w.title} off={reason !== null} readOnly={readOnly} />
          : now !== null && now !== undefined ? <p className={VALUE} data-setting-value="">{settingLayerValue(w, now)}</p> : null}
      </div>
      {problem ? <Status tone="bad">{problem}</Status> : null}
      {!w.counts && !w.own_default ? <Hint data-setting-unset="">{settingNotSet(w)}</Hint> : null}
      <SettingLayers w={w} />
      {reason === "no-field" ? <Hint data-setting-off="no-field">No field fits this value yet: change it in Files.</Hint>
        : reason === "no-stack" ? <Hint data-setting-off="no-stack">{SETTING_NO_STACK}</Hint>
        : reason && typeof reason === "object" ? <Hint data-setting-off="shut">{reason.shut}</Hint>
        : reason === "no-right" && !whySaid ? <div data-setting-off="no-right" /> : null}
      {children}
    </>,
  );
}
