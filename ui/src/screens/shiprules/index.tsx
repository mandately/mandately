// Flows · Ships (STK-3724; UI4 and UI30, the canvas's AppFlowsShips; edited in place, STK-4069): how merged work reaches
// users. The path (merged on main, the daily departure, a person's ship, the preflight, the deploy and the live check),
// the planes a change rides with whose word each needs, its deploy and its live check; Decide: the departure, the
// preflight and how long a deploy has; Connect: where deploys run; the trains on the ledger now; and the ship path's rows
// under Advanced: on the kit's Stages (STK-4287), one tab per stage under the arrows: Departure, A word, Before, Deploy,
// After. Each ship.yml value is a setting fed by the read's `settings`; a table's row opens its setting with
// Change, Add a plane is the setting on a new key, and a list's new row the setting of the row after its last. The
// departure's time, each class's ship and the deploy workflows are other screens', linked where they are changed. All
// from /api/flows-ships (cli/shiprules.py). Today's shiprules.js is the spec: its words and hooks are kept.
import * as React from "react";
import { Advanced, ColHead, DetailFact, DetailWide, Layer, ValueFrom, type From } from "@/kit/advanced";
import { Button } from "@/kit/controls";
import { EvidenceRow } from "@/kit/figures";
import { AppLink, useGo } from "@/kit/link";
import { NameFirst } from "@/kit/name-first";
import { ReadScreen, type Kept } from "@/kit/page";
import { Card, Hint, Label, NotRead, Row, type Rule, RuleCard, RuleRef, Says, Status, Table } from "@/kit/parts";
import { Who } from "@/kit/people";
import { Setting, type Op, type SettingProps, type Where } from "@/kit/setting";
import { Stages, type Stage, type StageCard } from "@/kit/stages";
import { klassName, useWhoOf } from "@/lib/flows";
import { useKept } from "@/lib/kept";
import { andList } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

const FILE = "ship.yml";
const NONE = "none set";
type Smoke = { workflow?: string | null; url?: string; status?: number; deploy?: string | null; repo?: string | null };
type Plane = { name: string; paths: string[]; unless: string[]; needs: string; word?: string | null; deploy?: string | null;
  environment?: string | null; live: Smoke[]; rule: Rule; from: { paths: From; needs: From; deploy: From } };
type Ships = Kept & {
  read: boolean; has: boolean; settings: Record<string, Where>; written: string[]; rights: string[];
  departure: { time: string | null; every: string; from: From };
  preflight: { runs: { name: string; run: string; limit_s: number; wait_min: number }[]; checks: string; from: { runs: From } };
  connect: { kind: string | null; workflows: { repo: string; workflow: string; environment?: string | null; from: From }[];
    environments: string[]; from: { workflows: From; environments: From } };
  smoke: Smoke[]; smoke_from: From; planes: Plane[]; planes_from: From;
  classes: { key: string; name: string; ship: string; from: From }[];
  now?: { waiting: number; trains: Record<string, number> };
  deploy: { from: { steps: From } };
  advanced: {
    owed: { every_min: number; tries: number } | null;
    trains: { table: string; rows: { when: string[]; then: string; why: string }[]; from: From }[]; trains_from: From;
    steps: { job: string; step?: string | null; is: string[]; miss: string }[];
    candidate: { deploy?: string | null; repo?: string | null; requests: boolean; verify?: string | null; wait_min: number }[];
    candidate_from: From; rules: Record<string, Rule>;
  };
  rules: Record<string, Rule>;
};

const LEAD = "How merged work reaches users: which plane a change rides, the checks before and after, and the daily departure.";
const live = (c: Smoke) => (c.workflow ? c.workflow : `${(c.url || "").replace(/^https?:\/\/[^/]+/, "") || "/"} ${c.status}`);
const flowsOf = (d: Ships) => [...new Set(d.connect.workflows.map((f) => f.workflow))];
const keyOf = (key: string[]) => JSON.stringify([FILE, ...key]);

