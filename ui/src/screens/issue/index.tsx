// The issue page (issue.js, STK-2980, reworked to the canvas's AppIssue in STK-3715; decisions UI3, UI10, UI11, UI12 and
// UI16 in the operating company's docs/operating-company-runbook/11_ui_gaps.md): one issue as the ledger holds it (GET
// /api/issue, cli/issue.py over core.issues), read as of the time it says. Its title the heading, its state and class
// its status, what it is and who filed it its line, Export the trail and Open on the board its actions; then its
// sections, each an address behind a section link (`?tab=`, STK-5472): Overview (its lineage as one tree and what was
// asked; what it waits on and its phase, an open ask answered in place, the Planner's draft as a form, Now with its
// checked starts, the plan, your words as buttons and what an agent hears; the consent as read under what was asked),
// Work (runs and cost per agent, the review steps, the pull request and where a go counts), both from the issue's read,
// and What happened (this issue or its whole lineage, `?scope=`), a read of its own (/api/issue-history). A node of the
// tree on another section opens that section and lights what it shows. Every row names the rule that decides it, with
// its file. Every word goes through the kit's word (kit/word.tsx), so it is kept on the ledger as you, and is switched
// off, naming who may, for one who lacks its right. The view is `issue:page:<key>`, at `/issues/<key>`, under Flows >
// Issues. Export the trail is built behind the page (/api/trail, 11 to 12 s on the stack): the page says it is building
// and saves the file once the push says it is ready, whatever the person did meanwhile on the page.
//
// Hooks kept: `[data-issue-page=<key>]` holds the read, `.ip-grid`, `.ip-side`, `.ip-main`, `.ip-cards`, `[data-tab]`,
// `[data-issue-error]`, `[data-issue-read]`, `[data-export]`, `[data-trail-status]` (a live region that takes no room
// until Export the trail writes to it, STK-4046), `[data-open-board]`; the parts' own in their files.
import * as React from "react";
import { Button } from "@/kit/controls";
import { LinkButton } from "@/kit/link";
import { Again, Page, Read, type Kept } from "@/kit/page";
import { Card, Hint, Row, Said } from "@/kit/parts";
import { Part, sectionsAt } from "@/kit/section";
import { FactsSkeleton, RowsSkeleton } from "@/kit/shapes";
import { saveFile } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useRead } from "@/lib/reads";
import { useShownSession } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useTeam } from "@/lib/session";
import { orList } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";
import { AskCard, Asked, ClosedAsks, aboutOf, Changes, Facts, IssueStatus, NowCard, ReviewsCard, RunsCard, WordsRow } from "./cards";
import { Ctx, type History, type IssueCtx, type IssueRead, type Node } from "./data";
import { Binds } from "./form";
import { ConsentRead, HearsFold, PlanCard, StartsCard } from "./known";
import { Timeline } from "./timeline";
import { Lineage, litOf } from "./tree";

const SECTIONS = { overview: "Overview", work: "Work", happened: "What happened" };

export default function IssueScreen({ view }: ScreenProps) {
  // the key its address names; none while the shell moves on to another screen's view, so nothing is read then
  const key = view.startsWith("issue:page:") ? view.slice("issue:page:".length).trim().toUpperCase() : "";
  return key ? <IssuePage issue={key} /> : null;
}

function IssuePage({ issue }: { issue: string }) {
  const local = !useTeam();
  const read = useRead<IssueRead>("/api/issue", { key: issue }, !local);
  const [tab, links] = sectionsAt(useSearchParam("tab")[0], issue, `/issues/${encodeURIComponent(issue)}`, SECTIONS, undefined,
    (t) => ({ ahead: t === "happened" ? [["/api/issue-history", { key: issue }]] : undefined }));
  const history = useRead<History>("/api/issue-history", { key: issue }, !local && tab === "happened");   // beside the issue's
  const d = local ? undefined : read.data;
  return (
    <Page kicker={`Issues · ${issue}`} title={d ? <Said text={d.issue.title || issue} /> : issue} lead={d ? aboutOf(d) : undefined}
      status={d ? <IssueStatus d={d} /> : undefined} actions={<Head issue={issue} />}>
      <div className="grid min-w-0 gap-card" data-issue-page={issue}>
        {links}
        <Read query={read} local={local} isEmpty={() => false} empty="" shape={<FactsSkeleton n={4} />} errorHooks={{ "data-issue-error": "" }}
          again={<Again hook="issue-read" />}>
          {(x) => <Body d={x} tab={tab} history={history} again={() => void read.refetch()} />}
        </Read>
      </div>
    </Page>
  );
}

