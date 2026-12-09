// Work > Starting (STK-5188's design, after the canvas's AppStarting): released work, in the order your rules start it.
// A hold, a stop or a pause, and a window that is shut, each say so on top, a hold with Release as a person's word. Then
// a line of numbers: the released requests, those that hold a slot, those that wait on a person (a filter), and the work
// in progress and expedite against their limits. Then each role's slots as a meter, in use of its capacity, a role that
// runs over its capacity drawn past it, with the window work starts in and the rules each number reads. Then one list of
// the released requests in groups by what each waits on: with an agent, a person or a rule, and for work that waits on
// no agent what it waits on now (a date, a merge or a ship, an outside party, its quiet time or nothing), each of those
// while it holds a row or the address names it. The address's `?waits=` opens its group and folds the others. A row is
// one line, its key and title, its class, its holder, how long it has waited and what it waits for; its chevron opens
// why, the rule that decides it with its file, and its links; one that waits on nothing links the finding that names
// it. Everything comes from /api/starting (cli/starting.py), read from the ledger as of the time it says; mand admin
// with no stack says it is not read.
import { ReadScreen, type Kept } from "@/kit/page";
import { Banner, Chip, Hint, IssueRef, Label, Row, RuleRef, RuleRefs, type Rule } from "@/kit/parts";
import { Groups, OpenRow, Summary, type Figure, type Group } from "@/kit/groups";
import { AppLink, FileLink } from "@/kit/link";
import { Who } from "@/kit/people";
import { ClassLetter, ColumnHeads, NoneHere, since, useWaits } from "@/kit/waits";
import { Word } from "@/kit/word";
import { cn } from "@/lib/cn";
import { findingPath } from "@/lib/findings";
import { useRights } from "@/lib/rights";
import { andList, clockOf, clockOrDay, dayOf, pluralOf } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type WhyRule = Rule & { why?: string | null };
type Slot = { role: string; agent: string; n: number; of: number; holders: { key: string; request?: string | null; how?: string }[];
  rule?: WhyRule; set?: { by: string; at: string } | null; file_n?: number };
type Win = { open: boolean; next?: string | null; days: string[]; windows: { from: string; to: string }[]; timezone?: string | null;
  expedite: { n: number; of: number }; wip?: { n: number; of: number } | null; split?: string | null;
  split_set?: { by: string; at: string } | null; rules: { windows?: WhyRule; expedite?: WhyRule; wip?: WhyRule; split?: WhyRule } };
type StartRow = { key: string; title?: string | null; impact: string; class_name: string; place: string; waits_on: string;
  holds?: boolean; at?: string | null; who?: { name: string; kind: "person" | "agent" } | null; why: string; rule?: WhyRule;
  finding?: string | null };
type Data = Kept & {
  hold?: { by: string; at: string; issue?: string | null; said_at?: string | null; rule?: WhyRule } | null;
  mode?: { mode: string; until?: string | null; by: string; at: string; rule?: WhyRule } | null;
  window?: Win | null; slots: Slot[]; rows: StartRow[]; counts: Record<string, number>; nothing_waits?: boolean; more?: number;
};

// The groups, in the order of the list, each with its words and what it says while it holds no row. Each is drawn while
// it holds a row, or while the address names it (kit/groups.tsx); after the first three, what work that waits on no
// agent waits on now (cli/starting.py `FILTERS`).
const GROUPS: readonly (readonly [string, string, string])[] = [
  ["agent", "With an agent", "Nothing waits on an agent."], ["person", "Waits on a person", "Nothing waits on a person."],
  ["rule", "Held by a rule", "Nothing is held by a rule."], ["date", "Waits on a date", "Nothing waits on a date."],
  ["live", "Waits on a merge or a ship", "Nothing waits on a merge or a ship."],
  ["outside", "Waits outside", "Nothing waits on an outside party."], ["quiet", "In its quiet time", "Nothing is in its quiet time."],
  ["none", "Waits on nothing", "Every request that waits has something it waits on."]];
const KEYS = GROUPS.map(([k]) => k);
const DAYS = [["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"], ["fri", "Friday"],
  ["sat", "Saturday"], ["sun", "Sunday"]] as const;
// The columns of a row's line on a wide screen; on a phone the class and how long show, under the key and title.
const COLS = { klass: "w-control", holder: "w-number truncate", age: "wide:w-[calc(var(--spacing-control)*1.5)] wide:text-right", next: "w-menu truncate" };

// The rule a row reads, with its file, and why where the read says it: `selection.yml admit row 11: ...`.
const StRule = ({ r }: { r?: WhyRule | null }) => <RuleRef rule={r} said={r?.why || undefined} sep=": " />;

