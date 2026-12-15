// Settings · Company (STK-3734; UI30 and UI31, the canvas's AppSettings), on the kit: the company's settings, each
// section its own page at its address (STK-4287's sweep): people and rights, impact classes, the owner's paths and keys,
// prices and budgets, zones, words and connections; the shell's settings menu lists them under Company, and the screen
// keeps no menu of its own (STK-5188). Each field shows its value and where it comes from (UI30: one line, the nearest
// layer that sets it, its file and its key; the whole ladder in the legend), and each row the rule that decides it
// (UI31). Each section reads its own part (STK-5474, cli/company.py `ROUTES`: /api/company for People,
// /api/company-<section> for each other), on your stack as of the time it says, on a laptop from the rules alone; its
// heading, Edit rules and the legend draw at once, its part under its shaped skeleton. Every key of
// people.yml and classes.yml is a setting (one /api/where read per file, `useWheres`), and a right's switch on the
// People table, Add a person and Add a right make their lines through the setting's change half (STK-4064); the paths
// and keys, prices, zones and words are settings in place too (STK-4065), a table's row opening its setting with Change
// and Add a model, a budget, a seat, a zone or a word the same setting on a new key. Each section's Edit rules opens its
// file in Files (`/settings/files/<file>`), the whole file's page: today's editors retire in step 3 (inventory decision
// 4), and nothing in the app opens today's page. Today's admin/company.js is the spec.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { Button, Input, linkLook, Switch } from "@/kit/controls";
import { AppLink, DocsLink, FileLink, useGo } from "@/kit/link";
import { NameFirst } from "@/kit/name-first";
import { Page, type Kept } from "@/kit/page";
import { ReadOnlySays, Who } from "@/kit/people";
import { AsOf, Badge, Breaks, Card, CELL_BREAKS, ClassBadge, Hint, NotRead, Row, RuleRef, Status, Table, TableState,
  type Rule } from "@/kit/parts";
import { Part } from "@/kit/section";
import { FactsSkeleton } from "@/kit/shapes";
import { Setting, SettingChange, SettingNew, useSettingChange, useWheres, type Op, type SettingProps, type Where } from "@/kit/setting";
import { cn } from "@/lib/cn";
import { isObj, type Obj } from "@/lib/obj";
import { pathOf } from "@/lib/paths";
import { useRead } from "@/lib/reads";
import { useRights, useShownSession } from "@/lib/rights";
import { andList, capital, orList, slug } from "@/lib/words";
import { PATHS, type ScreenProps } from "@/shell/screens";

// a setting's row
const FIELD_ROW = "co-field grid gap-inline border-0 border-t border-solid border-border p-card first:border-t-0 wide:p-card-wide";

type Origin = { file: string; key: string; layers: { layer: string; file: string; counts: boolean }[];
  own_default: { layer: string; file: string; key: string } | null };
type Person = { id: string; name?: string | null; owner: boolean; holds: string[]; rule: Rule; signs_in_as: string[] };
type Klass = { key: string; name: string; start: string; merge: string; reach?: string | null; ship: string; consent: string[];
  default?: boolean; from: Origin; rule: Rule };
type Field = Origin & { title: string; value: unknown; help?: string; block: string; block_title: string };
// One read's shape for every section: each section's read holds its own part of it (cli/company.py `part`).
type CompanyRead = Kept & {
  read: boolean; settings: Record<string, Where>;
  files: Record<string, { hash: string }>; edits: Record<string, { keys: string[][]; doc: Obj }>;
  people: { people: Person[]; agents: { id: string; name?: string | null; rule: Rule }[]; rights: { right: string }[];
    from: Record<string, Origin> };
  choices: Record<"right" | "class" | "start" | "merge" | "ship", string[]>;
  classes: Klass[];
  prices: { currency?: string; from: { models: Origin; caps: Origin };
    models: { model: string; input?: number; output?: number; cache_read?: number; cache_write?: number; source?: string; as_of?: string; rule: Rule }[];
    caps: { budget: string; month?: number; task?: number; warn?: number; pot?: boolean; counts?: string; rule: Rule }[];
    seats: { seat: string; list?: number; billed?: number; provider?: string; plan?: string; rule: Rule }[] };
  zones: { from: Origin; zones: { zone: string; label?: string; name?: string; keys: string[]; writes: string[]; push: boolean; rule: Rule }[] };
  words: { from: Origin; words: { word: string; command: string; class?: string; right?: string; holders: string[]; rule: Rule }[] };
  guides: { from: Origin; guides: { name: string; title: string; starter: string[]; rule: Rule }[] };
  fields: Record<string, Field[]>;
};

const LEAD = "Who is accountable, what each class of work needs, and the paths, prices, zones and words your rules keep. Each value says where it comes from.";
const THREE = ["release", "go", "ship"];
// the tables' heads, drawn by the tables and by their skeletons
const CLASS_HEAD = ["Class", "What it covers", "Starts on", "Merges on", "Ships on", "Consent lines", ""];
const MODEL_HEAD = ["Model", "Input", "Output", "Cache read", "Cache write", "Read at", "On"];
const ZONE_HEAD = ["Zone", "Containers", "Credentials", "May write", "May push"];
const isName = (s: string) => { const t = String(s || "").trim(); return !!t && !t.includes("@") && (t.includes(" ") || t !== t.toLowerCase()); };
const k = (file: string, key: readonly string[]) => JSON.stringify([file, ...key]);

/** What the screen holds while the page is open: the rows Change opened, a new row's name by its table, the class open.
 *  Each section is its own address, so its own mount: held here (and People's change in `PEOPLE`), it outlives a move to
 *  another section and back, as one long page kept it. */
type Opened = { open: Set<string>; newRow: Record<string, string>; classOpen: string | null };
let HELD: Opened = { open: new Set(), newRow: {}, classOpen: null };
const Ctx = React.createContext<{ d: CompanyRead; ui: Opened; set: (f: (u: Opened) => Opened) => void; off: boolean } | null>(null);
const useCo = () => React.useContext(Ctx)!;

// --- where a value comes from, as one line ----------------------------------------------------------------------------
// Only the layer that counts, its file, and the key as a link to the file in Files; keys whose values come from the same
// layer and file share one line; a key no layer sets names Mandately's own default, or "not set" where the file must.
function From({ given }: { given: (Origin | { from: Origin; rule?: Rule })[] }) {
  const lines = new Map<string, { c?: Origin["layers"][number]; o: Origin; keys: { from: Origin; rule?: Rule }[] }>();
  for (const r of given.map((x) => ("from" in x ? x : { from: x }))) {
    const o = r.from, c = o.layers.find((l) => l.counts), d = o.own_default;
    const at = c ? `${c.layer} ${c.file}` : `${o.layers.length ? "none" : "no file"} ${o.file}${d ? ` ${d.file} ${d.key}` : ""}`;
    if (!lines.has(at)) lines.set(at, { c, o, keys: [] });
    lines.get(at)!.keys.push(r);
  }
  return (
    <div className="co-from grid gap-px">
      {[...lines.values()].map(({ c, o, keys }, n) => {
        const d = o.own_default;
        if (!c && !o.layers.length) {
          return <p key={n} className="from m-0 font-code text-label text-muted" data-from={`none ${o.file}`} data-from-of={`${o.file} ${o.key}`}
            data-counts="false">{`no ${o.file} in your folder or the default pack`}</p>;
        }
        return (
          <p key={n} className="from m-0 font-code text-label text-muted" data-from={`${c ? c.layer : "none"} ${c ? c.file : o.file}`}
            data-counts={String(!!c)} data-own-default={!c && d ? `${d.file} ${d.key}` : undefined}>
            {c ? `${c.layer === "default pack" ? "the default pack" : c.layer} · ` : null}<Breaks text={c ? c.file : o.file} after={<DocsLink file={c ? c.file : o.file} className="ms-inline" />} />{" · "}
            {keys.map((r, i) => (
              <React.Fragment key={i}>{i ? ", " : ""}
                <AppLink to={pathOf(`file:${r.from.file}`, PATHS) || "/settings/files"} className="linklike whitespace-nowrap"
                  data-from-of={`${r.from.file} ${r.from.key}`} data-rule={r.rule ? `${r.rule.file} ${r.rule.key}` : undefined}
                  title={`Open ${r.from.file} in Files`}>{r.from.key}</AppLink>
              </React.Fragment>
            ))}
            {c ? null : d ? `, not set: ${d.layer} · ${d.file} · ${d.key}` : ", not set"}
          </p>
        );
      })}
    </div>
  );
}

