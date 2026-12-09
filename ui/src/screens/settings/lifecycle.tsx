// lifecycle.yml's own tool on its page (admin.js `lifecycleTool`, `kindFlow`, `stateEditor`, `kindSettings`,
// `moreSettings`): each lifecycle's states in order with who holds the work, its due time and the board statuses or
// events that lead to it; the state chosen changed beside them; a lifecycle's other settings and the file's others in
// the rules form. Every change is the page's model, saved after the check as the page's one change (file.tsx).
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { Button, Checkbox, Input, NativeSelect, Segmented } from "@/kit/controls";
import { RulesForm, type Starts } from "@/kit/json-editor";
import { useTab } from "@/kit/page";
import { Card, Chip, Hint, Label, Tabs } from "@/kit/parts";
import { cn } from "@/lib/cn";
import { fromForm, isObj, orderLike, type Obj } from "@/lib/rules-form";
import { Value } from "./file-parts";

export type Pick = { kind: string; state: string };
type Kind = Obj & { states: Record<string, Obj | null>; start?: string; done?: string; board_status?: Record<string, string>;
  events?: Record<string, string> };

const OWNERS = [["owner", "the owner"], ["team", "the team"], ["assignee", "the assignee"], ["reviewer", "the reviewer"]] as const;
const OWNER_WORDS: Record<string, string> = Object.fromEntries(OWNERS);
/** The flow and the state editor's keys: a lifecycle's other settings are the rest. */
const KIND_DRAWN = ["states", "board_status", "events", "start", "done"];

export type ToolProps = {
  model: Obj; orig: Obj; schema: Obj | null; pick: Pick | null; onPick: (p: Pick) => void;
  /** a change to the model: `fn` changes a copy of it in place */
  change: (fn: (model: Obj) => void, pick?: Pick | null) => void;
  /** a form's change, the model it makes from the model now */
  formChange: (fn: (model: Obj) => Obj) => void;
  /** the file as opened and each Discard: a new one draws every part afresh */
  starts: Starts; flushes: Set<() => void>; gen: string; may: boolean;
};

export const kindsOf = (m: Obj) => Object.keys(m).filter((k) => isObj(m[k]) && isObj((m[k] as Obj).states));

/** The state chosen, or the first lifecycle's start where none is (or it is gone). */
export function pickIn(m: Obj, pick: Pick | null): Pick | null {
  const kinds = kindsOf(m);
  if (pick && kinds.includes(pick.kind) && pick.state in (m[pick.kind] as Kind).states) return pick;
  const k = pick && kinds.includes(pick.kind) ? pick.kind : kinds[0];
  if (!k) return null;
  const v = m[k] as Kind;
  return { kind: k, state: v.start || Object.keys(v.states)[0] };
}

export function LifecycleTool(p: ToolProps) {
  const m = p.model, kinds = kindsOf(m);
  // the lifecycle shown is in the page's address beside its tab (`?lifecycle=`, the first lifecycle the plain one:
  // STK-4287's final sweep), the state chosen in it the page's
  const [shown, show] = useTab(kinds.map((k) => ({ value: k })), "lifecycle");
  const pick = pickIn(m, !shown || p.pick?.kind === shown ? p.pick : { kind: shown, state: "" }), kind = pick?.kind;
  return (
    <>
      {kinds.length > 1 && kind ? (
        <Tabs label="Which lifecycle" value={kind} tabs={kinds.map((k) => ({ value: k, label: `The ${k}` }))}
          onValueChange={(k) => { const v = m[k] as Kind; show(k); p.onPick({ kind: k, state: v.start || Object.keys(v.states)[0] }); }} />
      ) : null}
      {kind && pick ? (
        <div className="tool grid min-w-0 items-start gap-card roomy:grid-cols-[minmax(0,1fr)_var(--role-size-menu)]">
          <KindFlow kind={kind} v={m[kind] as Kind} pick={pick} onPick={p.onPick} />
          <StateEditor key={`${kind} ${pick.state} ${p.gen}`} {...p} kind={kind} name={pick.state} />
        </div>
      ) : null}
      {kind ? <KindSettings key={`${kind} ${p.gen}`} {...p} kind={kind} /> : null}
      <MoreSettings key={p.gen} {...p} kinds={kinds} />
    </>
  );
}