export default function ShipRules(_: ScreenProps) {
  return <ReadScreen<Ships> route="/api/flows-ships" everywhere kicker="Flows" title="Ships" lead={LEAD}>{(d) => <ShipsRead d={d} />}</ReadScreen>;
}

// --- ship.yml edited in place (STK-4069) ----------------------------------------------------------------------------
// One key of ship.yml as the setting, from the answer the read carries; a key it lacks (a new plane) asks for its own,
// keyed by the file's version. A deploy workflow is picked from the git connection's, whose word from the rights.
function ShipSet({ d, at, ...opts }: { d: Ships; at: string[] } & Omit<SettingProps, "file" | "at">) {
  const flows = flowsOf(d), last = at[at.length - 1];
  const choices = { ...(flows.length ? { deploy: flows } : {}), needs: d.rights,
    ...(last === "deploy" && flows.length ? { "": flows } : last === "needs" ? { "": d.rights } : {}) };
  const version = Object.values(d.settings).find((w) => w.file === FILE)?.hash;
  return <Setting file={FILE} at={at} where={d.settings[keyOf(at)]} version={version} choices={choices} keep={`ships ${keyOf(at)}`} {...opts} />;
}

type Open = Record<string, true>;
// A table's row: Change opens its setting under the table, Close puts it away (what is typed stays until Discard).
function Change({ at, name, open, setOpen }: { at: string[]; name: string; open: Open; setOpen: (f: (o: Open) => Open) => void }) {
  const k = keyOf(at), on = !!open[k];
  return (
    <Button tone="ghost" startsChange className="fsh-ch" data-opens={`${FILE} ${at.join(".")}`} aria-expanded={on} aria-label={`${on ? "Close" : "Change"} ${name}`}
      onClick={() => setOpen((o) => { const n = { ...o }; if (on) delete n[k]; else n[k] = true; return n; })}>{on ? "Close" : "Change"}</Button>
  );
}
// The settings of a table's rows that Change opened, each in a card with its name.
function Opened({ d, at, name, open }: { d: Ships; at: string[]; name: (last: string) => string; open: Open }) {
  const keys = Object.keys(open).map((k) => (JSON.parse(k) as string[]).slice(1))
    .filter((key) => key.length === at.length + 1 && at.every((p, i) => key[i] === p));
  return <>{keys.map((key) => <Card key={key.join(".")} className="fsh-setting" data-fsh-open={key.join(".")}><ShipSet d={d} at={key} title={name(key[key.length - 1])} /></Card>)}</>;
}
// A new row of a list (a run, a live check, a step, a candidate): the setting of the row after its last, whose change
// sets the whole list with the new row at its end, or puts the list, or the block that holds it, where the file has none.
function Add({ d, at, label, title, adding, setAdding }: {
  d: Ships; at: string[]; label: string; title: string; adding: Record<string, string>; setAdding: (f: (a: Record<string, string>) => Record<string, string>) => void;
}) {
  const k = keyOf(at), list = d.written.includes(at.join("."));
  if (!(k in adding)) return <Button startsChange data-fsh-add={at.join(".")} onClick={() => setAdding((a) => ({ ...a, [k]: "" }))}>{label}</Button>;
  const rows: unknown[] = [];
  for (let i = 0; d.settings[keyOf([...at, String(i)])]?.value; i++) rows.push(d.settings[keyOf([...at, String(i)])].value);
  const ops = (v: unknown): Op[] => (v === null ? [] : list ? [{ op: "set", key: at, value: [...rows, v] }]
    : at.length === 1 || d.written.includes(at[0]) ? [{ op: "put", key: at, value: [v] }]
    : [{ op: "put", key: [at[0]], value: { [at[1]]: [v] } }]);
  return (
    <Card className="fsh-setting" data-fsh-new={at.join(".")}>
      <ShipSet d={d} at={[...at, String(rows.length)]} ops={ops} title={title} />
      <Row><Button tone="ghost" data-fsh-cancel="" onClick={() => setAdding((a) => { const n = { ...a }; delete n[k]; return n; })}>Cancel</Button></Row>
    </Card>
  );
}
// A new plane: its name first, then the setting on that new key, which opens as a pull request like any change.
function NewPlane({ d, adding, setAdding }: { d: Ships; adding: Record<string, string>; setAdding: (f: (a: Record<string, string>) => Record<string, string>) => void }) {
  const k = keyOf(["planes"]);
  if (!(k in adding)) return <Button startsChange data-fsh-add="planes" onClick={() => setAdding((a) => ({ ...a, [k]: "" }))}>Add a plane</Button>;
  return (
    <NameFirst id="fsh-new-plane" label="The new plane's name" placeholder="migrations" name={adding[k]} className="fsh-setting"
      inputClass="mono w-auto font-code text-code" onName={(n) => setAdding((a) => ({ ...a, [k]: n }))}
      onCancel={() => setAdding((a) => { const n = { ...a }; delete n[k]; return n; })}
      taken={(n) => (d.planes.some((p) => p.name === n) ? `A plane called ${n} is in ship.yml already: Change on its row changes it.` : null)}
      hooks={{ card: { "data-fsh-new": "planes" }, name: { "data-fsh-name": "" }, cancel: { "data-fsh-cancel": "" }, taken: { "data-fsh-taken": "" } }}>
      {(n) => <ShipSet d={d} at={["planes", n]} title={`Plane ${n}`} />}
    </NameFirst>
  );
}