const at = (iso?: string | null) => clockOrDay(iso, { month: "short" }, " ");

// What a row waits for, as its line says it: its why without the words every row that gave its slot up shares.
const nextOf = (why: string) => why.replace(/^Gave its slot up while its work waits on no agent: /, "")
  .replace(/^every sub-issue waits: /, "Sub-issues wait: ").replace(/\.$/, "");

export default function Starting(_: ScreenProps) {
  const [filter, setFilter] = useWaits(KEYS);
  return (
    <ReadScreen<Data> route="/api/starting" kicker="Work" title="Starting" localLead="Released work, in the order your rules start it."
      lead="Released work, in the order your rules start it. Each row names the rule that decides it, so a wait always has a reason."
      hook="starting" className="starting" again="starting-read" skeleton={6}>
      {(d) => (
        <>
          {d.hold ? <Hold hold={d.hold} /> : null}
          {d.mode ? (
            <Banner tone="warn" data-mode={d.mode.mode} aria-label="Mode"
              title={d.mode.mode === "stop" ? "Stopped: nothing starts, expedite work included." : `Paused${d.mode.until ? ` until ${at(d.mode.until)}` : ""}: only expedite work starts.`}>
              <Hint small={false}>{d.mode.by} said {d.mode.mode} at {at(d.mode.at)}. It lasts until someone says resume.</Hint>
              <StRule r={d.mode.rule} />
            </Banner>
          ) : null}
          {d.window && !d.window.open ? (
            <Banner quiet data-shut="" aria-label="Outside the window" title="Outside the window.">
              <Hint small={false} data-opens="">{d.window.next ? `Work starts again at ${clockOf(d.window.next)} ${dayOf(d.window.next, { day: undefined, month: undefined, weekday: "long" })}, as your window rule says.`
                : "No window opens in the next week, as your window rules say."}</Hint>
              <StRule r={d.window.rules.windows} />
            </Banner>
          ) : null}
          <Numbers d={d} filter={filter} onFilter={setFilter} />
          <Slots d={d} />
          <List d={d} filter={filter} />
        </>
      )}
    </ReadScreen>
  );
}

function Hold({ hold }: { hold: NonNullable<Data["hold"]> }) {
  const rights = useRights();
  return (
    <Banner tone="warn" className="st-hold" data-hold="" aria-label="Hold stands" title="Hold stands: agents get no new items.">
      <Hint small={false}>{hold.by} said hold at {at(hold.at)}. Every row waits until someone says release.</Hint>
      {hold.issue ? <Word word="release" label="Release" target={hold.issue} does="Agents get new items again." issue={hold.issue}
        text="release" primary right={rights.rightOf("release")} said={hold.said_at} keep="starting hold" /> : null}
      <StRule r={hold.rule} />
    </Banner>
  );
}

// The line of numbers: the released requests, those that hold a slot, those that wait on a person (its group's filter),
// and the work in progress and expedite against their limits.
function Numbers({ d, filter, onFilter }: { d: Data; filter: string | null; onFilter: (f: string | null) => void }) {
  const all = d.counts.all ?? d.rows.length, held = d.rows.filter((r) => r.holds).length, person = d.counts.person || 0;
  const w = d.window;
  const figures: Figure[] = [
    { n: all, words: all === 1 ? "released item" : "released items", hooks: { "data-fig": "all" } },
    { n: held, words: held === 1 ? "holds a slot" : "hold a slot", hooks: { "data-fig": "holds" } },
    { n: person, words: person === 1 ? "waits on a person" : "wait on a person", filter: "person", tone: person ? "warn" : undefined,
      hooks: { "data-fig": "person" } },
    ...(w?.wip ? [{ n: `${w.wip.n} of ${w.wip.of}`, words: "in progress", hooks: { "data-fig": "wip" } }] : []),
    ...(w ? [{ n: `${w.expedite.n} of ${w.expedite.of}`, words: "expedite", hooks: { "data-fig": "expedite" } }] : []),
  ];
  return <Summary figures={figures} value={filter} onFilter={onFilter} className="st-numbers" aria-label="Released work in numbers" />;
}