/** A value as text: scalars as they are, lists as chips, a mapping as its keys with their values. */
function Value({ v }: { v: unknown }) {
  if (v === null || v === undefined) return <Hint as="span" small={false}>Not set</Hint>;
  if (typeof v === "boolean") return <span>{v ? "Yes" : "No"}</span>;
  if (typeof v !== "object") return <span>{String(v)}</span>;
  const row = (x: Obj) => Object.entries(x).map(([a, y]) => (y !== null && typeof y === "object" ? a : `${a}: ${y}`)).join(", ");
  const items = Array.isArray(v) ? v.map((x) => (isObj(x) ? row(x) : String(x)))
    : Object.entries(v as Obj).map(([a, x]) => (x !== null && typeof x === "object" ? a : `${a}: ${x}`));
  return items.length ? <span className="chips flex flex-wrap gap-inline">{items.map((x, i) => <code key={i} className="font-code text-code">{x}</code>)}</span>
    : <Hint as="span" small={false}>None</Hint>;
}

// --- a section's frame: its heading and lead, what it holds, then Edit rules to its file in Files ----------------------
function Section({ id, title, lead, file, children }: { id: string; title: string; lead: string; file: string; children: React.ReactNode }) {
  const go = useGo();
  return (
    <section className="co-sec grid min-w-0 gap-stack" aria-label={title} data-company-sec={id}>
      <h2 className="m-0 text-subheading">{title}</h2>
      {lead ? <Hint>{lead}</Hint> : null}
      {children}
      <Row>
        <Button startsChange data-co-edit={id} onClick={() => go(`file:${file}`)}>Edit rules</Button>
        <Hint as="span">{`Company rule · changes by pull request. Opens ${file} under Settings · Files.`}</Hint>
      </Row>
    </section>
  );
}

/** A table's first cell: its row's name, the rule, and Change, which opens the row's setting under the table. */
function RowName({ file, table, name, rule }: { file: string; table: string; name: string; rule: Rule }) {
  return (
    <div className="grid justify-items-start gap-inline">
      <span className="mono co-key font-code text-code">{name}</span>
      <RuleRef rule={rule} as="p" />
      <RowChange file={file} table={table} name={name} />
    </div>
  );
}

/** One key of a file as the one setting, from the answer /api/company carries; a key it lacks reads its own. */
function Set1({ file, at, ...opts }: { file: string; at: string[] } & Partial<Omit<SettingProps, "at" | "file">>) {
  const { d } = useCo();
  const where = d.settings[k(file, at)];
  return <Setting file={file} at={at} where={where ?? undefined} keep={`company ${k(file, at)}`} whySaid {...opts} />;
}

/** The settings of a table's rows that Change opened, each in a card with its name. */
function OpenedRows({ file, table, opts = () => ({}) }: { file: string; table: string; opts?: (row: string) => Partial<Omit<SettingProps, "at" | "file">> }) {
  const { ui } = useCo();
  const rows = [...ui.open].map((x) => JSON.parse(x) as string[]).filter(([f, t, row, ...rest]) => f === file && t === table && row && !rest.length);
  return <>{rows.map(([, t, row]) => (
    <Card key={row} className="co-setting" data-co-open={`${t}.${row}`}>
      <h3 className="mono co-key m-0 font-code text-code">{row}</h3>
      <Set1 file={file} at={[t, row]} {...opts(row)} />
    </Card>
  ))}</>;
}

/** A new row of a table (Add a model, a budget, a seat, a zone, a word): its name, then the setting on that new key. */
function NewRow({ file, table, label, what, placeholder, opts = () => ({}) }: {
  file: string; table: string; label: string; what: string; placeholder: string; opts?: (name: string) => Partial<Omit<SettingProps, "at" | "file">>;
}) {
  const { ui, set } = useCo();
  const at = `${file} ${table}`;
  const named = (name: string | null) => set((u) => {
    const newRow = { ...u.newRow };
    if (name === null) delete newRow[at]; else newRow[at] = name;
    return { ...u, newRow };
  });
  if (!(at in ui.newRow)) return <Button startsChange data-co-add={label} data-setting-new={at} onClick={() => named("")}>{label}</Button>;
  return (
    <NameFirst id={`co-new-${table}`} label={`The new ${what}'s name`} placeholder={placeholder} name={ui.newRow[at]} onName={named}
      onCancel={() => named(null)} className="co-new w-full" inputClass="mono w-auto grow font-code"
      hooks={{ card: { "data-co-new": table }, name: { "data-co-new-name": "" } }}>
      {(name) => <Set1 key={name} file={file} at={[table, name]} {...opts(name)} />}
    </NameFirst>
  );
}

// --- the settings of an edited file (people.yml, classes.yml): one read for all its keys ---------------------------------
type Wheres = ReturnType<typeof useWheres> & { ready: boolean; file: string; keys: string[][] };
function useFile(d: CompanyRead, file: string): Wheres {
  const keys = d.edits[file]?.keys || [];
  const w = useWheres(file, keys);
  return { ...w, ready: keys.some((x) => w.of(x)), file, keys };
}
function Set2({ w, at, ...opts }: { w: Wheres; at: string[] } & Partial<Omit<SettingProps, "at" | "file">>) {
  return <Setting file={w.file} at={at} where={w.of(at)} error={w.error} keep={`company ${w.file} ${JSON.stringify(at)}`} whySaid {...opts} />;
}
const rowsOf = (w: Wheres, key: string) => w.keys.filter((x) => x.length === 2 && x[0] === key).map((x) => x[1]);
const restOf = (w: Wheres, drawn: string[]) => w.keys.filter((x) => !drawn.includes(x[0]));
/** The rows of an `x-map` table the file holds, each a setting titled by its row, then Add. */
function MapRows({ w, at, title, label, opts = {} }: { w: Wheres; at: string; title: (r: string) => string; label: string;
  opts?: Partial<Omit<SettingProps, "at" | "file">> & { placeholder?: string } }) {
  return (
    <>
      {rowsOf(w, at).map((r) => <Set2 key={r} w={w} at={[at, r]} title={title(r)} {...opts} />)}
      <SettingNew file={w.file} at={[at]} label={label} whySaid titled={title} {...opts} />
    </>
  );
}
/** A long section's group, folded at rest (STK-4287's final sweep: a settings area shows one group at a time): its
 *  heading the fold's title, its one line on what it decides the fold's line. Kept open by its title while the page is
 *  open; a setting's change typed in it outlives its fold (`keep`). */