type Keep = { open: Open; setOpen: (f: (o: Open) => Open) => void; adding: Record<string, string>; setAdding: (f: (a: Record<string, string>) => Record<string, string>) => void };

function ShipsRead({ d }: { d: Ships }) {
  const [open, setOpen] = useKept<Open>("ships open", {});
  const [adding, setAdding] = useKept<Record<string, string>>("ships adding", {});
  const keep: Keep = { open, setOpen, adding, setAdding };
  const runs = d.preflight.runs.map((r) => r.name);
  const n = d.read ? d.now : undefined;
  return (
    <Stages label="The ship path's stages" stages={stages(d, keep)} notRead={d.read ? undefined : { "data-fsh-local": "" }}
      warn={d.has ? null : <Status tone="warn" data-no-ship="">Your rules have no ship.yml, so a deploy waits for no plane, runs no preflight or live check, and has no time limit. A change here adds the file.</Status>}
      paths={[{ label: "The ship path", steps: [
        { kind: "Main", name: "Merged", sub: "on main", ev: n ? `${n.waiting} ${n.waiting === 1 ? "waits" : "wait"} for ship` : null },
        { kind: "Schedule", name: "Departure", sub: d.departure.time || NONE },
        { kind: "A word", name: "ship", sub: "a person's word" },
        { kind: "Before", name: "Preflight", sub: runs.length ? runs.join(", ") : d.preflight.checks === "required" ? "required checks" : NONE },
        { kind: "Deploy", name: "Deploy", sub: flowsOf(d).join(", ") || NONE, ev: n ? `${n.trains.riding || 0} riding now` : null },
        { kind: "After", name: "Live check", sub: d.smoke.length ? d.smoke.map(live).join(", ") : NONE }] }]}
      froms={[d.departure.from, d.preflight.from.runs, d.connect.from.workflows, d.smoke_from]} />
  );
}

