// The page's parts (STK-5450 build 4), each in the states design/kit/index.html draws: a section with its own read,
// section links, an item page filled from its row, the shaped skeletons, a fold that reads on open, a paged list, the
// word shown at once, a link that reads ahead, and the panel beside its list. The samples are written once, here:
// Storybook shows them, and the kit's own page (/kit/states, kit-pages/States.tsx) draws the same ones. The words in
// them are samples from the fixture team Wexby.
import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { keepPreviousData, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { readKey } from "@/lib/reads";
import { useSearchParam } from "@/lib/search";
import { Button, Chevron } from "./controls";
import { FeedCard } from "./feed-card";
import { Metric, Metrics, WeekBars } from "./figures";
import { AppLink } from "./link";
import { RowItem, type Kept } from "./page";
import { PagedList, usePage, type PageOf } from "./paged";
import { Beside } from "./panel";
import { Badge, Bone, Card, ClassBadge, Hint, IssueRef, Label, Table, TableState } from "./parts";
import { ReadFold, Section, SectionLinks, type SectionLink } from "./section";
import { ChartSkeleton, FactsSkeleton, FeedSkeleton, RowsSkeleton, TilesSkeleton } from "./shapes";
import { InRouter, KitRow, State, States, type Sample } from "./story-states";
import { Fact, Facts } from "./waits";
import { Word, Words } from "./word";

type Mode = "pending" | "failed" | "landed";
type Progress = Kept & { merged: number; hours: string; open: number; weeks: number[] };
type Project = { key: string; name: string; done: string; open: number; spend: string };
type ProjectRead = Project & Kept & { stage: string; items: number; playbook: string };
type Files = Kept & { files: [string, string][] };
type Line = { id: string; what: string; issue: string | null; at: string };
type Waiting = { id: string; title: string; klass: string; holder: string | null; why: string };
type WhyRead = Kept & { rule: string; slots: string; waiting: string };
const AS_OF = "2026-12-11T12:05:00Z";
const REFUSED = "Your stack answered 503: the ledger is busy with a restart.";

/** A sample read: on its way for ever, refused in the stack's words, or landed with `data` after `ms`. */
function useSample<T>(key: string, mode: Mode, data: T, ms = 0): UseQueryResult<T, Error> {
  return useQuery<T, Error>({ queryKey: ["kit-sample", key, mode], retry: false, staleTime: Infinity,
    queryFn: () => (mode === "pending" ? new Promise<T>(() => {}) : mode === "failed" ? Promise.reject(new Error(REFUSED))
      : new Promise<T>((ok) => setTimeout(() => ok(data), ms))) });
}
const over = <T,>(read: UseQueryResult<T, Error>) => ({ ...read, isPlaceholderData: true }) as UseQueryResult<T, Error>;

// --- 1. a section with its own read ----------------------------------------------------------------------------
const PROGRESS: Progress = { as_of: AS_OF, merged: 7, hours: "3.2 h", open: 3, weeks: [3, 5, 4, 6, 7] };
const WEEKS = ["9 Nov", "16 Nov", "23 Nov", "30 Nov", "This week"];
export const SECTION_STATES = ["under 0.3 s", "after 0.3 s", "after 4 s", "landed", "new data over the last", "its read failed"] as const;

const ProgressDrawn = ({ d }: { d: Progress }) => (
  <>
    <Metrics>
      <Metric label="Merged changes" value={d.merged} sub="this week" />
      <Metric label="Release to done" value={d.hours} sub="the median" />
      <Metric label="Open" value={d.open} sub="now" />
    </Metrics>
    <WeekBars label="Merged changes a week" bars={d.weeks.map((n, i) => ({ key: WEEKS[i], label: WEEKS[i], value: n, share: n / 7 }))} />
  </>
);

export function SectionSample({ state }: { state: (typeof SECTION_STATES)[number] }) {
  const at = SECTION_STATES.indexOf(state);
  const read = useSample<Progress>("progress", at === 5 ? "failed" : at < 3 ? "pending" : "landed", PROGRESS);
  return (
    <Section name="progress" title="Progress" read={at === 4 ? over(read) : read} late={([0, 1, 2, undefined, 1] as const)[at]}
      shape={<><TilesSkeleton /><ChartSkeleton /></>}>{(d) => <ProgressDrawn d={d} />}</Section>
  );
}

// --- 2. section links --------------------------------------------------------------------------------------------
const RECORD: SectionLink[] = [{ to: "/kit/states?sec=trail", label: "Trail" }, { to: "/kit/states?sec=ledger", label: "Ledger", count: 1204 },
  { to: "/kit/states?sec=export", label: "Export" }, { to: "/kit/states?sec=keys", label: "Keys", count: 4 }];
const BUILDER: SectionLink[] = [{ to: "/kit/states?tab=overview", label: "Overview" }, { to: "/kit/states?tab=work", label: "Work", count: 5 },
  { to: "/kit/states?tab=capabilities", label: "Capabilities" }, { to: "/kit/states?tab=settings", label: "Settings" },
  { to: "/kit/states?tab=spend", label: "Spend" }, { to: "/kit/states?tab=history", label: "History" }];
const demo = (links: SectionLink[], hover: number, focus: number) =>
  links.map((l, i) => ({ ...l, hooks: { "data-demo": i === hover ? "hover" : i === focus ? "focus" : undefined } }));
export const LINKS_STATES = ["the menu's look", "the menu's, under the pointer and on the keyboard", "a tab's look", "a tab's, under the pointer and on the keyboard"] as const;

export function LinksSample({ state }: { state: (typeof LINKS_STATES)[number] }) {
  const [sec] = useSearchParam("sec"), [tab] = useSearchParam("tab");
  const at = LINKS_STATES.indexOf(state);
  return at < 2
    ? <SectionLinks look="menu" label="Record" links={at ? demo(RECORD, 2, 3) : RECORD} current={`/kit/states?sec=${sec || "ledger"}`} />
    : <SectionLinks label="Builder" links={at === 3 ? demo(BUILDER, 1, 2) : BUILDER} current={`/kit/states?tab=${tab || "overview"}`} />;
}

// --- 3. an item page filled from its list's row ------------------------------------------------------------------
const PROJECTS: Project[] = [{ key: "growth", name: "Growth", done: "0 of 1 outcome item done", open: 7, spend: "8.04 USD" },
  { key: "launch", name: "Launch", done: "0 of 2 outcome items done", open: 3, spend: "14.69 USD" }];
const GROWTH: ProjectRead = { ...PROJECTS[0], as_of: AS_OF, stage: "new development", items: 3, playbook: "epic" };
export const ITEM_STATES = ["the list", "at once, from the row", "its own read landed"] as const;

export function ItemSample({ state }: { state: (typeof ITEM_STATES)[number] }) {
  const read = useSample<ProjectRead>("growth", state === "its own read landed" ? "landed" : "pending", GROWTH);
  if (state === "the list") {
    return (
      <Table head={["Project", "Open", "This week"]} caption="Projects">
        {PROJECTS.map((p) => (
          <tr key={p.key}><td><AppLink to={`/kit/states?item=${p.key}`} ahead={[`/api/kit-sample/projects/${p.key}`]}
            data-demo={p.key === "growth" ? "hover" : undefined}>{p.name}</AppLink><Hint>{p.done}</Hint></td>
          <td className="tabular-nums">{p.open}</td><td className="tabular-nums">{p.spend}</td></tr>
        ))}
      </Table>
    );
  }
  return (
    <RowItem read={read} row={PROJECTS[0]} head={(d) => ({ kicker: "Projects", title: d?.name ?? "Growth",
      status: <Badge tone="warn">1 item has no path</Badge>, lead: d ? `${d.done} · ${d.open} open · ${d.spend} this week` : <Bone w="w-2/3" /> })}>
      <SectionLinks label="Growth" current="/kit/states?item=growth" links={[{ to: "/kit/states?item=growth", label: "Overview" },
        { to: "/kit/states?item=growth&sec=progress", label: "Progress" },
        { to: "/kit/states?item=growth&sec=items", label: "Items", count: read.data?.items },
        { to: "/kit/states?item=growth&sec=files", label: "Rule files" }]} />
      <Section name="overview" title="The project" read={read} late={1} shape={<FactsSkeleton />}>
        {(d) => <Card><Label>The project</Label><Facts><Fact term="Stage">{d.stage}</Fact>
          <Fact term="Outcome items">1, with no path yet</Fact><Fact term="Playbook">{d.playbook}</Fact></Facts></Card>}
      </Section>
    </RowItem>
  );
}

// --- 4. skeletons shaped like their content ----------------------------------------------------------------------
const ROLES = [["Builder", 31, "27.10 USD"], ["Reviewer", 12, "9.84 USD"], ["Planner", 4, "2.57 USD"]] as const;
export const SHAPES: [string, React.ReactNode, React.ReactNode][] = [
  ["rows", <Card key="s" className="gap-0 p-0 wide:p-0"><RowsSkeleton /></Card>,
    <Card key="c" className="gap-0 p-0 wide:p-0">{[["WX-49", "Request WX-49", "D"], ["WX-18", "Request WX-18 for the signup page", "C"], ["WX-10", "Build WX-10", "E"]].map(([k, t, c]) => (
      <div key={k} className="flex min-h-control min-w-0 items-center gap-x-gap border-0 border-b border-solid border-border px-card py-inline text-small last:border-b-0">
        <span className="-ml-inline inline-grid size-control shrink-0 place-items-center"><Chevron className="-rotate-90" /></span><span className="w-1/6"><IssueRef issue={k} /></span><span className="min-w-0 grow truncate">{t}</span><ClassBadge letter={c} />
      </div>))}</Card>],
  ["number tiles", <TilesSkeleton key="s" n={2} />,
    <Metrics key="c"><Metric label="Merged changes" value={23} sub="this week" /><Metric label="Oversight hours" value="0.4 h" sub="per merged change" /></Metrics>],
  ["a table", <Table key="s" head={["Role", "Runs", "Spend"]}><TableState columns={3} state="loading" /></Table>,
    <Table key="c" head={["Role", "Runs", "Spend"]}>{ROLES.map(([r, n, s]) => <tr key={r}><td>{r}</td><td>{n}</td><td>{s}</td></tr>)}</Table>],
  ["a chart", <ChartSkeleton key="s" />, <WeekBars key="c" label="Merged changes a week" bars={[3, 5, 4, 6, 7].map((n, i) => ({ key: WEEKS[i], label: WEEKS[i], value: n, share: n / 7 }))} />],
  ["feed cards", <FeedSkeleton key="s" />,
    <FeedCard key="c" tag="Release" label="Release WX-45" head={<IssueRef issue="WX-45" />} title="Request WX-45"
      acts={<><Button tone="primary">Release</Button><Button>Hold</Button></>}><p className="m-0">Its class needs no consent lines.</p></FeedCard>],
  ["detail sections", <FactsSkeleton key="s" />,
    <Card key="c"><Label>The consent as read</Label><Facts><Fact term="Files it may change"><code>web/*</code></Fact>
      <Fact term="Credentials">none</Fact><Fact term="Spend">up to 20 USD</Fact></Facts></Card>],
];

// --- 5. a fold that reads on open --------------------------------------------------------------------------------
const FILES: Files = { as_of: AS_OF, files: [["playbooks.yml", "epic"], ["classes.yml", "C"], ["selection.yml", "filing"], ["lifecycle.yml", "states"]] };
export const FOLD_STATES = ["closed", "opening", "open", "its read failed"] as const;

export function FoldSample({ state }: { state: (typeof FOLD_STATES)[number] }) {
  const read = useSample<Files>("files", state === "open" ? "landed" : state === "opening" ? "pending" : "failed", FILES);
  return (
    <ReadFold id={`kit-fold-${state}`} title="Rule files" count={4} route="/api/kit-sample/files" reader={() => read} late={1}
      open={state === "closed" ? undefined : true} onOpenChange={state === "closed" ? undefined : () => undefined}>
      {(d) => <div className="grid gap-inline text-small">{d.files.map(([f, k]) => <p key={f} className="m-0"><code>{f}</code> <Hint as="span">{k}</Hint></p>)}</div>}
    </ReadFold>
  );
}

// --- 6. a paged list of 50 -----------------------------------------------------------------------------------------
const SAID = [["Ann Smith said release", "WX-49"], ["Builder opened a pull request", "WX-31"], ["The merge check passed", "WX-31"],
  ["Reviewer passed the review", "WX-31"], ["Planner filed 2 builds", "WX-18"], ["Ann Smith said go", "WX-24"], ["An ask was raised", "WX-45"],
  ["The watch's pass ran", null]] as const;
const TOTAL = 1204;
const pageOf = (page: number): PageOf<Line> => ({ as_of: AS_OF, total: TOTAL, rows: Array.from({ length: Math.min(50, TOTAL - (page - 1) * 50) }, (_, i) => {
  const n = (page - 1) * 50 + i, [what, issue] = SAID[n % SAID.length], m = 12 * 60 + 4 - n * 3;
  return { id: `l${n}`, what, issue, at: `${String(Math.floor(((m % 1440) + 1440) % 1440 / 60)).padStart(2, "0")}:${String((((m % 60) + 60) % 60)).padStart(2, "0")}` };
}) });
const LineRow = ({ l }: { l: Line }) => (
  <div className="grid min-h-control grid-cols-[minmax(0,1fr)_auto] items-center gap-x-gap px-card py-inline text-small wide:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto]">
    <span className="min-w-0 truncate">{l.what}</span>
    <span className="max-wide:row-start-2">{l.issue ? <IssueRef issue={l.issue} /> : <Hint as="span">none</Hint>}</span>
    <span className="text-muted tabular-nums max-wide:col-start-2 max-wide:row-start-1">{l.at}</span>
  </div>
);

export function PagedSample({ ms = 1500 }: { ms?: number }) {
  const [page, setPage] = usePage();
  const read = useQuery<PageOf<Line>, Error>({ queryKey: ["kit-paged", page], staleTime: Infinity, retry: false, placeholderData: keepPreviousData,
    queryFn: () => new Promise((ok) => setTimeout(() => ok(pageOf(page)), page === 1 ? 0 : ms)) });
  return (
    <PagedList read={read} page={page} onPage={setPage} rowKey={(l) => l.id} label="The ledger" empty="Nothing on the ledger yet."
      head={<div className="grid grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] gap-x-gap border-0 border-b border-solid border-border px-card py-gap max-wide:hidden">
        {["What happened", "Issue", "When"].map((h) => <Label key={h} as="span">{h}</Label>)}</div>}
      row={(l) => <LineRow l={l} />} />
  );
}

// --- 7. the word shown at once -----------------------------------------------------------------------------------
export const WORD_STATES = ["at rest, with its keys", "1 pressed: the question", "said: shown at once", "kept", "refused: undone", "try it"] as const;
const UNDONE = "Your release was undone: people.yml gives release on money (B) work to the owner only.";
const later = (ok: boolean, why: string) => () => new Promise<{ at: string }>((yes, no) =>
  setTimeout(() => (ok ? yes({ at: new Date().toISOString() }) : no(new Error(why))), 800));

export function WordSample({ state }: { state: (typeof WORD_STATES)[number] }) {
  const at = WORD_STATES.indexOf(state);
  const word = (w: string, n: number) => ({ word: w, n, target: "WX-45", issue: "WX-45", text: w, atOnce: true, keep: `kit-word-${state}`,
    say: at === 5 ? later(w !== "hold", "Only the owner says hold on money (B) work.") : () => new Promise<never>(() => {}) });
  return (
    <FeedCard tag="Release" label="Release WX-45" head={<IssueRef issue="WX-45" />} aside={<Hint as="span">6 days</Hint>} title="Request WX-45"
      acts={<Words keys={at !== 2 && at !== 3} said={at === 2 || at === 3 ? "release" : null}>
        <Word {...word("release", 1)} primary does="It starts the work." demo={at === 1 ? "asking" : at === 2 ? "said" : at === 4 ? { refused: UNDONE } : undefined}
          said={at === 3 ? AS_OF : undefined} />
        <Word {...word("hold", 2)} does="It stops the work until someone says release." />
        <Word {...word("draft", 3)} does="It goes back to its author as a draft." />
      </Words>}>
      <p className="m-0">Its class needs no consent lines.</p>
    </FeedCard>
  );
}

// --- 8. a link that reads ahead ----------------------------------------------------------------------------------
export function AheadSample() {
  const client = useQueryClient();
  const [, seen] = React.useReducer((n: number) => n + 1, 0);
  React.useEffect(() => client.getQueryCache().subscribe(seen), [client]);
  const read = client.getQueryState(readKey("/api/kit-sample/projects/launch"));
  return (
    <div className="grid justify-items-start gap-gap">
      <AppLink to="/kit/states?item=launch" ahead={["/api/kit-sample/projects/launch"]}>Launch</AppLink>
      <Hint data-read-ahead={read ? "read" : ""}>{read ? "Its page was read ahead, so it opens from memory."
        : "Its page is read when the pointer rests on the link or the keyboard reaches it."}</Hint>
    </div>
  );
}

// --- 9. the panel beside its list ------------------------------------------------------------------------------------
const STARTING: Waiting[] = [
  { id: "WX-49", title: "Request WX-49", klass: "D", holder: null, why: "Waits for its plan: Planner takes it when a slot frees." },
  { id: "WX-18", title: "Request WX-18", klass: "C", holder: null, why: "Waits for its plan: Planner takes it when a slot frees." },
  { id: "WX-10", title: "Build WX-10", klass: "E", holder: "Builder", why: "Builder has it." },
  { id: "WX-66", title: "Build WX-66", klass: "D", holder: null, why: "Waits for a free slot." },
  ...Array.from({ length: 26 }, (_, i): Waiting => ({ id: `WX-${70 + i}`, title: `Build WX-${70 + i}`, klass: (["C", "D", "E"] as const)[i % 3],
    holder: null, why: "Waits for a free slot." })),                  // long enough to scroll, so Back has a place to return to
];

export function PanelSample({ start = "WX-49" }: { start?: string | null }) {
  const [open, setOpen] = React.useState<string | null>(start);
  const list = useQuery<PageOf<Waiting>, Error>({ queryKey: ["kit-starting"], staleTime: Infinity,
    queryFn: async () => ({ as_of: AS_OF, rows: STARTING, total: STARTING.length }) });
  const item = STARTING.find((i) => i.id === open);
  const why = useSample<WhyRead>(`why-${open}`, "landed", { as_of: AS_OF, rule: "selection.yml admit", slots: "Planner 1 of 1", waiting: "2 days" }, 900);
  const close = React.useCallback(() => setOpen(null), []);
  return (
    <Beside open={open} onClose={close} back="Starting" label={open ?? ""} full={open ? `/kit/states?item=${open}` : undefined}
      list={<PagedList read={list} page={1} onPage={() => undefined} rowKey={(i) => i.id} label="Starting" empty="Nothing is starting."
        open={open} onOpen={(i) => setOpen(i.id)} row={(i) => (
          <button type="button" onClick={() => setOpen(i.id)}
            className="flex min-h-control w-full min-w-0 cursor-pointer items-center gap-gap border-0 bg-transparent px-card py-inline text-left font-text text-small text-text">
            <span className="min-w-0 grow truncate"><span className="font-code text-code text-accent">{i.id}</span> {i.title}</span>
            <ClassBadge letter={i.klass} /><span className="w-number text-muted">{i.holder ?? "No slot"}</span>
          </button>
        )} />}>
      {item ? (
        <>
          <h2 className="m-0 text-subheading">{item.title}</h2>
          <p className="m-0 text-small"><ClassBadge letter={item.klass} /> <Hint as="span">{item.why}</Hint></p>
          <Section name="why" title="Why it waits" read={why} shape={<FactsSkeleton label={false} />}>
            {(d) => <Card><Facts><Fact term="Rule"><code>{d.rule}</code></Fact><Fact term="Slots">{d.slots}</Fact><Fact term="Waiting">{d.waiting}</Fact></Facts></Card>}
          </Section>
        </>
      ) : null}
    </Beside>
  );
}

// --- the rows the kit's page (/kit/states) draws ---------------------------------------------------------------------
export const PAGE_PART_ROWS: Sample[] = [
  ["A section with its own read", SECTION_STATES.map((s) => [s, <SectionSample state={s} />])],
  ["Section links, each an address", LINKS_STATES.map((s) => [s, <LinksSample state={s} />])],
  ["An item page filled from its list's row", ITEM_STATES.map((s) => [s, <ItemSample state={s} />])],
  ["Skeletons shaped like their content", SHAPES.map(([name, loading, landed]) => [name, <><Label>Loading</Label>{loading}<Label>Landed</Label>{landed}</>])],
  ["A fold that reads on open", FOLD_STATES.map((s) => [s, <FoldSample state={s} />])],
  ["The word shown at once", WORD_STATES.map((s) => [s, <WordSample state={s} />])],
  ["A link that reads ahead", [["on hover or focus", <AheadSample />]]],
  <KitRow name="A paged list of 50" title="A paged list of 50, drawing only the rows in view"><PagedSample /></KitRow>,
  <KitRow name="The panel beside its list"><PanelSample /></KitRow>,
];

// --- the stories -------------------------------------------------------------------------------------------------
const grid = (states: readonly string[], draw: (s: never) => React.ReactNode) =>
  () => <InRouter><States>{states.map((s) => <State key={s} name={s}>{draw(s as never)}</State>)}</States></InRouter>;

const meta: Meta = { title: "Kit/The page's parts", excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const ASection: StoryObj = { render: grid(SECTION_STATES, (s) => <SectionSample state={s} />) };
export const SectionLinksStory: StoryObj = { name: "Section links", render: grid(LINKS_STATES, (s) => <LinksSample state={s} />) };
export const AnItemPage: StoryObj = { render: grid(ITEM_STATES, (s) => <ItemSample state={s} />) };
export const Skeletons: StoryObj = {
  render: () => <States>{SHAPES.map(([name, loading, landed]) => <State key={name} name={name}>
    <div className="grid gap-stack"><Label>Loading</Label>{loading}<Label>Landed</Label>{landed}</div></State>)}</States>,
};
export const AFoldThatReadsOnOpen: StoryObj = { render: grid(FOLD_STATES, (s) => <FoldSample state={s} />) };
export const APagedList: StoryObj = { render: () => <InRouter><PagedSample /></InRouter> };
export const TheWordAtOnce: StoryObj = { render: grid(WORD_STATES, (s) => <WordSample state={s} />) };
export const ALinkThatReadsAhead: StoryObj = { render: () => <InRouter><AheadSample /></InRouter> };
export const ThePanelBesideItsList: StoryObj = { render: () => <InRouter><PanelSample /></InRouter> };