// The window work starts in, as one sentence: its days, its hours in its time zone, and the split.
function windowSays(w: Win): string {
  const on = DAYS.filter(([k]) => w.days.includes(k)).map(([, name]) => name);
  const days = on.length === 7 ? "every day" : on.join() === "Monday,Tuesday,Wednesday,Thursday,Friday" ? "Monday to Friday" : andList(on);
  const hours = !w.windows.length || w.windows.every((x) => x.from === "00:00" && x.to === "24:00") ? "all day"
    : w.windows.map((x) => `${x.from} to ${x.to}`).join(", ");
  return `Window open ${days}, ${hours}${w.timezone ? `, ${w.timezone}` : ""}.${w.split ? ` Split ${w.split}.` : ""}`;
}

// Each role's slots now as a meter: a cell per slot, filled while held, and one past the capacity for each slot a role
// holds over it; the items that hold them, and a capacity word that stands, under its meter. The window and the rule
// each number reads, under them all.
function Slots({ d }: { d: Data }) {
  const w = d.window;
  const words = d.slots.some((s) => s.set);
  const slots = d.slots.slice().sort((a, b) => Number(b.n > 0) - Number(a.n > 0) || a.role.localeCompare(b.role));
  const over = slots.filter((s) => s.n > s.of).map((s) => `${s.role} runs ${s.n - s.of} over its ${s.of}.`);
  const files = slots.filter((s) => !s.set).map((s) => s.rule).filter((r): r is WhyRule => !!r);
  const shared = files.length && files.every((r) => r.file.startsWith("roles/") && r.key === "capacity") ? { file: "roles/*.md", key: "capacity" } : null;
  return (
    <section className="st-slots grid min-w-0 gap-stack rounded-card border border-solid border-border bg-card p-card wide:px-card-wide"
      aria-label="Slots now" data-window={w ? (w.open ? "open" : "shut") : "none"}>
      <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-card gap-y-inline">
        <h2 className="m-0 [font:inherit]"><Label as="span">Slots now</Label></h2>
        {w ? <Hint as="span" data-window-says="">{windowSays(w)}</Hint>
          : <Hint as="span" data-window-says="">Your rules set no window, so work starts whenever an agent has a free slot.</Hint>}
      </div>
      {slots.length ? (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(var(--container-tile-small),1fr))] gap-x-card-wide gap-y-stack">
          {slots.map((s) => <SlotMeter key={s.role} s={s} />)}
        </div>
      ) : <Hint>No role in your rules takes items, so no agent holds a slot.</Hint>}
      {w?.split_set ? <Hint data-split-set="">{w.split_set.by} said split {w.split} at {at(w.split_set.at)}, in place of the split your rules set.</Hint> : null}
      <Hint data-slots-from="">{words
        ? "From each role file, or the capacity word on your control issue where one stands; capacity is a control on Overview."
        : "From each role file's capacity; capacity is a control on Overview."}{over.length ? ` ${over.join(" ")}` : ""}</Hint>
      <RuleRefs className="st-rules" rules={[shared, ...(w ? [w.rules.windows, w.rules.expedite, w.wip ? w.rules.wip : null,
        w.split ? w.rules.split : null] : [{ file: "selection.yml", key: "admit" }])]} />
    </section>
  );
}

function SlotMeter({ s }: { s: Slot }) {
  const over = Math.max(0, s.n - s.of);
  const says = `${s.role}: ${s.n} of ${s.of} slots in use${over ? `, ${over} over its capacity` : ""}`;
  return (
    <div className="st-slot grid min-w-0 content-start gap-inline" data-slot={s.role} data-rule={s.rule ? `${s.rule.file} ${s.rule.key}` : undefined}>
      <div className="flex min-w-0 items-baseline justify-between gap-gap text-small">
        <span className={cn("st-role min-w-0 truncate font-semibold", !s.n && "text-muted")}>{s.role}</span>
        <span className={cn("shrink-0 tabular-nums", over ? "text-warning" : "text-muted")} data-slot-n="">{s.n} of {s.of}{over ? `, ${over} over` : ""}</span>
      </div>
      <span className="st-cells flex h-gap gap-inline" role="img" aria-label={says}>
        {Array.from({ length: Math.max(s.of, s.n) }, (_, i) => (
          <i key={i} className={cn("st-cell block min-w-0 flex-1 rounded-control border border-solid",
            i < Math.min(s.n, s.of) ? "on border-accent bg-accent" : i < s.of ? "border-muted bg-transparent" : "over border-dashed border-warning bg-transparent")} />
        ))}
      </span>
      {s.holders.length ? (
        <span className="chips st-holds flex min-w-0 flex-wrap gap-inline">
          {s.holders.map((x) => <Chip key={x.key} title={x.how} data-holder={x.key}>{x.request ? `${x.key} of ${x.request}` : x.key}</Chip>)}
        </span>
      ) : null}
      {s.set ? <><Hint as="span" data-slot-set="">Set by {s.set.by} at {at(s.set.at)}; its role file says {s.file_n}.</Hint><StRule r={s.rule} /></> : null}
    </div>
  );
}