// One tab per stage a person sets (Merged has nothing of its own), Departure the plain address: each the ship path's
// card with that stage's columns and rows, and on A word the planes after it.
function stages(d: Ships, keep: Keep): Stage[] {
  const card = (cols: React.ReactNode[], wide?: React.ReactNode): StageCard => ({ kind: "The ship path", name: "From main to users",
    about: "One ship puts every merged change of a train in front of users. Your rules decide each step.", files: [FILE, "schedule.yml", "connections.yml"], cols, wide });
  return [
    { value: "departure", label: "Departure", card: card([<><Layer kind="decide" /><Departure d={d} /></>]) },
    { value: "word", label: "A word", card: card([<><Layer kind="decide" /><WhoseShip d={d} /></>]), more: <Planes d={d} keep={keep} /> },
    { value: "before", label: "Before", card: card([<><Layer kind="decide" /><Around d={d} keys={[["preflight", "checks"], ["preflight", "in_flight"], ["preflight", "wait_min"]]}
      head={["Before", "What a deploy waits for"]} rules={[d.rules.preflight]} /></>], (
      <DetailWide className="fsh-sec" data-fsh-runs="">
        <Label>Preflight runs</Label>
        <Hint>Commands your own machine runs before a deploy starts. The deploy waits for each answer.</Hint>
        <List d={d} at={["preflight", "runs"]} head={["Name", "Command", "It may run", "The deploy waits"]} rows={d.preflight.runs}
          cells={(r) => [r.name, r.run, `${r.limit_s} s`, `${r.wait_min} min`]} name="Run" add="Add a run" title="A new run"
          none="No run of your own before a deploy." keep={keep} />
        <ValueFrom from={d.preflight.from.runs} />
      </DetailWide>
    )) },
    { value: "deploy", label: "Deploy", card: card([<><Layer kind="decide" /><Around d={d} keys={[["deploy", "within_min"], ["deploy", "recommend"]]}
      head={["Deploy", "How long a deploy has"]} rules={[d.rules.within, d.rules.recommend]} /></>, <><Layer kind="connect" /><Where d={d} /></>], (
      <>
        <DetailWide className="fsh-sec" data-fsh-owed="">
          <Label>What is owed</Label>
          <Hint data-owed="">{d.advanced.owed ? `An owed job runs again every ${d.advanced.owed.every_min} min, at most ${d.advanced.owed.tries} times.` : "An owed job is not run again."}</Hint>
          <ShipSet d={d} at={["deploy", "owed"]} />
          <RuleRef as="p" rule={d.advanced.rules.owed} />
        </DetailWide>
        <TrainsNow d={d} />
        <DetailWide><Core d={d} keep={keep} /></DetailWide>
      </>
    )) },
    { value: "after", label: "After", card: card([(
      <div className="fsh-sec grid min-w-0 gap-stack" data-fsh-checks="">
        <Label>Live checks</Label>
        <Hint>What is read once a deploy ends, to say its commit is live. A failed one asks what the deploy's failure recommends.</Hint>
        <List d={d} at={["smoke"]} head={["Check", "Status", "After"]} rows={d.smoke}
          cells={(c) => [c.workflow || c.url || "", c.workflow ? "-" : String(c.status), c.deploy || c.repo || "every deploy"]}
          name="Live check" add="Add a live check" title="A new live check" none="No live check: a deploy is live once it ends." keep={keep} />
        <ValueFrom from={d.smoke_from} /><RuleRef as="p" rule={d.rules.live} />
      </div>
    )]) },
  ];
}