/** Which board statuses (a request) or events (a change) lead to each state. */
function leadsTo(v: Kind): Record<string, string[]> {
  const map = isObj(v.board_status) ? v.board_status : isObj(v.events) ? v.events : {};
  const by: Record<string, string[]> = {};
  for (const [from, state] of Object.entries(map)) (by[state] ||= []).push(from);
  return by;
}

function KindFlow({ kind, v, pick, onPick }: { kind: string; v: Kind; pick: Pick; onPick: (p: Pick) => void }) {
  const states = Object.entries(v.states).map(([n, st]) => [n, isObj(st) ? st : {}] as const);
  const by = leadsTo(v);
  const card = ([name, st]: readonly [string, Obj]) => {
    const picked = pick.kind === kind && pick.state === name;
    const end = !!st.terminal, start = name === v.start;
    const part = start ? "work starts here" : name === v.done ? "means done" : end ? "ends the work" : "";
    return (
      <button key={name} type="button" aria-pressed={picked ? "true" : "false"} onClick={() => onPick({ kind, state: name })}
        className={cn("state grid w-[calc(var(--role-size-number)*1.5)] max-w-full min-w-0 cursor-pointer content-start gap-inline rounded-card border border-solid bg-card p-gap text-left font-text text-text",
          end ? "end border-dashed border-border" : start ? "start border-accent" : "border-border", picked && "picked outline-2 outline-solid outline-accent",
          "hovered:border-text")}>
        <span className="n font-semibold [overflow-wrap:anywhere]">{name}</span>
        <span className="owner text-small font-medium text-accent">{st.owner ? OWNER_WORDS[String(st.owner)] || String(st.owner) : "nobody holds it"}</span>
        <span className="o text-small text-muted">{st.timeout_h !== undefined ? `due within ${String(st.timeout_h)} h` : "no due time"}</span>
        <span className="o part text-small font-medium text-accent">{part || " "}</span>
        <span className="from flex min-w-0 flex-wrap gap-inline">{(by[name] || []).map((b) => <Chip key={b}>{b}</Chip>)}</span>
      </button>
    );
  };
  const moving = states.filter(([, st]) => !st.terminal), ends = states.filter(([, st]) => st.terminal);
  const lead = isObj(v.board_status) ? "Each state in order, with the board statuses that mean it. The ends come last. Choose a state to change it."
    : isObj(v.events) ? "Each state in order, with the events that move a change into it. The ends come last. Choose a state to change it."
      : "Choose a state to change it.";
  return (
    <Card className="min-w-0">
      <p className="note m-0 text-muted">{lead}</p>
      <div className="flow flex min-w-0 flex-wrap items-stretch gap-gap">
        {moving.map((st, i) => (
          <React.Fragment key={st[0]}>
            {i ? <span className="arrow self-center text-muted" aria-hidden="true">→</span> : null}
            {card(st)}
          </React.Fragment>
        ))}
        {ends.length ? <span className="divider w-px self-stretch bg-border" aria-hidden="true" /> : null}
        {ends.map(card)}
      </div>
    </Card>
  );
}

/** A state's keys in the order the files write them. */
function reorder(st: Obj): Obj {
  const out: Obj = {};
  for (const k of ["owner", "timeout_h", "terminal"]) if (k in st) out[k] = st[k];
  for (const k of Object.keys(st)) if (!(k in out)) out[k] = st[k];
  return out;
}

const Sec = ({ title, children, className }: { title?: string; children: React.ReactNode; className?: string }) => (
  <div className={cn("psec grid gap-stack border-0 border-b border-solid border-border p-card last:border-b-0", className)}>
    {title ? <h4 className="m-0 text-small font-semibold">{title}</h4> : null}
    {children}
  </div>
);