// The list: the released requests in their groups, in the order your rules start them.
function List({ d, filter }: { d: Data; filter: string | null }) {
  if (!d.rows.length) return <Hint className="st-none" data-none="all">Nothing waits to start: no released request is open.</Hint>;
  const groups: Group[] = GROUPS.map(([k, name, none]) => {          // a group that holds none is the kit's to leave out
    const rows = d.rows.filter((r) => r.waits_on === k);
    const held = rows.filter((r) => r.holds).length;
    return { key: k, name, count: d.counts[k] ?? rows.length, folded: !rows.length,
      says: <span className="hidden wide:inline">{held ? `${held} ${held === 1 ? "holds a slot" : "hold a slot"}` : "none holds a slot"}</span>,
      hooks: { "data-waits-group": k },
      children: rows.length ? rows.map((r) => <StartingRow key={r.key} r={r} />) : <NoneHere data-none={k}>{none}</NoneHere> };
  });
  return (
    <>
      {d.nothing_waits ? <p className="st-none m-0" data-nothing-waits="">Nothing waits to start: every released request is in progress.</p> : null}
      <Groups label="Released work" scope="starting" groups={groups} only={filter} className="st-list"
        head={<ColumnHeads lead="Item" columns={[{ head: "Class", className: COLS.klass }, { head: "Holder", className: COLS.holder },
          { head: "Waiting", className: COLS.age }, { head: "Next", className: COLS.next }]} />} />
      {d.more ? <Hint>{pluralOf(d.more, "more request", "more requests")} after these.</Hint> : null}
    </>
  );
}

// A term beside a person's or an agent's circle: centred on the circle's line, not at its top.
const WHO_DT = "flex min-h-control items-center self-start text-muted";

function StartingRow({ r }: { r: StartRow }) {
  const age = since(r.at);
  const holder = r.holds && r.who ? r.who.name : "No slot";
  return (
    <OpenRow id={r.key} label={`${r.key}'s reason`} className="st-row" data-place={r.place} data-waits-on={r.waits_on}
      lead={<><IssueRef issue={r.key} className="shrink-0 font-medium" />{r.title ? <span className="st-title min-w-0 truncate">{r.title}</span> : null}</>}
      meta={<>
        <ClassLetter letter={r.impact} name={r.class_name} className={COLS.klass} />
        <span className={cn("hidden wide:block", COLS.holder, r.holds ? "text-text" : "text-muted")} data-holder-says="">{holder}</span>
        <span className={cn("tabular-nums", COLS.age)} data-age="">{age}</span>
        <span className={cn("hidden text-text wide:block", COLS.next)} data-next="" title={r.why}>{nextOf(r.why)}</span>
      </>}>
      <div className="flex min-w-0 flex-wrap gap-x-section gap-y-stack">
        <div className="grid min-w-0 grow basis-panel content-start gap-gap">
          <p className="m-0 text-small" data-why="">{r.why}</p>
          {r.finding ? <AppLink to={findingPath(r.finding)} className="justify-self-start text-small" data-finding-link={r.finding}>The finding</AppLink> : null}
        </div>
        <dl className="m-0 grid min-w-0 grow basis-tile grid-cols-[max-content_minmax(0,1fr)] content-start gap-x-card gap-y-inline text-small">
          <dt className="text-muted">Class</dt><dd className="m-0">{r.class_name !== r.impact ? `${r.impact}, ${r.class_name}` : r.impact}</dd>
          {r.who ? <><dt className={WHO_DT}>{r.holds ? "Holder" : r.who.kind === "person" ? "Waits on" : "Taken next by"}</dt>
            <dd className="m-0"><Who name={r.who.name} kind={r.who.kind} /></dd></> : null}
          {age ? <><dt className="text-muted">{r.holds ? "Holds it since" : "Waiting since"}</dt><dd className="m-0">{age} ago</dd></> : null}
          <dt className="text-muted">Decided by</dt><dd className="m-0 min-w-0"><StRule r={r.rule} /></dd>
        </dl>
      </div>
      <Row className="gap-x-card">
        <AppLink to={`/issues/${encodeURIComponent(r.key)}`} data-open-issue={r.key}>Open {r.key}</AppLink>
        {r.rule && /\.(yml|md)$/.test(r.rule.file) ? <FileLink path={r.rule.file} docs={false}>Open its rule</FileLink> : null}
      </Row>
    </OpenRow>
  );
}