// The planes: plane, paths, whose word, deploy and environment, live check (ship.yml `planes`); each row's Change opens
// its setting, and Add a plane is the setting on a new key.
function Planes({ d, keep }: { d: Ships; keep: Keep }) {
  const whoOf = useWhoOf();
  const whose = (p: Plane) => {
    if (p.needs === "alone") {
      const alone = d.classes.filter((c) => c.ship === "alone").map((c) => c.key);
      return { says: alone.length ? `Its class's ship; ${andList(alone)} ${alone.length === 1 ? "ships" : "ship"} alone` : "Its class's ship", people: [] as string[], agent: null };
    }
    const w = whoOf(p.needs);
    return { ...w, says: p.word ? `${w.says}, with ${p.word}` : w.says };
  };
  const add = <><Opened d={d} at={["planes"]} name={(n) => `Plane ${n}`} open={keep.open} /><Row><NewPlane d={d} adding={keep.adding} setAdding={keep.setAdding} /></Row></>;
  return (
    <section className="fsh-sec grid min-w-0 gap-stack" aria-label="Planes" data-planes="">
      <h2 className="m-0 text-heading">Planes</h2>
      <Hint>A change rides each plane its paths match. Its word comes before the ship.</Hint>
      {d.planes.length ? (
        <>
          <Table head={["Plane", "Paths", "Whose word", "Deploy", "Live check"]} caption="Planes">
            {d.planes.map((p) => {
              const w = whose(p);
              return (
                <tr key={p.name} data-plane={p.name}>
                  <td><div className="grid justify-items-start gap-inline"><span className="key font-code text-code">{p.name}</span><RuleRef rule={p.rule} />
                    <Change at={["planes", p.name]} name={`plane ${p.name}`} open={keep.open} setOpen={keep.setOpen} /></div></td>
                  <td><div className="grid gap-inline"><span className="chips flex flex-wrap gap-inline">{p.paths.map((x) => <code key={x}>{x}</code>)}</span>
                    {p.unless.length ? <Hint>{`Less ${p.unless.join(", ")}`}</Hint> : null}<ValueFrom from={p.from.paths} /></div></td>
                  <td data-whose=""><div className="grid gap-inline"><Row className="fp-who-l gap-inline">
                    {w.people.map((x) => <Who key={x} name={x} mark />)}{w.agent ? <Who name={w.agent} kind="agent" mark /> : null}
                    <Hint as="span">{w.says}</Hint></Row><ValueFrom from={p.from.needs} /></div></td>
                  <td data-deploy=""><div className="grid gap-inline"><span>{p.deploy ? `${p.deploy}${p.environment ? `, env=${p.environment}` : ""}` : "every deploy of its repository"}</span>
                    <ValueFrom from={p.from.deploy} /></div></td>
                  <td data-live=""><span>{p.live.length ? p.live.map(live).join(", ") : "-"}</span></td>
                </tr>
              );
            })}
          </Table>
          <RuleRef as="p" rule={d.rules.planes} />
        </>
      ) : (
        <>
          <Card><Hint data-no-planes="">No planes: every change rides its repository's deploy and waits only for its class's ship.</Hint></Card>
          <ValueFrom from={d.planes_from} />
        </>
      )}
      {add}
    </section>
  );
}

// Decide: the daily departure, a job of schedule.yml, linked where it is changed.
function Departure({ d }: { d: Ships }) {
  const dep = d.departure;
  return (
    <>
      <ColHead label="The daily departure" question="When one ask names everything merged" />
      <DetailFact label="At"><span data-departure="">{dep.time ? `${dep.time}, every ${dep.every}` : "No departure"}</span></DetailFact>
      <ValueFrom from={dep.from} />
      <Hint>{dep.time ? "One ask to the people who hold ship, naming the merged work that waits for it."
        : "Your schedule has no departure job, so nobody is asked at a set time."}</Hint>
      <Hint>Its time is a job of schedule.yml, changed on <AppLink to="/flows/loops" data-go-loops="">Flows · Loops</AppLink>.</Hint>
      <RuleRef as="p" rule={d.rules.departure} />
    </>
  );
}

// Decide: whose ship each class waits for, from Settings · Company, linked where it is changed.
function WhoseShip({ d }: { d: Ships }) {
  const whoOf = useWhoOf();
  return (
    <>
      <Label>Whose ship</Label>
      <div className="crows grid gap-gap" data-ship-by="">
        {d.classes.map((c) => {
          const w = c.ship === "alone" ? { says: "ships alone", people: [] as string[], agent: null } : whoOf(c.ship);
          return (
            <div key={c.key} className="fp-who grid min-w-0 gap-px" data-class={c.key}>
              <Row className="fp-who-l gap-inline">
                {w.people.map((x) => <Who key={x} name={x} mark />)}{w.agent ? <Who name={w.agent} kind="agent" mark /> : null}
                <Hint as="span">{`${klassName(c)}: ${w.says}`}</Hint>
              </Row>
              <ValueFrom from={c.from} />
            </div>
          );
        })}
      </div>
      <Hint>Each class's ship is changed on <AppLink to="/settings/company/classes" data-go-company="">Settings · Company</AppLink>.</Hint>
      <RuleRef as="p" rule={d.rules.holders} />
    </>
  );
}

