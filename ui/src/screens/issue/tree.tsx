// The lineage as one tree (issue.js `tree`): each node says where it stands (this, building, waits on a key, to you,
// passed), and what was asked. A node of another issue is a link to its page, the project one to Projects; on this
// one, an ask, a review or a pull request is shown where it sits, lit for a moment. Hooks kept: `.tree[role=list]`,
// `.node[data-node][data-kind][data-says]` (role listitem, `aria-current=page` on this issue), `.node-t`,
// `[data-fold]`, `[data-holds]`, `.node-each` with its Show all N / Show less (the kit's ShowAll).
import * as React from "react";
import { ShowAll } from "@/kit/first-rows";
import { AppLink } from "@/kit/link";
import { Badge, Card, Hint, Said, type Tone } from "@/kit/parts";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";
import { useShownSession } from "@/lib/rights";
import { pathOf } from "@/lib/paths";
import { PATHS } from "@/shell/screens";
import { NODE_KINDS, state, useIssue, type IssueRead, type Node, type RuleAt } from "./data";
import { IpRule } from "./rule";

const LEVEL = "pl-[calc(var(--spacing-gap)+var(--lvl,0)*var(--spacing-stack))]";

/** Where a click on a node of this issue shows it: its ask, the reviews, its pull request. */
export function litOf(n: Node): string | null {
  return n.kind === "ask" ? `ask ${n.key}` : n.kind === "review" ? "reviews" : n.kind === "change" ? `change ${n.key}` : null;
}

export function Lineage({ onPick }: { onPick: (n: Node) => void }) {
  const { d, unfolded, toggle } = useIssue();
  const me = useShownSession()?.person?.id;
  // An open ask that asks you is "to you", on its node and on the issue it sits under.
  const toYou = (a: Node) => a.kind === "ask" && !!a.open && !!me && (a.who || []).includes(me);
  const says = (n: Node) => (n.here ? "this" : toYou(n) || (n.open && d.tree.some((a) => a.issue === n.key && toYou(a))) ? "to you"
    : n.says || state(n.state));
  const tone = (t: string): Tone => (["to you", "held", "fails", "open"].includes(t) || t.startsWith("waits") ? "warn"
    : ["done", "passed", "passes", "merged", "shipped", "answered"].includes(t) ? "ok" : "neutral");
  // Each other issue's part of the tree, the nodes under its line, is folded until Show all, at 400 px and at 1280
  // (STK-4157: STK-3667's tree was 28,937 px tall at 400 and 29,484 at 1280, mostly its builds' asks, reviews and pull
  // requests). Never folded: this issue with its own asks, reviews and pull requests, the line of each issue under it
  // (its part folds), the path from the top down to it, and a node that says "to you", with the lines it sits under. A
  // line on the path folds what is under it but the path and this issue's lines. Each issue's line keeps its count
  // (`held`: what its fold hides, whatever else is open), and the choice stays while the page is open.
  const isIssue = (n: Node) => !!n.issue && n.issue === n.key;
  const path = new Set<Node>(), kept = new Set<Node>(), above: Node[] = [];   // above: the issue lines over the node read now
  for (const n of d.tree) {
    while (above.length && above[above.length - 1].level >= n.level) above.pop();
    if (n.here) [...above, n].forEach((a) => path.add(a));
    if (says(n) === "to you") [...above, n].forEach((a) => kept.add(a));
    if (isIssue(n)) above.push(n);
  }
  const foldKey = (n: Node) => `lineage ${n.key}`;
  const hidden = new Set<Node>(), held = new Map<Node, number>(), heads: { n: Node; open: boolean }[] = [];
  for (const n of d.tree) {
    while (heads.length && heads[heads.length - 1].n.level >= n.level) heads.pop();
    if (!path.has(n) && !kept.has(n)) {
      const over = heads.slice(heads.map((x) => !!x.n.here).lastIndexOf(true) + 1);   // under this issue, its own lines
      over.forEach((x) => held.set(x.n, (held.get(x.n) || 0) + 1));
      if (over.some((x) => !x.open)) hidden.add(n);
    }
    if (isIssue(n)) heads.push({ n, open: !!n.here || unfolded.has(foldKey(n)) });
  }
  const ruleOf = (r: RuleAt) => (r ? `${r.rule || ""} ${r.file} ${r.key}` : "");
  const rulesOf = (run: Node[]) => run.map((n) => n.rule).filter((r, i, all) => all.findIndex((x) => ruleOf(x) === ruleOf(r)) === i);
  // An ask or a review that says what the one before it said, but for its round and a clock (core/issues.py `_folds`:
  // STK-3667 held 5 and 6 passes by the Conductor in a row), is one node, the newest, with their count; Show all opens
  // them. A run sits under one issue's line, so a fold of that line hides all of it.
  const runs: Node[][] = [];
  for (const n of d.tree) {
    const run = runs[runs.length - 1];
    if (n.fold && run && run[0].fold === n.fold) run.push(n); else runs.push([n]);
  }
  const node = (n: Node, i: number, times?: number, rules?: RuleAt[]) => (
    <TreeNode key={`${n.key} ${i}`} n={n} d={d} says={says(n)} tone={tone(says(n))} times={times}
      holds={!n.here ? held.get(n) : undefined} onPath={path.has(n)} rules={rules} onPick={onPick} />
  );
  const each = (key: string, level: number, n: number) => {
    const open = unfolded.has(key);
    return (
      <div key={`each ${key}`} role="listitem" style={{ "--lvl": level } as React.CSSProperties} className={cn("node-each grid pb-inline pr-gap", LEVEL)}>
        <ShowAll n={n} all={open} onClick={() => toggle(key)} />
      </div>
    );
  };
  const drawn = (run: Node[], i: number) => {
    if (hidden.has(run[0])) return null;
    if (run.length < 2) return [node(run[0], i), !run[0].here && held.get(run[0]) ? each(foldKey(run[0]), run[0].level, held.get(run[0])!) : null];
    const key = `tree ${run[0].fold}`, open = unfolded.has(key), newest = run[run.length - 1];
    return [node(newest, i, run.length, rulesOf(run)), each(key, newest.level, run.length), open ? run.map((n, j) => node(n, i * 1000 + j)) : null];
  };
  return (
    <Card className="ip-tree gap-gap px-gap py-card wide:px-gap wide:py-card" aria-label="Lineage">
      <div className="ip-sec-h flex items-baseline justify-between gap-gap px-gap">
        <h2 className="m-0 text-subheading font-semibold">Lineage</h2>
        <Hint as="span">above, this, below</Hint>
      </div>
      <div className="tree grid gap-px" role="list">{runs.map(drawn)}</div>
      {d.tree_cut ? <Hint className="px-gap">The lineage is longer than this page shows. Open an issue lower down to see the rest.</Hint> : null}
    </Card>
  );
}

