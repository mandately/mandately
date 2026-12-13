// What happened, newest first (issue.js `timeline`): this issue or its whole lineage, kept in the address (`?scope=
// lineage`). Rows in a row of the same rule, by the same actor on the same issue, saying the same but for a time in it
// (core/closing.py CLOCK: "held 12 min", "held 13 min") fold into one row with their count and their first and last
// time, which opens to show each: a ledger written before the engine recorded such a reason once holds one
// `close.held` row per watch pass (STK-3667: every minute for 30 hours, an 85,236 px page, STK-3997). A long timeline
// keeps its first lines and its newest (core/issues.py `_cut`): the lines between are left out, and said so where
// they would be. It is a read of its own (/api/issue-history, STK-5472), drawn as it lands. Hooks kept: `.ip-tl`, `.tl[data-unit]`, `[data-fold]`, `.tl-each[data-fold-each]`, `.tl-gap[data-gap]`.
import * as React from "react";
import { Segmented } from "@/kit/controls";
import { ShowAll } from "@/kit/first-rows";
import { Badge, Card, Hint, Label, Row, Said } from "@/kit/parts";
import { cn } from "@/lib/cn";
import { useSearchParam } from "@/lib/search";
import { clockOrDay } from "@/lib/words";
import { useIssue, type History, type Line } from "./data";
import { IpRule } from "./rule";

const IP_CLOCK = /\b\d+(?= (?:min|minutes?|h|hours?|days?)\b)/g;
type Fold = { rule?: string | null; who: string; unit: string; said: string; rows: Line[] };
function folds(list: Line[]): Fold[] {
  const out: Fold[] = [];
  for (const t of list) {
    const last = out[out.length - 1], said = String(t.what).replace(IP_CLOCK, "#");
    if (last && last.rule === t.rule && last.who === t.who && last.unit === t.unit && last.said === said) last.rows.push(t);
    else out.push({ rule: t.rule, who: t.who, unit: t.unit, said, rows: [t] });
  }
  return out;
}

const ROW = "tl grid min-w-0 grid-cols-1 gap-px border-0 border-t border-solid border-border px-card py-gap text-small [overflow-wrap:anywhere] first:border-t-0 "
  + "roomy:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_minmax(0,8fr)] roomy:gap-stack";

export function Timeline({ h }: { h: History }) {
  const { d, unfolded, toggle } = useIssue();
  const [picked, setScope] = useSearchParam("scope");
  const scope = picked === "lineage" ? "lineage" : "here";
  const list = h.timeline[scope] || [], gap = h.timeline_gap?.[scope];
  const [first, newer] = gap ? [list.slice(0, gap.at), list.slice(gap.at)] : [[], list];
  const line = (t: Line, i: number, extra?: React.ReactNode) => (
    <div key={`${t.at} ${i}`} className={ROW} data-unit={t.unit}>
      <span className="mono font-code text-code">{clockOrDay(t.at)}</span>
      <Hint as="span" small={false}>{t.who === "mandately" ? "Mandately" : t.who}</Hint>
      <span>
        {scope === "lineage" && t.unit !== d.key ? <span className="mono font-code text-code">{`${t.unit} `}</span> : null}
        <Said text={t.what} />
        {t.from === "ui" ? <Badge className="ml-gap">From this page</Badge> : null}
        <IpRule r={t.cite} className="mt-px block" />
        {extra}
      </span>
    </div>
  );
  const fold = (f: Fold, i: number) => {
    if (f.rows.length < 2) return line(f.rows[0], i);
    const [newest, oldest] = [f.rows[0], f.rows[f.rows.length - 1]], key = `${scope} ${f.rule} ${f.unit} ${oldest.at}`, open = unfolded.has(key);
    const head = line(newest, i, (
      <span className="tl-fold mt-px flex flex-wrap items-center gap-x-gap gap-y-inline">
        <Hint as="span" small={false} data-fold={String(f.rows.length)}>{`Recorded ${f.rows.length} times, the first at ${clockOrDay(oldest.at)} and the last at ${clockOrDay(newest.at)}.`}</Hint>
        <ShowAll n={f.rows.length} all={open} onClick={() => toggle(key)} />
      </span>
    ));
    return open ? [head, <div key={`each ${key}`} className="tl-each border-0 border-t border-solid border-border bg-page" data-fold-each={String(f.rows.length)}>
      {f.rows.map((t, j) => line(t, j))}</div>] : head;
  };
  return (
    <section className="ip-tl grid min-w-0 gap-gap" aria-label="What happened">
      <Row className="spread justify-between">
        <Label>What happened</Label>
        <Segmented label="What happened: this issue or its whole lineage" options={[["here", "This issue"], ["lineage", "Whole lineage"]] as const}
          value={scope} onPick={(v) => setScope(v === "here" ? null : v)} />
      </Row>
      {list.length ? (
        <Card className="tl-list gap-0 p-0 wide:p-0">
          {folds(newer.slice().reverse()).map(fold)}
          {gap ? <p className={cn(ROW, "tl-gap hint m-0 block bg-page text-muted roomy:block")} data-gap={String(gap.lines)}>
            {`${gap.lines} ${gap.lines === 1 ? "line" : "lines"} between these are left out here. The trail you export holds every one.`}</p> : null}
          {folds(first.slice().reverse()).map((f, i) => fold(f, 100000 + i))}
        </Card>
      ) : <Hint>Nothing recorded yet.</Hint>}
    </section>
  );
}