// Decide: before a deploy (Before) or around it (Deploy), each a setting of ship.yml.
function Around({ d, keys, head, rules }: { d: Ships; keys: string[][]; head: [string, string]; rules: Rule[] }) {
  return (
    <>
      <ColHead label={head[0]} question={head[1]} />
      <div className="fsh-set grid gap-stack" data-fsh-settings="around">
        {keys.map((k) => <ShipSet key={k.join(".")} d={d} at={k} />)}
      </div>
      {rules.map((r) => <RuleRef key={`${r.file} ${r.key}`} as="p" rule={r} />)}
    </>
  );
}

// Connect: where deploys run (connections.yml `git`), changed on Settings · Integrations.
function Where({ d }: { d: Ships }) {
  const c = d.connect, flows = flowsOf(d);
  return (
    <>
      <ColHead label="Where deploys run" question="The workflow that deploys each repository" />
      <RuleCard data-connect="" name={c.kind === "github" ? "GitHub Actions" : c.kind || "No git connection"} codeFirst
        code={flows.join(", ") || "no deploy workflow"} says={`${flows.length} deploy ${flows.length === 1 ? "workflow" : "workflows"}`} />
      {flows.length ? null : <ValueFrom from={c.from.workflows} />}
      {c.workflows.map((f) => (
        <div key={`${f.repo} ${f.workflow}`} className="fsh-flow grid gap-px" data-workflow={f.workflow}>
          <Hint as="span">{`${f.repo}: ${f.workflow}${f.environment ? `, env=${f.environment}` : ""}`}</Hint><ValueFrom from={f.from} />
        </div>
      ))}
      <DetailFact label="Deploys count in"><span data-environments="">{andList(c.environments)}</span></DetailFact>
      <ValueFrom from={c.from.environments} />
      <Hint>A plane, a run or a check picks its deploy workflow from these, changed on <AppLink to="/settings/integrations" data-go-integrations="">Settings · Integrations</AppLink>.</Hint>
      <RuleRef as="p" rule={d.rules.deploy} />
    </>
  );
}

// A list of ship.yml as a table, each row with Change, then the settings Change opened and Add.
function List<T>({ d, at, head, rows, cells, name, add, title, none, keep }: {
  d: Ships; at: string[]; head: string[]; rows: T[]; cells: (r: T) => string[]; name: string; add: string; title: string; none: string; keep: Keep;
}) {
  return (
    <>
      {rows.length ? (
        <Table head={[...head, ""]} caption={name}>
          {rows.map((r, i) => (
            <tr key={i} data-fsh-row={`${at.join(".")}.${i}`}>
              {cells(r).map((v, j) => <td key={j} className={j ? undefined : "key font-code text-code"}>{v}</td>)}
              <td><Change at={[...at, String(i)]} name={`${name} ${i + 1}`} open={keep.open} setOpen={keep.setOpen} /></td>
            </tr>
          ))}
        </Table>
      ) : <Hint data-fsh-none={at.join(".")}>{none}</Hint>}
      <Opened d={d} at={at} name={(i) => `${name} ${Number(i) + 1}`} open={keep.open} />
      <Row><Add d={d} at={at} label={add} title={title} adding={keep.adding} setAdding={keep.setAdding} /></Row>
    </>
  );
}

// The trains on the ledger now, by state (lifecycle.yml `ship.states`), and what waits on main for a ship.
function TrainsNow({ d }: { d: Ships }) {
  const head = <Layer kind="ev">Trains now</Layer>;
  if (!d.read || !d.now) return <DetailWide className="ev-panel" data-trains-now="">{head}<NotRead /></DetailWide>;
  const t = d.now.trains;
  return (
    <DetailWide className="ev-panel" data-trains-now="">
      {head}
      <EvidenceRow facts={[...Object.keys(t).map((st) => [st.charAt(0).toUpperCase() + st.slice(1), String(t[st])] as const),
        ["Waiting for ship", String(d.now.waiting)] as const]} />
      <Says>See each train on <AppLink to="/work/ships" data-go="area:ships">Work · Ships</AppLink>.</Says>
      <Row><RuleRef rule={d.rules.states} /><RuleRef rule={d.rules.waiting} /></Row>
    </DetailWide>
  );
}