function Folded({ id, title, lead, children }: { id: string; title: string; lead?: string; children: () => React.ReactNode }) {
  return <Fold id={`company ${title}`} title={title} sub={lead ? <Code text={lead} /> : undefined} hooks={{ "data-co-group": id }}>{children}</Fold>;
}
/** A group of settings, folded: each setting in a card of its own row. */
function Group({ id, title, lead, children }: { id: string; title: string; lead?: string; children: React.ReactNode }) {
  const kids = React.Children.toArray(children).flat().filter(Boolean);
  if (!kids.length) return null;
  return (
    <Folded id={id} title={title} lead={lead}>
      {() => (
        <Card className="co-fields gap-0 p-0 wide:p-0">
          {kids.map((el, i) => <div key={i} className="co-field min-w-0 border-0 border-t border-solid border-border p-card first:border-t-0 wide:p-card-wide" data-co-setting="">{el}</div>)}
        </Card>
      )}
    </Folded>
  );
}
function Reading({ w }: { w: Wheres }) {
  return w.error ? <Status tone="bad" data-co-reading={w.file}>{w.error}</Status>
    : <Hint data-co-reading={w.file}>{`Reading the settings of ${w.file}…`}</Hint>;
}
/** Words with `code` in backticks, as today's page drew a hint. */
function Code({ text }: { text: string }) {
  return <>{text.split(/`([^`]+)`/).map((p, i) => (i % 2 ? <code key={i} className="ic font-code text-code">{p}</code> : p))}</>;
}

// --- the legend: where a value comes from --------------------------------------------------------------------------------
function Layers() {
  const row = (layer: string, value: string, from: string, counts: boolean) => (
    <div className={cn("co-layer grid min-w-0 items-baseline gap-x-stack gap-y-inline wide:grid-cols-[auto_minmax(0,1fr)_auto]", counts && "on")}
      data-layer-row={layer} data-setting-company={layer === "company" ? "" : undefined}>
      <Badge tone={counts ? "ok" : "neutral"} className="justify-self-start">{layer}</Badge>
      <span className="text-small">{value}</span>
      <span className="from font-code text-label text-muted">{from}</span>
    </div>
  );
  return (
    <Card className="co-layers" aria-label="Where a value comes from" data-co-layers="">
      <h2 className="m-0 text-subheading">Where a value comes from</h2>
      {row("the default pack", "Counts for a few keys your file leaves out that Mandately reads from the pack, such as classes.yml levels, and for prices.yml when your folder has none", "packs/default/<file>", false)}
      {row("company", "No file yet: one folder holds your rules until a second team joins. No field below shows this layer until then.", "-", false)}
      {row("team", "Your folder's file: its value counts", ".mandately/<file>", true)}
      {row("you", "Your own notices and theme, on Settings · You", "the stack's database, not a rules file", false)}
      <Hint>The nearest value counts. Every field below shows which one, and its key opens its file in Files.</Hint>
      <RuleRef rule={{ file: "core/policy.py", key: "load" }} as="p" />
    </Card>
  );
}

// --- People and rights (people.yml) --------------------------------------------------------------------------------------
type PP = { roles: Record<string, string[]>; remove: string | null; person: { id: string; also: string; rights: string[] } | null;
  right: { name: string; about: string } | null };
const NO_PP: PP = { roles: {}, remove: null, person: null, right: null };
let PEOPLE: { hash: string; P: PP; adding: "person" | "right" | null } | null = null;
const rightName = (v: string) => slug(v || "").replace(/-/g, "_");

function listed(doc: Obj): Set<string> {
  const roles = (doc.roles || {}) as Record<string, string[] | null>;
  return new Set([...((doc.owner as string[]) || []), ...Object.values(roles).flat().filter(Boolean) as string[],
    ...((doc.agents as string[]) || []), ...Object.keys((doc.aliases as Obj) || {})]);
}
/** Why Add a person makes no change yet, as today's drawer said it, or null. */
function personRefused(P: PP, doc: Obj): string | null {
  if (!P.person) return null;
  const n = P.person.id.trim();
  if (!n) return P.person.rights.length || P.person.also.trim() ? "Name the person as the board shows them." : null;
  return listed(doc).has(n) ? `${n} is on the list already.` : null;
}
/** Why Add a right makes no change yet, or null. */
function rightRefused(P: PP, doc: Obj): string | null {
  if (!P.right) return null;
  const r = rightName(P.right.name);
  if (!r) return P.right.about.trim() || P.right.name.trim() ? "Name the right." : null;
  return r in ((doc.roles as Obj) || {}) ? `There is a ${r} right already.` : null;
}
/** The People table's change: each right's list as it would be, a person taken off, a new person, a new right; each its
 *  own lines of people.yml, as the file writes them (company.js `coPeopleChange`). */
function peopleChange(P: PP, doc: Obj, who: (id: string) => string) {
  const was = (doc.roles || {}) as Record<string, string[] | null>;
  const roles: Record<string, string[]> = Object.fromEntries(Object.entries(was).map(([r, l]) => [r, [...(l || [])]]));
  const said: string[] = [], aliases: Record<string, string | null> = {}, about: Record<string, string> = {};
  for (const [r, l] of Object.entries(P.roles)) {
    roles[r] = [...l];
    for (const x of l) if (!(was[r] || []).includes(x)) said.push(`${who(x)} holds ${r}.`);
    for (const x of was[r] || []) if (!l.includes(x)) said.push(`${who(x)} no longer holds ${r}.`);
  }
  if (P.remove) {
    for (const r of Object.keys(roles)) roles[r] = roles[r].filter((x) => x !== P.remove);
    for (const [a, id] of Object.entries((doc.aliases || {}) as Obj)) if (id === P.remove) aliases[a] = null;
    said.push(`${who(P.remove)} leaves people.yml, with every right.`);
  }
  const n = personRefused(P, doc) ? "" : P.person && P.person.id.trim();
  if (n && P.person) {
    for (const r of P.person.rights) roles[r] = [...new Set([...(roles[r] || []), n])];
    for (const a of P.person.also.split(",").map((x) => x.trim()).filter(Boolean)) aliases[a] = n;
    said.push(P.person.rights.length ? `${n} joins and holds ${andList(P.person.rights)}.` : `${n} joins with no right yet.`);
  }
  const r = !rightRefused(P, doc) && P.right && rightName(P.right.name);
  if (r && P.right) {
    roles[r] = roles[r] || [];
    if (P.right.about.trim()) about[r] = P.right.about.trim();
    said.push(about[r] ? `A new right, ${r}: ${about[r]}.` : `A new right, ${r}.`);
  }
  const ops: Op[] = [];
  const moved = Object.keys(roles).filter((x) => JSON.stringify(roles[x]) !== JSON.stringify(was[x] ?? null));
  if (moved.length && doc.roles == null) ops.push({ op: "put", key: ["roles"], value: roles });
  else for (const x of moved) ops.push({ op: x in was ? "set" : "put", key: ["roles", x], value: roles[x] });
  const mapOps = (key: string, changes: Record<string, unknown>, after: string) => {
    const have = doc[key] as Obj | null | undefined, all = Object.entries(changes);
    if (!all.length) return;
    if (have == null) {
      const v = Object.fromEntries(all.filter(([, x]) => x !== null));
      if (Object.keys(v).length) ops.push({ op: "put", key: [key], value: v, after });
    } else for (const [a, x] of all) ops.push(x === null ? { op: "remove", key: [key, a] } : { op: a in have ? "set" : "put", key: [key, a], value: x });
  };
  mapOps("aliases", aliases, "agents");
  mapOps("rights", about, "roles");
  return { ops, said: said.join(" "), at: [...new Set(ops.map((o) => o.key.slice(0, 2).join(".")))].join(", "), roles };
}

/** Where a person is asked, by the rights they hold: a phase of Flows > Issues, and the rights beyond the three. */
function AskedIn({ owner, holds, rights }: { owner: boolean; holds: (r: string) => boolean; rights: string[] }) {
  const go = useGo();
  const at: [string, string][] = [["release", "Release"], ["go", "Merge"], ["ship", "Ship"]].filter(([r]) => holds(r))
    .map(([r, t]) => [t, `/flows/issues?phase=${r === "go" ? "merge" : r}`]);
  if (owner) at.push(["Merge, owner's paths", "/flows/issues?phase=merge"], ["Incidents", "/flows/incidents"]);
  const extra = rights.filter((r) => !THREE.includes(r) && holds(r));
  return (
    <span className="chips flex flex-wrap items-center gap-inline">
      {at.map(([t, to]) => <button key={t} type="button" className={linkLook("font-text text-small")} onClick={() => go(to)}>{t}</button>)}
      {extra.map((r) => <span key={r} className="chip rounded-control border border-solid border-border bg-page px-gap font-code text-code">{r}</span>)}
      {!at.length && !extra.length ? <span className="muted text-small text-muted">Nowhere yet</span> : null}
    </span>
  );
}

function People() {
  const { d, off: noChange } = useCo();
  const file = "people.yml", w = useFile(d, file), doc = d.edits[file]?.doc || {};
  const p = d.people;
  const hash = d.files[file]?.hash || "";
  const [P, setP] = React.useState<PP>(() => (PEOPLE?.hash === hash ? PEOPLE.P : NO_PP));   // as left, on the same file
  const [adding, setAdding] = React.useState(() => (PEOPLE?.hash === hash ? PEOPLE.adding : null));
  React.useEffect(() => { PEOPLE = { hash, P, adding }; }, [hash, P, adding]);
  const change = useSettingChange({ file, hash, at: "roles" });
  const names = new Map([...p.people, ...p.agents].map((x) => [x.id, x.name || null]));
  const who = (id: string) => {
    const read = names.get(id);
    if (read) return read;
    for (const [name, to] of Object.entries((doc.aliases || {}) as Obj)) if (to === id && name !== to && isName(name)) return name.trim();
    return id;
  };
  const ask = (next: PP) => {
    setP(next);
    const c = peopleChange(next, doc, who);
    if (!c.ops.length) change.clear(); else change.ask({ ops: c.ops }, c.said, false, c.at);
  };
  const off = noChange || !w.ready;
  const extra = p.rights.filter((r) => !THREE.includes(r.right)).map((r) => r.right);
  const rights = p.rights.map((r) => r.right).filter((r) => THREE.includes(r));
  const now = w.ready ? peopleChange(P, doc, who).roles : null, gone = w.ready ? P.remove : null;
  const listedRoles = ((doc.roles || {}) as Record<string, string[] | null>);
  const holds = (id: string, x: string) => (now ? (now[x] || []).includes(id)
    : !!p.people.find((r) => r.id === id)?.holds.includes(x) || (listedRoles[x] || []).includes(id));
  // an agent's account a right lists: its switches, as today's People ticked it (the engine counts it a holder)
  const agentListed = (id: string) => Object.values(now || listedRoles).some((l) => (l || []).includes(id));
  const toggle = (id: string, r: string, on: boolean) => {
    const was = ((doc.roles || {}) as Record<string, string[] | null>)[r] || [];
    const base = P.roles[r] || [...was];
    const next = on ? [...new Set([...base, id])] : base.filter((x) => x !== id);
    const roles = { ...P.roles };
    if (JSON.stringify(next) === JSON.stringify(was)) delete roles[r]; else roles[r] = next;
    ask({ ...P, roles });
  };
  const sw = (id: string, name: string, r: string, offHere: boolean) => (
    <Switch on={holds(id, r)} label={`${name} holds ${r}`} data-right-of={`${id} ${r}`} data-starts-change="" disabled={offHere}
      onChange={(on) => toggle(id, r, on)} />
  );
  // the rights a row holds beyond the table's columns, a row of their own under it
  const others = (id: string, name: string, xs: string[], offHere: boolean, agent?: boolean) => (
    <tr className="more">
      <td colSpan={rights.length + 4} data-other-rights={id}>
        <div className={cn("chips flex", agent && "min-w-0", "flex-wrap items-center gap-gap")}>
          <Hint as="span">Other rights</Hint>
          {xs.map((x) => <span key={x} className="co-sw inline-flex items-center gap-inline">{sw(id, name, x, offHere)}<span className="mono font-code text-code">{x}</span></span>)}
        </div>
      </td>
    </tr>
  );
  const fromKeys = ["owner", "roles", "aliases", "agents", "rights"].map((x) => p.from[x]).filter((o) => o && (!o.layers.length || o.layers.some((l) => l.counts)));
  const drop = () => { setP(NO_PP); setAdding(null); };
  React.useEffect(() => {                         // a change held from before: its lines and words asked again
    const c = P === NO_PP ? null : peopleChange(P, doc, who);
    if (c?.ops.length) change.ask({ ops: c.ops }, c.said, false, c.at);
  }, []);                                         // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <>
      <Table head={["Person", ...rights, "Signs in as", "Asked in", ""]} caption="People and the rights each holds" className="matrix" data-people="" data-setting={`${file} roles`}>
        {p.people.map((r) => {
          const name = r.name || r.id, offHere = off || gone === r.id;
          // the owner holds every right but `session`, which counts only where people.yml lists them (core/policy.py
          // `holders`): today's People ticked it on the owner's row too (the lib:people parity row)
          const mine = r.owner ? extra.filter((x) => x === "session") : extra;
          return (
            <React.Fragment key={r.id}>
              <tr data-person={r.id} className={cn(mine.length > 0 && "has-more", gone === r.id && "co-gone opacity-60")}>
                <td><Who name={name} id={r.id} sub={r.owner ? "Owner: holds every right" : gone === r.id ? "Leaves people.yml in this change" : ""} /><RuleRef rule={r.rule} as="p" /></td>
                {rights.map((x) => (
                  <td key={x} className="c text-center">
                    {r.owner ? <span className="yes text-accent" role="img" aria-label={`${name} holds ${x}, as the owner`}>✓</span> : sw(r.id, name, x, offHere)}
                  </td>
                ))}
                {/* an id in one piece on a wide screen: the column keeps its width beside Asked in's chips */}
                <td className={CELL_BREAKS} data-signs-in={r.id}><span className="chips flex flex-wrap gap-inline">{r.signs_in_as.map((x) => <code key={x} className="font-code text-code wide:whitespace-nowrap">{x}</code>)}</span></td>
                <td data-asked-in={r.id}><AskedIn owner={r.owner} holds={(x) => holds(r.id, x)} rights={p.rights.map((y) => y.right)} /></td>
                <td className="c text-center">
                  {r.owner ? null : (
                    <Button tone="ghost" className="x" aria-label={`Take ${name} off people.yml`} data-co-remove={r.id} startsChange disabled={offHere}
                      onClick={() => ask({ ...P, remove: r.id })}>×</Button>
                  )}
                </td>
              </tr>
              {mine.length ? others(r.id, name, mine, offHere) : null}
            </React.Fragment>
          );
        })}
        {p.agents.map((a) => {
          const name = a.name || a.id, listed = agentListed(a.id), offHere = off || gone === a.id;
          return (
            <React.Fragment key={a.id}>
              <tr data-agent={a.id} className={cn(listed && extra.length > 0 && "has-more")}>
                <td><Who name={name} kind="agent" sub="An agent's account" id={a.id} /><RuleRef rule={a.rule} as="p" /></td>
                {rights.map((x) => <td key={x} className="c text-center">{listed ? sw(a.id, name, x, offHere) : null}</td>)}
                <td data-signs-in={a.id}><Hint as="span">Never signs in</Hint></td><td /><td />
              </tr>
              {listed && extra.length ? others(a.id, name, extra, offHere, true) : null}
            </React.Fragment>
          );
        })}
      </Table>
      <Hint data-co-keys="people"><Code text="Each switch gives or takes one right: one line of `people.yml` `roles`, the right's list." /></Hint>
      <Hint data-agents-note="">An agent's account never signs in. Its work goes through your rules, and its word never counts as a person's.</Hint>
      <Row>
        <Button startsChange data-co-add="Add a person" onClick={() => setAdding(adding === "person" ? null : "person")}>Add a person</Button>
        <Button startsChange data-co-add="Add a right" onClick={() => setAdding(adding === "right" ? null : "right")}>Add a right</Button>
      </Row>
      {w.ready && adding === "person" ? <AddPerson P={P} doc={doc} choices={d.choices.right} off={noChange} ask={ask}
        cancel={() => { setAdding(null); ask({ ...P, person: null }); }} /> : null}
      {w.ready && adding === "right" ? <AddRight P={P} doc={doc} off={noChange} ask={ask}
        cancel={() => { setAdding(null); ask({ ...P, right: null }); }} /> : null}
      {w.ready ? <SettingChange change={change} file={file} onDiscard={drop} /> : <Reading w={w} />}
      <From given={fromKeys} />
      {extra.length ? null : <Hint data-co-no-rights="">Your team adds no right beyond release, go and ship yet. Add a right adds one.</Hint>}
      {w.ready ? (
        <>
          <Group id="owner" title="The owner and the agents" lead="The owner holds every right. An account listed as an agent's never counts as a person.">
            <Set2 w={w} at={["owner"]} /><Set2 w={w} at={["agents"]} />
          </Group>
          <Group id="rights" title="Rights beyond the three words" lead="What each right your team adds lets a person do. Each is a line of `people.yml` `rights`.">
            {rowsOf(w, "rights").map((r) => <Set2 key={r} w={w} at={["rights", r]} title={`What ${r} lets a person do`} />)}
          </Group>
          <Group id="aliases" title="Other ids" lead="Another id a person signs in or commits as, and the name it stands for in your rules.">
            <MapRows w={w} at="aliases" title={(a) => `Who ${a} is`} label="Add an id" opts={{ placeholder: "such as ann-gh" }} />
          </Group>
          <Group id="asks" title="Asks and reviews" lead="Who an ask for each right goes to, and whose review and agree count.">
            <MapRows w={w} at="ask_to" title={(r) => `Asks for ${r} go to`} label="Add a right's asks" opts={{ placeholder: "a right, or *" }} />
            <Set2 w={w} at={["review_by"]} /><Set2 w={w} at={["release_by"]} />
          </Group>
          <Group id="session" title="Signing in and the Inbox">
            <Set2 w={w} at={["timezone"]} /><Set2 w={w} at={["session_hours"]} /><Set2 w={w} at={["session_recheck_min"]} />
            <Set2 w={w} at={["waiting_order"]} /><Set2 w={w} at={["waiting_link"]} />
            <MapRows w={w} at="waiting" title={(n) => `Where ${n}'s Inbox is written`} label="Add a person's Inbox" opts={{ placeholder: "a person, as people.yml names them" }} />
          </Group>
          <Group id="boxes" title="Each person's own test box">
            <MapRows w={w} at="boxes" title={(n) => `${n}'s test box`} label="Add a box" opts={{ placeholder: "a person, as people.yml names them" }} />
          </Group>
          <Group id="deputies" title="Standing consent and deputies" lead="What a person agreed to once, and the agent that acts for them inside it.">
            <MapRows w={w} at="consent" title={(n) => `${n}'s standing consent`} label="Add a person's consent" opts={{ placeholder: "a person or an agent, as people.yml names them" }} />
            <MapRows w={w} at="deputy" title={(n) => `${n}'s deputy`} label="Add a deputy" opts={{ placeholder: "a person, as people.yml names them" }} />
          </Group>
          <Group id="more" title="More of people.yml">
            {restOf(w, ["owner", "agents", "roles", "rights", "aliases", "ask_to", "review_by", "release_by", "timezone", "session_hours",
              "session_recheck_min", "waiting_order", "waiting_link", "waiting", "boxes", "consent", "deputy"]).map((x) => <Set2 key={x.join(".")} w={w} at={x} />)}
          </Group>
        </>
      ) : null}
    </>
  );
}

