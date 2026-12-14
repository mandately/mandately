// The skeletons that come with the kit's parts (STK-5450 build 4, design/kit/ board 4): each is its part's own box and
// lines (`Bone`, one line of a type at its height), so nothing moves when the data lands in its place. A table's is
// `TableState` "loading" (kit/parts.tsx). Each is hidden from a screen reader: the section says once that it reads
// (`aria-busy`, kit/section.tsx).
import { Chevron } from "./controls";
import { CARD, FOOT } from "./feed-card";
import { Metrics, TILE } from "./figures";
import { Bone, Card, WIDE } from "./parts";
import { Facts } from "./waits";

const lines = (n: number) => Array.from({ length: n }, (_, i) => i);
const BUTTON = "min-h-control w-number rounded-button";

/** A list's rows (kit/groups.tsx `OpenRow`): its chevron, its key, its title and its class. */
export function RowsSkeleton({ n = 3 }: { n?: number }) {
  return (
    <div aria-hidden="true" className="grid min-w-0">
      {lines(n).map((i) => (
        <div key={i} className="flex min-h-control min-w-0 items-start gap-x-gap border-0 border-b border-solid border-border px-card py-gap last:border-b-0">
          <span className="-ml-inline inline-grid size-control shrink-0 place-items-center text-muted"><Chevron className="-rotate-90" /></span>
          <span className="grid min-w-0 grow basis-0 gap-y-nudge">
            <span className="flex min-h-control items-center gap-gap"><Bone w="w-1/6" /><span className="min-w-0 grow"><Bone w={WIDE[i % 3]} /></span></span>
            <span className="-mt-inline"><Bone type="label" w={WIDE[(i + 1) % 3]} className="opacity-60" /></span>
          </span>
          <span className="flex min-h-control items-center"><Bone type="label" w="w-number" className="rounded-button" /></span>
        </div>
      ))}
    </div>
  );
}

/** Number tiles (kit/figures.tsx `Metric`): a label's line, a number's line, and the line under it. */
export function TilesSkeleton({ n = 3, sub = true }: { n?: number; sub?: boolean }) {
  return (
    <Metrics aria-hidden="true">
      {lines(n).map((i) => <div key={i} className={TILE}><Bone type="label" w="w-2/3" /><Bone type="number" w="w-1/3" />{sub ? <Bone w="w-1/2" /> : null}</div>)}
    </Metrics>
  );
}

/** A chart of bars per week (kit/figures.tsx `WeekBars`): its numbers' line, the chart's box at its height, its weeks'
 *  line. */
export function ChartSkeleton() {
  return (
    <div aria-hidden="true" className="grid min-w-0 grid-rows-[auto_var(--spacing-chart)_auto] gap-y-inline">
      <Bone w="w-1/4" /><span className="block rounded-control bg-muted/20 animate-pulse" />
      <span className="flex justify-between"><Bone w="w-1/6" /><Bone w="w-1/6" /></span>
    </div>
  );
}

/** A feed card (kit/feed-card.tsx `FeedCard`): its kicker, its title, its sentence and its words' row. */
export function FeedSkeleton({ n = 1 }: { n?: number }) {
  return (
    <>{lines(n).map((i) => (
      <div key={i} aria-hidden="true" className={CARD}>
        <Bone w="w-1/4" /><Bone type="subheading" w="w-1/2" /><Bone type="body" w="w-5/6" />
        <div className={FOOT}><Bone className={BUTTON} /><Bone className={BUTTON} /></div>
      </div>
    ))}</>
  );
}

/** A detail section: a card of its label (none with `label={false}`) and its facts (kit/waits.tsx `Facts`), a term
 *  and its value a line. */
export function FactsSkeleton({ n = 3, label = true, className }: { n?: number; label?: boolean; className?: string }) {
  return (
    <Card aria-hidden="true" className={className}>
      {label ? <Bone type="label" w="w-1/4" /> : null}
      <Facts>{lines(n).flatMap((i) => [<Bone key={`t${i}`} w="w-number" />, <Bone key={`v${i}`} w={WIDE[i % 3]} />])}</Facts>
    </Card>
  );
}