// The page's actions: Export the trail, Open on the board; and the trail's line under them, empty until the export
// writes to it. The trail is read once asked for, built behind the page (cli/issue.py `api_trail`): its line says it is
// building, and the file is saved as the read lands, said ready with what it holds.
function Head({ issue }: { issue: string }) {
  const link = useShownSession()?.issue_link;
  const [asked, setAsked] = React.useState(0);           // each press, so a second one saves the file again
  const trail = useRead<Kept & { rows?: unknown[]; transitions?: unknown[] }>("/api/trail", { key: issue }, asked > 0);
  const t = trail.data, ready = asked > 0 && !!t?.as_of && !!t.rows && !trail.isFetching;
  const saved = React.useRef(0);
  React.useEffect(() => {                   // the lineage's rows and transitions, saved as a file as the page read them
    if (!ready || saved.current === asked) return;
    saved.current = asked;
    saveFile(new Blob([JSON.stringify({ ...t, as_of: undefined, reading: undefined }, null, 1)], { type: "application/json" }), `trail-${issue}.json`);
  }, [ready, t, issue, asked]);
  const says = !asked ? "" : trail.isError ? trail.error.message
    : ready ? `Exported ${t!.rows!.length} rows and ${t!.transitions!.length} transitions, each with its link in the ledger's chain.`
    : "Reading the trail from the ledger. Your browser saves the file when it is ready, usually within 15 seconds.";
  return (
    <div className="ip-head grid min-w-0">
      <Row className="ip-acts">
        <Button data-export="" disabled={asked > 0 && !ready && !trail.isError} onClick={() => { setAsked(asked + 1); if (asked) void trail.refetch(); }}>Export the trail</Button>
        {link ? <LinkButton href={link.replace("{ref}", encodeURIComponent(issue))} data-open-board="">Open on the board</LinkButton> : (
          <span className="not-built inline-flex min-w-0 max-w-full flex-wrap items-center gap-gap" data-open-board="">
            <Button disabled>Open on the board</Button>
            <Hint as="span">Your stack links the board once MULTICA_APP_URL is set.</Hint>
          </span>
        )}
      </Row>
      <p role="status" data-trail-status="" className={cn("status m-0 whitespace-pre-wrap break-words text-small not-empty:mt-gap",
        trail.isError && "bad text-danger")}>{says ? <Said text={says} /> : null}</p>
    </div>
  );
}

// The canvas's AppIssue, by tab: on Overview the lineage and what was asked on the left, and on the right what it waits
// on, the open asks, the draft, Now and your words; on Work runs and cost, the reviews and the pull requests; on What
// happened its timeline. A node of the tree whose part is on another tab opens that tab, then shows it, lit.
const TAB_OF: Record<string, string> = { ask: "overview", review: "work", change: "work" };

function Body({ d, tab, history, again }: { d: IssueRead; tab: string; history: ReturnType<typeof useRead<History>>; again: () => void }) {
  const [, setTab] = useSearchParam("tab");
  const [unfolded, setUnfolded] = React.useState<Set<string>>(() => new Set());   // the choice stays while the page is open
  const [lit, setLit] = React.useState<string | null>(null);
  const timer = React.useRef<ReturnType<typeof setTimeout>>(undefined);
  React.useEffect(() => () => clearTimeout(timer.current), []);
  const ctx = React.useMemo<IssueCtx>(() => {
    const name = (id: string) => d.names?.[String(id)] || String(id);
    return { d, name, names: (ids) => (ids?.length ? orList(ids.map(name)) : "nobody yet"), unfolded, lit, again,
      toggle: (k) => setUnfolded((was) => { const next = new Set(was); if (next.has(k)) next.delete(k); else next.add(k); return next; }) };
  }, [d, unfolded, lit, again]);
  // a node of this issue shows its ask, the reviews or its pull request where it sits, lit for a moment
  const pick = (n: Node) => {
    const at = litOf(n);                       // an ask, a review or a pull request; nothing else is lit
    if (!at) return;
    const sel = n.kind === "review" ? "[data-col=reviews]" : `[data-${n.kind}="${CSS.escape(n.key)}"]`;
    const on = TAB_OF[n.kind];
    if (on && on !== tab) setTab(on === "overview" ? null : on);    // its tab first: the part is drawn once it opens
    const show = (tries: number) => {
      const el = document.querySelector(`[data-issue-page] ${sel}`);
      if (!el) { if (tries) requestAnimationFrame(() => show(tries - 1)); return; }
      el.scrollIntoView({ block: "center" });
      setLit(at);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setLit(null), 1600);
    };
    show(30);
  };
  return (
    <Ctx.Provider value={ctx}>
      <div className="ip-page grid min-w-0 gap-card" data-panel={tab}>
        {tab === "work" ? (
          <>
            <div className="ip-cards grid min-w-0 items-start gap-stack roomy:grid-cols-2"><RunsCard /><ReviewsCard /></div>
            <Changes />
          </>
        ) : tab === "happened" ? (
          <Part name="happened" read={history} shape={<Card className="gap-0 p-0 wide:p-0"><RowsSkeleton n={8} /></Card>}>{(h) => <Timeline h={h} />}</Part>
        ) : (
          <div className="ip-grid grid min-w-0 items-start gap-card roomy:grid-cols-[minmax(var(--container-tile),1fr)_minmax(0,2fr)]">
            <div className="ip-side grid min-w-0 gap-card"><Lineage onPick={pick} /><Asked /><ConsentRead /></div>
            <div className="ip-main grid min-w-0 gap-card">
              <Facts />
              {d.asks.filter((a) => a.open).map((a) => <AskCard key={a.id} a={a} />)}
              <ClosedAsks />
              <Binds />
              <NowCard />
              <StartsCard />
              <PlanCard />
              <WordsRow />
              <HearsFold />
            </div>
          </div>
        )}
      </div>
    </Ctx.Provider>
  );
}