// Advanced: selection.yml's train tables, read-only, then the rest of ship.yml, each a setting. Edit rules opens ship.yml
// in Files.
function Core({ d, keep }: { d: Ships; keep: Keep }) {
  const go = useGo();
  const a = d.advanced;
  const yes = (v: boolean) => (v ? "yes" : "no");
  const kinds = Object.keys(d.settings).map((k) => (JSON.parse(k) as string[]).slice(1)).filter((k) => k.length === 3 && k[0] === "train" && k[1] === "kinds");
  return (
    <Advanced id="fsh-rows" title="the ship path's rows" sub="The train tables, read-only here, then the rest of ship.yml.">
      {() => (
        <>
          <Label>A train's own issue</Label>
          {a.trains.length ? a.trains.map((t) => (
            <div key={t.table} className="fsh-rows grid gap-gap" data-train-table={t.table}>
              <p className="strong m-0 font-semibold">{t.table}</p>
              <Table head={["When", "Then", "Why"]} caption={t.table}>
                {t.rows.map((r, i) => <tr key={i}><td className="key font-code text-code">{r.when.join(", ") || "always"}</td><td>{r.then}</td><td>{r.why}</td></tr>)}
              </Table>
              <ValueFrom from={t.from} />
            </div>
          )) : <><Hint data-no-trains="">Your selection.yml has no train tables, so a train has no issue of its own.</Hint><ValueFrom from={a.trains_from} /></>}
          <Hint>Read-only here: they are rows of selection.yml, changed in its rule tables.</Hint>
          <RuleRef as="p" rule={a.rules.trains} />
          <Label>What a deploy's run must show</Label>
          <List d={d} at={["deploy", "steps"]} head={["Job", "Step", "Passes on", "A miss means"]} rows={a.steps}
            cells={(r) => [r.job, r.step || "-", r.is.join(", "), r.miss]} name="Row" add="Add a row" title="A new row" none="Nothing beyond its conclusion." keep={keep} />
          <ValueFrom from={d.deploy.from.steps} />
          <Label>Release candidates</Label>
          <List d={d} at={["candidate"]} head={["Deploy", "Its requests' checks", "Its own check", "Waits"]} rows={a.candidate}
            cells={(c) => [c.deploy || c.repo || "every deploy", yes(c.requests), c.verify || "-", `${c.wait_min} min`]}
            name="Candidate" add="Add a candidate" title="A new candidate" none="No commit is checked on a test box before a deploy." keep={keep} />
          <ValueFrom from={a.candidate_from} /><RuleRef as="p" rule={a.rules.candidate} />
          <Label>The rest of ship.yml</Label>
          <div className="fsh-set grid gap-stack" data-fsh-settings="rest">
            <ShipSet d={d} at={["deploy", "conclusions"]} /><ShipSet d={d} at={["never_deploys"]} /><ShipSet d={d} at={["pin"]} />
            <ShipSet d={d} at={["asks_again"]} /><ShipSet d={d} at={["alone_wait_h"]} /><ShipSet d={d} at={["deploy", "nothing"]} title="A deploy that rolls nothing" />
          </div>
          <Label>A train's issue calls each deploy</Label>
          {kinds.length ? <div className="fsh-set grid gap-stack" data-fsh-settings="kinds">{kinds.map((k) => <ShipSet key={k.join(".")} d={d} at={k} title={`Word for ${k[2]}`} />)}</div>
            : <Hint data-fsh-none="train.kinds">By its workflow file: your git connection names no deploy workflow.</Hint>}
          <Row>
            <Button startsChange data-edit-file={FILE} onClick={() => go(`file:${FILE}`)}>Edit rules</Button>
            <Hint as="span">Opens ship.yml in Files, where a change is a pull request.</Hint>
          </Row>
        </>
      )}
    </Advanced>
  );
}