function StateEditor({ model, kind, name, change, may }: ToolProps & { kind: string; name: string }) {
  const v = model[kind] as Kind, st = isObj(v.states[name]) ? (v.states[name] as Obj) : {};
  const at = (m: Obj) => m[kind] as Kind;
  const put = (m: Obj, patch: Obj) => {
    const s2: Obj = { ...st, ...patch };
    for (const k of Object.keys(s2)) if (s2[k] === undefined) delete s2[k];
    at(m).states[name] = reorder(s2);
  };
  const map = isObj(v.board_status) ? "board_status" : isObj(v.events) ? "events" : null;
  const owner = st.owner ? String(st.owner) : "";
  const owners: [string, string][] = [["", "nobody"], ...OWNERS.map(([k, l]) => [k, l] as [string, string]),
    ...(owner && !OWNER_WORDS[owner] ? [[owner, `the ${owner} role`] as [string, string]] : [])];

  // Its part in the flow: one choice. Start and done are one state each; any number of states may end the work.
  const now = v.start === name ? "start" : v.done === name ? "done" : st.terminal ? "end" : "step";
  const parts: [string, string][] = [["step", "A step on the way"], ...("start" in v ? [["start", "Work starts here"] as [string, string]] : []),
    ...("done" in v ? [["done", "Means done"] as [string, string]] : []), ["end", "Ends the work"]];
  const choose = (to: string) => change((m) => {
    if (to === "start") { at(m).start = name; put(m, { terminal: undefined }); }
    else if (to === "done") { at(m).done = name; put(m, { terminal: true }); }
    else if (to === "end") put(m, { terminal: true });
    else put(m, { terminal: undefined });
  });
  const fixed = now === "start" || now === "done";

  const used = v.start === name || v.done === name || (!!map && Object.values(v[map] as Record<string, string>).includes(name));
  const newName = React.useRef<HTMLInputElement>(null);
  const add = () => {
    const box = newName.current;
    if (!box) return;
    const n = (box.value || "").trim().toLowerCase().replace(/[^a-z0-9_]/g, "_");
    if (!n || n in v.states) { box.setCustomValidity(n ? "That state is there already." : "Name the state."); box.reportValidity(); return; }
    const keys = Object.keys(v.states), after = keys.indexOf(name) + 1;
    change((m) => {
      const states: Record<string, Obj | null> = {};
      keys.slice(0, after).forEach((k) => { states[k] = at(m).states[k]; });
      states[n] = st.owner && !st.terminal ? { owner: st.owner } : {};
      keys.slice(after).forEach((k) => { states[k] = at(m).states[k]; });
      at(m).states = states;
    }, { kind, state: n });
  };
  return (
    <aside className="card editor grid min-w-0 content-start overflow-hidden rounded-card border border-solid border-border bg-card" aria-label={`The state ${name}`}>
      <div className="editor-h grid gap-inline border-0 border-b border-solid border-border px-card pt-card pb-gap">
        <Label as="span" className="k">{`The ${kind}`}</Label>
        <h3 className="state-name m-0 font-text text-subheading font-semibold [overflow-wrap:anywhere]">{name}</h3>
      </div>
      <Sec title="The state">
        <label className="field grid min-w-0 gap-inline text-small">
          <span>Who holds the work here</span>
          <NativeSelect options={owners} value={owner} disabled={!may}
            onChange={(e) => { const o = e.target.value; change((m) => put(m, { owner: o || undefined })); }} />
        </label>
        <label className="field grid min-w-0 gap-inline text-small">
          <span>Due within, hours</span>
          <Input type="number" min="0" step="0.5" inputMode="decimal" placeholder="no due time" disabled={!may}
            defaultValue={st.timeout_h === undefined || st.timeout_h === null ? "" : String(st.timeout_h)}
            onChange={(e) => { const t = e.target.value, x = parseFloat(t); change((m) => put(m, { timeout_h: t === "" || isNaN(x) ? undefined : x })); }} />
        </label>
      </Sec>
      <Sec title="Its part in the flow">
        <Segmented label="Its part in the flow" options={parts} value={now} readOnly={fixed} disabled={!may} onPick={choose} />
        {fixed ? <Hint>{`Each lifecycle has one state where work starts and one that means done. To move it, choose "${now === "start" ? "Work starts here" : "Means done"}" on another state.`}</Hint> : null}
      </Sec>
      {map ? (
        <Sec title={map === "board_status" ? "Board statuses that mean it" : "Events that move a change here"}>
          <ul className="leads m-0 grid list-none gap-inline p-0">
            {Object.entries(v[map] as Record<string, string>).map(([from, to]) => (
              <li key={from}>
                <Checkbox checked={to === name} disabled={to === name || !may}
                  onChange={(e) => { if (e.target.checked) change((m) => { (at(m)[map] as Record<string, string>)[from] = name; }); }}
                  label={<span className="flex min-w-0 flex-wrap items-center gap-gap"><span className="mono font-code text-code">{from}</span>
                    <span className="quiet text-small text-muted">{to === name ? "" : `now ${to}`}</span></span>} />
              </li>
            ))}
          </ul>
          <Hint>Each one means one state. Tick it here to move it from the state it means now.</Hint>
        </Sec>
      ) : null}
      <Sec title="Add a state after this one">
        <div className="row add flex min-w-0 flex-wrap items-center gap-gap">
          <Input ref={newName} type="text" placeholder="its name" aria-label="The new state's name" className="w-auto grow" disabled={!may}
            onInput={(e) => e.currentTarget.setCustomValidity("")}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
          <Button startsChange onClick={add}>Add</Button>
        </div>
      </Sec>
      <Sec className="danger-zone bg-page">
        <Button tone="danger" startsChange disabled={used} onClick={() => change((m) => { delete at(m).states[name]; }, null)}>Remove this state</Button>
        {used ? <Hint>A state that work starts in, that means done, or that a board status or event points to stays. Move those first.</Hint> : null}
      </Sec>
    </aside>
  );
}