function AddPerson({ P, doc, choices, off, ask, cancel }: { P: PP; doc: Obj; choices: string[]; off: boolean; ask: (p: PP) => void; cancel: () => void }) {
  const person = P.person || { id: "", also: "", rights: ["release"] };
  React.useEffect(() => { if (!P.person) ask({ ...P, person }); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const refused = personRefused({ ...P, person }, doc);
  const put = (v: Partial<PP["person"] & object>) => ask({ ...P, person: { ...person, ...v } });
  return (
    <Card className="co-add" data-co-adding="person">
      <h3 className="m-0 text-body font-semibold">Add a person</h3>
      <label className="setting-c grid gap-inline"><Hint as="span">Name on the board</Hint>
        <Input aria-label="Name on the board" placeholder="such as ann@wexby.test" value={person.id} data-starts-change="" disabled={off} onChange={(e) => put({ id: e.target.value })} /></label>
      <label className="setting-c grid gap-inline"><Hint as="span">Also signs in as</Hint>
        <Input aria-label="Also signs in as" placeholder="ann-gh, separate several with commas" value={person.also} data-starts-change="" disabled={off} onChange={(e) => put({ also: e.target.value })} /></label>
      <div className="setting-c grid gap-inline"><Hint as="span">Holds</Hint>
        <div className="chips setting-tog flex flex-wrap gap-inline" role="group" aria-label="Holds">
          {choices.map((r) => {
            const on = person.rights.includes(r);
            return <Button key={r} tone={on ? "primary" : "quiet"} className={cn("tog", on && "on")} aria-pressed={on} startsChange disabled={off}
              onClick={() => put({ rights: on ? person.rights.filter((x) => x !== r) : [...person.rights, r] })}>{r}</Button>;
          })}
        </div>
      </div>
      {refused ? <Hint data-co-refused="person">{refused}</Hint> : null}
      <Row><Button tone="ghost" onClick={cancel}>Cancel</Button></Row>
    </Card>
  );
}

function AddRight({ P, doc, off, ask, cancel }: { P: PP; doc: Obj; off: boolean; ask: (p: PP) => void; cancel: () => void }) {
  const right = P.right || { name: "", about: "" };
  const refused = rightRefused({ ...P, right }, doc);
  const put = (v: Partial<NonNullable<PP["right"]>>) => ask({ ...P, right: { ...right, ...v } });
  return (
    <Card className="co-add" data-co-adding="right">
      <h3 className="m-0 text-body font-semibold">Add a right</h3>
      <label className="setting-c grid gap-inline"><Hint as="span">Name</Hint>
        <Input aria-label="The right's name" placeholder="such as session" value={right.name} data-starts-change="" disabled={off} onChange={(e) => put({ name: e.target.value })} /></label>
      <label className="setting-c grid gap-inline"><Hint as="span">What it lets a person do</Hint>
        <Input aria-label="What it lets a person do" placeholder="may start a session of their own" value={right.about} data-starts-change="" disabled={off} onChange={(e) => put({ about: e.target.value })} /></label>
      {refused ? <Hint data-co-refused="right">{refused}</Hint> : null}
      <Row><Button tone="ghost" onClick={cancel}>Cancel</Button></Row>
    </Card>
  );
}

// --- Impact classes (classes.yml) ----------------------------------------------------------------------------------------
const CLASS_COLS = "name, start, merge, ship, consent, depth, autogo_on_check and sensitive_reads_as";
function Classes() {
  const { d, ui, set, off: noChange } = useCo();
  const file = "classes.yml", w = useFile(d, file), ch = d.choices;
  const off = noChange || !w.ready;
  const classPick = { "": ch.class };
  const levels = (d.edits[file]?.doc || {}).levels;
  // a level while the file has no `levels`: the default pack's whole is written with the change, as the loader reads it
  const fromPack = levels == null ? (v: unknown, key: string[]): Op[] => {
    const all: Obj = Object.fromEntries(rowsOf(w, "levels").map((l) => [l, w.of(["levels", l])?.value]));
    if (v === null) delete all[key[1]]; else all[key[1]] = v;
    return [{ op: "put", key: ["levels"], value: all }];
  } : null;
  const open = ui.classOpen && d.classes.some((c) => c.key === ui.classOpen) ? ui.classOpen : null;
  const code = (x: string) => <code className="font-code text-code">{x}</code>;
  return (
    <>
      <Table head={CLASS_HEAD} caption="Each class and whose word it needs" data-classes="">
        {d.classes.map((c) => (
          <tr key={c.key} data-class={c.key} className={c.key === open ? "co-on" : undefined}>
            <td><Row className="gap-inline"><ClassBadge letter={c.key} />{c.default ? <Badge>Default</Badge> : null}</Row></td>
            <td>{c.name}</td><td>{code(c.start)}</td><td>{code(c.reach ? `review, to ${c.reach}` : c.merge)}</td><td>{code(c.ship)}</td>
            <td>{c.consent.length ? <span className="chips flex flex-wrap gap-inline">{c.consent.map((x) => <React.Fragment key={x}>{code(x)}</React.Fragment>)}</span>
              : <Hint as="span" small={false}>None checked</Hint>}</td>
            <td>
              <button type="button" className={linkLook("font-text text-small")} data-co-class-edit={c.key} data-opens={`classes.yml classes.${c.key}`} aria-expanded={c.key === open}
                aria-label={`${c.key === open ? "Close" : off ? "Read" : "Change"} class ${c.key}`}
                onClick={() => set((u) => ({ ...u, classOpen: c.key === open ? null : c.key }))}>{c.key === open ? "Close" : off ? "Read" : "Change"}</button>
            </td>
          </tr>
        ))}
      </Table>
      <Hint data-co-keys="classes"><Code text={`Each class is one row of \`classes.yml\` \`classes\`: its ${CLASS_COLS}.`} /></Hint>
      {w.ready && open ? (
        <Card className="co-open" data-co-class-open={open}>
          <Set2 w={w} at={["classes", open]} title={`Class ${open}`} choices={{ start: ch.start, merge: ch.merge, ship: ch.ship, sensitive_reads_as: ch.class }} />
        </Card>
      ) : null}
      <From given={d.classes.map((c) => ({ from: c.from, rule: c.rule }))} />
      {w.ready ? (
        <>
          <Group id="class-of" title="How an issue gets its class" lead="Read in this order: a board label, then the title, then the default.">
            <MapRows w={w} at="labels" title={(l) => `The class the label ${l} sets`} label="Add a label" opts={{ placeholder: "such as impact-a", choices: classPick }} />
            <Set2 w={w} at={["text"]} /><Set2 w={w} at={["default"]} choices={classPick} />
          </Group>
          <Group id="switches" title="Switches" lead="Two shortcuts a team may turn on. Each saves a person's word that the record already holds.">
            <Set2 w={w} at={["released_with_parent"]} /><Set2 w={w} at={["consent_stands_for_go"]} />
          </Group>
          <Group id="standing" title="Standing work" lead="Work that recurs, with its class set beforehand: one issue by its key, or who files it and its title.">
            <Set2 w={w} at={["standing"]} choices={{ class: ch.class }} />
          </Group>
          <Group id="levels" title="Automatic go and ship levels" lead="The words autogo and autoship take, each with the classes it covers.">
            <MapRows w={w} at="levels" title={(l) => `Classes ${l} covers`} label="Add a level" opts={{ placeholder: "such as D+C", ...(fromPack ? { ops: fromPack } : {}) }} />
          </Group>
          <Group id="more" title="Consent and review">
            {restOf(w, ["classes", "labels", "text", "default", "released_with_parent", "consent_stands_for_go", "standing", "levels"])
              .map((x) => <Set2 key={x.join(".")} w={w} at={x} />)}
          </Group>
        </>
      ) : <Reading w={w} />}
    </>
  );
}

// --- The owner's paths and keys (sensitive.yml) --------------------------------------------------------------------------
function Paths() {
  const { d } = useCo();
  const s = (...at: string[]) => <Set1 key={at.join(".")} file="sensitive.yml" at={at} />;
  const box = (id: string, kids: React.ReactNode) => <Card className="co-settings" data-co-settings={id}>{kids}</Card>;
  const titled = (x: string) => d.settings[k("sensitive.yml", [x])]?.title || x;
  return (
    <>
      {box("paths", <>{s("go_paths")}{s("never_consent")}</>)}
      {/* rarely changed, each folded by its own title (STK-4287's sweep) */}
      {["never_deputy", "free_paths", "look_paths", "generated", "max_blob_mb"].map((x) => <Folded key={x} id={x} title={titled(x)}>{() => box(x, s(x))}</Folded>)}
      <Folded id="keys" title="Credential names">
        {() => <>
          {box("keys", <>{s("keys", "names")}{s("keys", "pattern")}{s("keys", "reads")}</>)}
          <Hint>Each key's holder and its next rotation are on <AppLink to="/record/ledger">Record</AppLink>.</Hint>
        </>}
      </Folded>
      <Folded id="known_red" title="Checks known red">{() => box("known_red", s("known_red"))}</Folded>
      <Folded id="steward" title="The Steward">
        {() => box("steward", <>{s("steward", "agent")}{s("steward", "merges")}{s("steward", "canary", "issue")}{s("steward", "canary", "every_days")}{s("steward", "canary", "timeout_min")}</>)}
      </Folded>
    </>
  );
}

// --- Prices and budgets (prices.yml) -------------------------------------------------------------------------------------
function Prices() {
  const { d } = useCo();
  const p = d.prices, F = "prices.yml";
  const num = (v: unknown) => <td className="num text-right tabular-nums">{v === null || v === undefined ? "-" : String(v)}</td>;
  return (
    <>
      <Hint>{`What an agent's tokens cost, in ${p.currency || "USD"} per million tokens, so each run has a cost, and what each budget may spend.`}</Hint>
      {p.models.length ? (
        <Table head={MODEL_HEAD} caption="Each model's prices" data-models="">
          {p.models.map((m) => (
            <tr key={m.model} data-model={m.model}>
              <td><RowName file={F} table="models" name={m.model} rule={m.rule} /></td>
              {num(m.input)}{num(m.output)}{num(m.cache_read)}{num(m.cache_write)}
              <td className={cn("co-src", CELL_BREAKS)}>{m.source || "-"}</td><td className="co-on">{m.as_of || "-"}</td>
            </tr>
          ))}
        </Table>
      ) : <Hint data-models="">No models: every run counts as unpriced.</Hint>}
      <From given={[p.from.models]} />
      <OpenedRows file={F} table="models" />
      <Row><NewRow file={F} table="models" label="Add a model" what="model" placeholder="claude-sonnet-5-5" /></Row>
      <Folded id="caps" title="Budgets">{() => <>
        {p.caps.length ? (
          <Table head={["Budget", "Per month", "Per task", "Asks at", "Counts"]} caption="Each budget" data-caps="">
            {p.caps.map((c) => (
              <tr key={c.budget} data-budget={c.budget}>
                <td><RowName file={F} table="caps" name={c.budget} rule={c.rule} /></td>
                {num(c.month)}{num(c.task)}{num(c.warn)}
                <td>{c.pot ? "A pot: the paid steps approved from it" : c.counts || "Runs and bills"}</td>
              </tr>
            ))}
          </Table>
        ) : <Hint data-caps="">No caps: nothing is read against a cap.</Hint>}
        <From given={[p.from.caps]} />
        <OpenedRows file={F} table="caps" />
        <Row><NewRow file={F} table="caps" label="Add a budget" what="budget" placeholder="agents" /></Row>
      </>}</Folded>
      <Folded id="seats" title="Seats">{() => <>
        {p.seats.length ? (
          <Table head={["Seat", "List price", "Billed", "Provider", "Plan"]} caption="Each seat" data-seats="">
            {p.seats.map((s) => (
              <tr key={s.seat} data-seat={s.seat}>
                <td><RowName file={F} table="subscriptions" name={s.seat} rule={s.rule} /></td>
                {num(s.list)}{num(s.billed)}<td>{s.provider || "-"}</td><td>{s.plan || "-"}</td>
              </tr>
            ))}
          </Table>
        ) : <Hint data-seats="">No seats: the cost per merged change counts runs alone.</Hint>}
        <OpenedRows file={F} table="subscriptions" />
        <Row><NewRow file={F} table="subscriptions" label="Add a seat" what="seat" placeholder="claude-ann" /></Row>
      </>}</Folded>
      <Folded id="reading" title="Reading spend">
        {() => <Card className="co-settings" data-co-settings="prices">
          {["currency", "run_hour_utc", "pace_min_days", "no_reading_h", "unknown_days", "backfill_from"].map((x) => <Set1 key={x} file={F} at={[x]} />)}
        </Card>}
      </Folded>
    </>
  );
}

// --- Zones (zones.yml) ---------------------------------------------------------------------------------------------------
function Zones() {
  const { d } = useCo();
  const z = d.zones;
  const list = (xs: string[], none: string) => (xs.length
    ? <span className="chips flex flex-wrap gap-inline">{xs.map((x) => <code key={x} className="font-code text-code">{x}</code>)}</span>
    : <Hint as="span" small={false}>{none}</Hint>);
  return (
    <>
      {z.zones.length ? (
        <Table head={ZONE_HEAD} caption="Each zone" data-zones="">
          {z.zones.map((r) => (
            <tr key={r.zone} data-zone={r.zone}>
              <td><RowName file="zones.yml" table="zones" name={r.zone} rule={r.rule} /></td>
              <td><code className="font-code text-code">{r.label ? `label ${r.label}` : `name ${r.name || "-"}`}</code></td>
              <td>{list(r.keys, "None")}</td><td>{list(r.writes, "Nowhere")}</td>
              <td className="c text-center">{r.push ? <span className="yes text-accent" role="img" aria-label={`${r.zone} may push`}>✓</span> : <Hint as="span" small={false}>No</Hint>}</td>
            </tr>
          ))}
        </Table>
      ) : <Hint data-zones="">No zones yet: your agents run wherever their runtime starts them.</Hint>}
      <From given={[z.from]} />
      <OpenedRows file="zones.yml" table="zones" />
      <Row><NewRow file="zones.yml" table="zones" label="Add a zone" what="zone" placeholder="agents" /></Row>
      <Folded id="hooks" title={d.settings[k("zones.yml", ["hooks"])]?.title || "hooks"}>
        {() => <Card className="co-settings" data-co-settings="hooks"><Set1 file="zones.yml" at={["hooks"]} /></Card>}
      </Folded>
      <Hint>The runner's isolation check and its jobs are on <AppLink to="/agents/runner">Agents · Runner</AppLink>.</Hint>
    </>
  );
}

// --- Words (lifecycle.yml `words`) ---------------------------------------------------------------------------------------
const command = (v: unknown): string | null => (v === null || v === undefined ? null : typeof v === "string" ? v
  : isObj(v) ? (v.command as string) || (v.class ? "class" : null) : null);
function Words() {
  const { d } = useCo();
  const session = useShownSession();
  const rights = useRights();
  const w = d.words, F = "lifecycle.yml";
  const saidBy = (cmd: string | null) => {
    if (!cmd) return "";
    const right = rights.rightOf(cmd), r = right && session?.mode === "team" ? session.rights?.[right] : null;
    if (!r) return `Whoever may say ${cmd} may say it.`;
    return r.who.length ? `Said by ${orList(r.who)}, who may say ${cmd}.` : `Nobody may say it yet: nobody may say ${cmd}.`;
  };
  const says = (word: string) => ({ says: (v: unknown) => (v === null ? `Your word ${word} stands for nothing: nobody can say it.`
    : `Your word ${word} stands for ${command(v) || "nothing yet"}${isObj(v) && v.class ? ` and sets class ${v.class}` : ""}. ${saidBy(command(v))}`) });
  return (
    <>
      {w.words.length ? (
        <Card className="co-fields gap-0 p-0 wide:p-0" data-words="">
          {w.words.map((r) => (
            <div key={r.word} className={FIELD_ROW} data-word-row={r.word}>
              <Row className="co-field-h justify-between">
                <p className="co-says m-0">Your word <code className="font-code text-code">{r.word}</code> stands for <code className="font-code text-code">{r.command}</code>{r.class ? ` and sets class ${r.class}` : ""}</p>
                <RowChange file={F} table="words" name={r.word} />
              </Row>
              <Hint data-word-who={r.word}>{r.right ? `Said by ${r.holders.length ? orList(r.holders) : "nobody yet"}, who hold ${r.right}.` : "Said by anyone people.yml names."}</Hint>
              <RuleRef rule={r.rule} as="p" />
            </div>
          ))}
        </Card>
      ) : <Hint data-words="">No words of your own: your team says Mandately's words, such as release, go, hold and ship.</Hint>}
      <From given={[w.from]} />
      <OpenedRows file={F} table="words" opts={says} />
      <Row><NewRow file={F} table="words" label="Add a word" what="word" placeholder="expedite" opts={says} /></Row>
      <Hint>Who may say a word is whoever may say its command, as <AppLink to="/settings/company/people">People and rights</AppLink> says.</Hint>
    </>
  );
}
/** A row's Change: opens its setting under its table or list, the row Go to opens (`data-opens`, lib/reveal.ts). */
function RowChange({ file, table, name }: { file: string; table: string; name: string }) {
  const { ui, set } = useCo();
  const at = k(file, [table, name]), on = ui.open.has(at);
  return (
    <Button tone="ghost" startsChange data-co-change={`${table}.${name}`} data-opens={`${file} ${table}.${name}`} aria-expanded={on} aria-label={`${on ? "Close" : "Change"} ${name}`}
      onClick={() => set((u) => { const open = new Set(u.open); if (on) open.delete(at); else open.add(at); return { ...u, open }; })}>{on ? "Close" : "Change"}</Button>
  );
}

// --- Guides (guides.yml, STK-5766) ---------------------------------------------------------------------------------------
// Each guide your guides.yml lists is its row's one setting, at rest: its name, title and description, and Remove takes
// it off the list. Nothing reads the team's file yet: `mand init` offers its pack's own (cli/init.py `load_guides`).
// Its starter files are listed by path: their text runs over many lines, so it changes in Files. Add a guide is the
// list's next row with one starter file to fill in, `guides/<name>.md`, as `mand init` names a guide's own file.
const GUIDES = "guides.yml";
// Where a guide's value comes from names its name, title and description: its starter's text is the line under it.
const brief = (w: Where): Where => ({ ...w, layers: w.layers.map((l) => (isObj(l.value)
  ? { ...l, value: Object.fromEntries(Object.entries(l.value).filter(([c]) => c !== "starter")) } : l)) });
const STARTER = "_Fill in: what this guide says, and a line on what goes in each part._";
function Guides() {
  const { d, ui, set } = useCo();
  const g = d.guides, keys = g.guides.map((_, i) => ["guides", String(i)]);
  const w = useWheres(GUIDES, keys);
  const next = String(g.guides.length), adding = `${GUIDES} guides` in ui.newRow;
  const adds = (v: unknown): Op[] => [{ op: "put", key: ["guides", next],
    value: { ...(isObj(v) ? v : {}), starter: { [`guides/${isObj(v) && v.name ? String(v.name) : "guide"}.md`]: STARTER } } }];
  const toggle = (on: boolean) => set((u) => {
    const newRow = { ...u.newRow };
    if (on) newRow[`${GUIDES} guides`] = ""; else delete newRow[`${GUIDES} guides`];
    return { ...u, newRow };
  });
  return (
    <>
      {g.guides.length ? (
        <Card className="co-fields gap-0 p-0 wide:p-0" data-guides="">
          {g.guides.map((r, i) => (
            <div key={`${i} ${r.name}`} className={FIELD_ROW} data-guide={r.name}>
              <Setting file={GUIDES} at={keys[i]} where={w.of(keys[i])} error={w.error} title={capital(r.title || r.name)}
                keep={`company ${GUIDES} ${i}`} whySaid shape={brief}
                says={(v) => (v === null ? `The ${r.title || r.name} guide is taken off your list.` : null)} />
              <Hint data-guide-starter={r.name}>
                {r.starter.length ? <>Its starter: {r.starter.map((f, n) => <React.Fragment key={f}>{n ? ", " : ""}<code className="font-code text-code">{f}</code></React.Fragment>)}. </> : null}
                Their text changes in <FileLink path={GUIDES} docs={false}>{GUIDES}</FileLink>.
              </Hint>
            </div>
          ))}
        </Card>
      ) : <Hint data-guides="">Your guides.yml lists no guide.</Hint>}
      <From given={[g.from]} />
      {adding ? (
        <Card className="co-new grid gap-gap" data-co-new="guides">
          <Setting file={GUIDES} at={["guides", next]} title="New guide" ops={adds} keep={`company ${GUIDES} new`} whySaid
            says={(v) => (isObj(v) && v.name ? `The guide ${String(v.name)} is added to your list, with a starter to fill in at guides/${String(v.name)}.md.` : null)}
            discarded={() => toggle(false)} />
          <Row><Button tone="ghost" data-co-new-cancel="" onClick={() => toggle(false)}>Cancel</Button></Row>
        </Card>
      ) : <Row><Button startsChange data-co-add="Add a guide" data-setting-new={`${GUIDES} guides`} onClick={() => toggle(true)}>Add a guide</Button></Row>}
      <Hint data-guides-read=""><Code text="Your folder keeps this list, and nothing reads it yet. When you set up, `mand init` offers the guides of the pack you start from, and writes each one you pick to `skills/`." /> Your agents' skills are on <AppLink to="/agents/skills">Skills</AppLink>.</Hint>
    </>
  );
}

// --- Connections (connections.yml) ---------------------------------------------------------------------------------------
function Connections() {
  const { d } = useCo();
  const list = d.fields["connections.yml"] || [], blocks = [...new Set(list.map((f) => f.block))];
  return (
    <>
      {blocks.length ? blocks.map((b) => (
        <div key={b} className="co-block grid gap-gap" data-connection={b}>
          <h3 className="m-0 text-body font-semibold">{list.find((f) => f.block === b)!.block_title}</h3>
          <Card className="co-fields gap-0 p-0 wide:p-0">
            {list.filter((f) => f.block === b).map((f) => (
              <div key={f.key} className={FIELD_ROW} data-field={`${f.file} ${f.key}`}>
                <Row className="co-field-h justify-between"><span className="strong font-semibold">{f.title}</span><Value v={f.value} /></Row>
                {f.help ? <Hint>{f.help}</Hint> : null}
                <From given={[f]} />
              </div>
            ))}
          </Card>
        </div>
      )) : <Hint data-connection=""><Code text="Your rules have no connections yet. Run `mand init` to connect your board and your git provider." /></Hint>}
      <Hint>Each connection changes in place, and says whether it answers, on <AppLink to="/settings/integrations">Integrations</AppLink>.</Hint>
    </>
  );
}

// Each section's own page, by the address's last part: its heading, lead and file, drawn at once, what it draws from its
// read, and the skeleton of what lands in its place.
const loading = (head: string[]) => <Table head={head}><TableState columns={head.length} state="loading" /></Table>;
const SECS = {
  people: ["People and rights", "Who is accountable, and who else may say release, go and ship. The flows ask these people by their rights.",
    "people.yml", People, loading(["Person", ...THREE, "Signs in as", "Asked in", ""])],
  classes: ["Impact classes", "How much a piece of work can affect, and whose word each class needs to start, to merge and to ship. Unsure counts one class higher.",
    "classes.yml", Classes, loading(CLASS_HEAD)],
  paths: ["The owner's paths and keys", "Paths a change touches only with the owner's go, and credential names a change adds only when its consent names them.",
    "sensitive.yml", Paths, <FactsSkeleton n={2} label={false} />],
  prices: ["Prices and budgets", "", "prices.yml", Prices, loading(MODEL_HEAD)],
  zones: ["Zones", "The places your agents run, and what each may hold: its credentials, where it may write, and whether it may push.",
    "zones.yml", Zones, loading(ZONE_HEAD)],
  words: ["Words", "Your team's own words for a command. Each counts exactly as its command, from the same people.", "lifecycle.yml", Words,
    <FactsSkeleton n={3} label={false} />],
  guides: ["Guides", "The guides your team lists, such as a design system or a testing guide, each with its starter files. Your folder keeps the list, and nothing reads it yet.",
    GUIDES, Guides, <FactsSkeleton n={3} label={false} />],
  connections: ["Connections", "How Mandately reads your board and your git provider. Tokens are never kept here: each comes from the environment, by name.",
    "connections.yml", Connections, <FactsSkeleton n={6} />],
} as const;

export default function Company({ view }: ScreenProps) {
  const rights = useRights();
  const sec = view.split(":")[2] || "people";
  const on = (sec in SECS ? sec : "people") as keyof typeof SECS;
  const read = useRead<CompanyRead>(on === "people" ? "/api/company" : "/api/company-" + on);
  const [ui, setUi] = React.useState<Opened>(() => HELD);
  const set = React.useCallback((f: (u: Opened) => Opened) => setUi((u) => (HELD = f(u))), []);
  const [title, lead, file, Drawn, shape] = SECS[on];
  const off = !rights.team || !rights.may(null);
  return (
    <Page kicker="Settings" title="Company" lead={LEAD} actions={read.data?.as_of ? <AsOf iso={read.data.as_of} /> : undefined}>
      <div className="co-main grid min-w-0 content-start gap-section">
        <ReadOnlySays />
        <Layers />
        <Section key={on} id={on} title={title} lead={lead} file={file}>
          <Part name={on} read={read} shape={shape}>
            {(d) => (
              <Ctx.Provider value={{ d, ui, set, off }}>
                <Drawn key={on === "people" ? d.files[file]?.hash /* a new file: the table's change starts over */ : on} />
                {d.read ? null : <Row className="end justify-end"><span data-co-local=""><NotRead /></span></Row>}
              </Ctx.Provider>
            )}
          </Part>
        </Section>
      </div>
    </Page>
  );
}
