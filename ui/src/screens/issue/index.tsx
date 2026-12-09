// The issue page (issue.js, STK-2980, reworked to the canvas's AppIssue in STK-3715; decisions UI3, UI10, UI11, UI12 and
// UI16 in the operating company's docs/operating-company-runbook/11_ui_gaps.md): one issue as the ledger holds it (GET
// /api/issue, cli/issue.py over core.issues), read as of the time it says, on the kit's ItemPage. Its title the
// heading, its state and class its status, what it is and who filed it its line, Export the trail and Open on the board
// its actions; then its tabs (`?tab=`): Overview (its lineage as one tree and what was asked; what it waits on and its
// phase, an open ask answered in place, the Planner's draft as a form, Now with its checked starts, the plan, your words
// as buttons and what an agent hears; the consent as read under what was asked), Work (runs and
// cost per agent, the review steps, the pull request and where a go counts) and What happened (this issue or its whole
// lineage, `?scope=`). A node of the tree on another tab opens that tab and lights what it shows. Every row names the rule that decides it, with its file. Every word
// goes through the kit's word (kit/word.tsx), so it is kept on the ledger as you, and is switched off, naming who may,
// for one who lacks its right. The view is `issue:page:<key>`, at `/issues/<key>`, under Flows > Issues.
//
// Hooks kept: `[data-issue-page=<key>]` holds the read, `.ip-grid`, `.ip-side`, `.ip-main`, `.ip-cards`, `[data-tab]`,
// `[data-issue-error]`, `[data-issue-read]`, `[data-export]`, `[data-trail-status]` (a live region that takes no room
// until Export the trail writes to it, STK-4046), `[data-open-board]`; the parts' own in their files.
import * as React from "react";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/kit/controls";
import { LinkButton } from "@/kit/link";
import { ItemPage, type ItemTab } from "@/kit/page";
import { Hint, Row, Said } from "@/kit/parts";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useShownSession } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { orList } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";
import { AskCard, Asked, ClosedAsks, aboutOf, Changes, Facts, IssueStatus, NowCard, ReviewsCard, RunsCard, WordsRow } from "./cards";
import { Ctx, type IssueCtx, type IssueRead, type Node } from "./data";
import { Binds } from "./form";
import { ConsentRead, HearsFold, PlanCard, StartsCard } from "./known";
import { Timeline } from "./timeline";
import { Lineage, litOf } from "./tree";

const TABS: readonly ItemTab<IssueRead>[] = [["overview", "Overview"], ["work", "Work"], ["happened", "What happened"]]
  .map(([value, label]) => ({ value, label, hooks: { "data-tab": value } }));

export default function IssueScreen({ view }: ScreenProps) {
  // the key its address names; none while the shell moves on to another screen's view, so nothing is read then
  const key = view.startsWith("issue:page:") ? view.slice("issue:page:".length).trim().toUpperCase() : "";
  if (!key) return null;
  return (
    <ItemPage<IssueRead> route="/api/issue" query={{ key }} kicker={`Issues · ${key}`} name={key}
      nameOf={(d) => <Said text={d.issue.title || key} />} status={(d) => <IssueStatus d={d} />} meta={aboutOf}
      actions={() => <Head issue={key} />} tabs={TABS} tabsLabel={key} hook="issue-page" hookValue={key} errorHook="issue-error"
      again="issue-read">
      {(tab, d, read) => <Body d={d} tab={tab} again={() => void read.refetch()} />}
    </ItemPage>
  );
}

// The page's actions: Export the trail, Open on the board; and the trail's line under them, empty until the export
// writes to it.
function Head({ issue }: { issue: string }) {
  const link = useShownSession()?.issue_link;
  const trail = useMutation({
    mutationFn: () => api<{ rows: unknown[]; transitions: unknown[] }>(`/api/trail?key=${encodeURIComponent(issue)}`),
    meta: { inPlace: true },
    onSuccess: (t) => {     // the lineage's rows and transitions, saved as a file as the page read them
      const url = URL.createObjectURL(new Blob([JSON.stringify(t, null, 1)], { type: "application/json" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: `trail-${issue}.json`, hidden: true });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  });
  const says = trail.isPending ? "Reading the trail…" : trail.isError ? trail.error.message
    : trail.isSuccess ? `Exported ${trail.data.rows.length} rows and ${trail.data.transitions.length} transitions, each with its link in the ledger's chain.` : "";
  return (
    <div className="ip-head grid min-w-0">
      <Row className="ip-acts">
        <Button data-export="" disabled={trail.isPending} onClick={() => trail.mutate()}>Export the trail</Button>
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

function Body({ d, tab, again }: { d: IssueRead; tab: string; again: () => void }) {
  const [, setTab] = useSearchParam("tab");
  const [unfolded, setUnfolded] = React.useState<Set<string>>(() => new Set());   // the choice stays while the page is open
  const [lit, setLit] = React.useState<string | null>(null);
  const timer = React.useRef<ReturnType<typeof setTimeout>>(undefined);
  React.useEffect(() => () => clearTimeout(timer.current), []);
  const ctx = React.useMemo<IssueCtx>(() => {
    const name = (id: string) => (d.names || {})[String(id)] || String(id);
    return { d, name, names: (ids) => (ids && ids.length ? orList(ids.map(name)) : "nobody yet"), unfolded, lit, again,
      toggle: (k) => setUnfolded((was) => { const next = new Set(was); if (next.has(k)) next.delete(k); else next.add(k); return next; }) };
  }, [d, unfolded, lit, again]);
  // a node of this issue shows its ask, the reviews or its pull request where it sits, lit for a moment
  const pick = (n: Node) => {
    const at = litOf(n);
    const sel = n.kind === "ask" ? `[data-ask="${CSS.escape(n.key)}"]` : n.kind === "review" ? "[data-col=reviews]"
      : n.kind === "change" ? `[data-change="${CSS.escape(n.key)}"]` : null;
    if (!at || !sel) return;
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
      <div className="ip-page grid min-w-0 gap-card">
        {tab === "work" ? (
          <>
            <div className="ip-cards grid min-w-0 items-start gap-stack roomy:grid-cols-2"><RunsCard /><ReviewsCard /></div>
            <Changes />
          </>
        ) : tab === "happened" ? <Timeline /> : (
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