/** A lifecycle's own settings beside its states (a request's `changes` and `merged`, a change's `unstarted_after_min`,
 *  who a run's end wakes), drawn by the rules form like the file's other settings (STK-3325). */
function KindSettings({ model, orig, schema, kind, starts, flushes, formChange, may }: ToolProps & { kind: string }) {
  const ks = isObj(schema?.properties) ? (schema!.properties as Obj)[kind] : null;
  const props = isObj(ks) && isObj(ks.properties) ? Object.fromEntries(Object.entries(ks.properties).filter(([k]) => !KIND_DRAWN.includes(k))) : {};
  if (!Object.keys(props).length) return null;
  const sub = { type: "object", title: " ", properties: props };
  const pick = (o: unknown) => (isObj(o) ? Object.fromEntries(Object.entries(o).filter(([k]) => k in props)) : {});
  return (
    <Card className="form-card" data-kind-settings={kind}>
      <h3 className="m-0 text-subheading">{`The ${kind}'s other settings`}</h3>
      <RulesForm schema={sub} doc={pick(model[kind])} name={`kind:${kind}`} starts={starts} flushes={flushes} disabled={!may}
        onChange={(val, start) => formChange((m) => {
          const next = fromForm(val, sub, pick(orig[kind]), start) as Obj;
          const rest = Object.fromEntries(Object.entries(m[kind] as Obj).filter(([k]) => !(k in props)));
          return { ...m, [kind]: orderLike(orig[kind], { ...rest, ...next }) };
        })} />
    </Card>
  );
}

/** The lifecycle file's other settings (how a fix and an ask are marked, the team's own words), in the rules form. */
function MoreSettings({ model, orig, schema, kinds, starts, flushes, formChange, may }: ToolProps & { kinds: string[] }) {
  const keys = Object.keys(model).filter((k) => !kinds.includes(k) && k !== "format");
  if (!keys.length) return null;
  if (!schema || !isObj(schema.properties)) {
    return (
      <Fold id="lifecycle more" title="More settings" hooks={{ "data-more-settings": "lifecycle.yml" }}>
        {() => <Card><Value v={Object.fromEntries(keys.map((k) => [k, model[k]]))} /></Card>}
      </Fold>
    );
  }
  const props = Object.fromEntries(Object.entries(schema.properties).filter(([k]) => !kinds.includes(k) && k !== "format"));
  const sub = { type: "object", title: " ", properties: props };
  const pick = (o: unknown) => (isObj(o) ? Object.fromEntries(Object.entries(o).filter(([k]) => k in props)) : {});
  // folded at rest (STK-4287's final sweep): the rest of the file, rarely changed
  return (
    <Fold id="lifecycle more" title="More settings" hooks={{ "data-more-settings": "lifecycle.yml" }}>
      {() => (
        <Card className="form-card">
          <RulesForm schema={sub} doc={pick(model)} name="more" starts={starts} flushes={flushes} disabled={!may}
            onChange={(val, start) => formChange((m) => {
              const next = fromForm(val, sub, pick(orig), start) as Obj;
              const rest = Object.fromEntries(Object.entries(m).filter(([k]) => !(k in props)));
              return orderLike(orig, { ...rest, ...next }) as Obj;
            })} />
        </Card>
      )}
    </Fold>
  );
}