// A node: its kind, its key and what it says, its state, and the rule it reads. A folded line drops its title's full
// stop, so its count ends the sentence ("waits for a `release` · 7 in a row"), and names each rule its run was raised by
// (an ask's run joins whatever rule raised each one, core/issues.py `_folds`).
function TreeNode({ n, d, says, tone, times, holds, onPath, rules, onPick }: {
  n: Node; d: IssueRead; says: string; tone: Tone; times?: number; holds?: number; onPath: boolean; rules?: RuleAt[];
  onPick: (n: Node) => void;
}) {
  const said = n.kind === "review" ? `${n.title || "a review"} by ${n.by || "the Reviewer"}` : n.kind === "project" ? n.key : n.title || "";
  const count = times ? <Hint as="span" small={false} data-fold={String(times)}> · {times} in a row</Hint>
    : holds ? <Hint as="span" small={false} data-holds={String(holds)}> · {holds} {onPath ? "more " : ""}under it</Hint> : null;
  const kids = (
    <>
      <span className="node-k col-start-1 text-label font-semibold uppercase text-muted [.node-open_&]:text-warning">{NODE_KINDS[n.kind] || n.kind}</span>
      <span className="node-t col-start-1 text-small [overflow-wrap:anywhere]">
        {n.kind === "ask" || n.kind === "review" || n.kind === "project" ? "" : <span className="mono font-code text-code">{`${n.key} `}</span>}
        <Said text={count ? said.replace(/\.$/, "") : said} />{count}
      </span>
      {says ? <Badge tone={tone} className="col-start-2 row-span-2 row-start-1 self-center">{says}</Badge> : null}
      {(rules || [n.rule]).map((r, i) => <IpRule key={i} r={r} className="col-span-full" />)}
    </>
  );
  const look = "grid min-w-0 grid-cols-[minmax(0,1fr)_auto] gap-x-gap gap-y-px rounded-control py-gap pr-gap text-left text-text";
  // a node of another issue opens its page, the project Projects; this issue's own ask, review or pull request is lit
  const to = n.kind === "project" ? pathOf("area:projects", PATHS) : n.issue && n.issue !== d.key ? pathOf(`issue:page:${n.issue}`, PATHS) : null;
  const control = n.here ? null : to ? (
    <AppLink to={to} className={cn(look, LEVEL, "no-underline hovered:bg-page hovered:text-text")}>{kids}</AppLink>
  ) : (
    <button type="button" onClick={() => onPick(n)}
      className={cn(look, LEVEL, "w-full cursor-pointer border-0 bg-transparent font-text hovered:bg-page")}>
      <InLink.Provider value>{kids}</InLink.Provider></button>
  );
  return (
    <div role="listitem" style={{ "--lvl": n.level } as React.CSSProperties} data-node={n.key} data-kind={n.kind} data-says={says}
      aria-current={n.here ? "page" : undefined}
      className={cn("node grid min-w-0 rounded-control", n.here && "node-on bg-page shadow-[inset_var(--spacing-nudge)_0_0_var(--color-accent)]", n.open && "node-open")}>
      {control || <div className={cn(look, LEVEL)}>{kids}</div>}
    </div>
  );
}
