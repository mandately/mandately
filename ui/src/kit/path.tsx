// A path of steps across (today's studio.js `pathView`): the phases of a playbook, the stages of a project, the states
// of a change. Each step is one column of the same grid, a chevron each, with its kind, its name and a keyword, the
// people whose word ends it as marks where a screen names them, and what the stack read at it. A step a person picks is
// a tab of the path's tablist; the chosen settings go underneath. A long sentence never goes on a step. Under the
// `roomy` width the steps stack, square. Today's classes stay as test hooks (`.path`, `.pstep`, `.pstep-n`, `.pstep-s`,
// `.pstep-e`, `.pstep-p`, `.on`).
import * as React from "react";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";

export type Step = {
  /** its kind, above its name ("Stage", "End") */
  kind: string;
  name: string;
  /** its keyword, under its name ("ends on live") */
  sub: string;
  on?: boolean;
  /** it asks a person: its keyword stands out, with a dot */
  asks?: boolean;
  /** it holds a change not yet opened: a dot in its corner */
  changed?: boolean;
  /** optional: hatched until chosen */
  opt?: boolean;
  /** what it is, in a sentence, as its title */
  title?: string | null;
  /** the marks of the people whose word ends it (C's Who), their names said in its keyword already */
  people?: React.ReactNode;
  /** what the stack read at it ("2 now") */
  ev?: string | null;
  /** picks it: it is a tab */
  pick?: () => void;
  /** passed already: drawn in the accent's text (an issue's phase done, issue.js `ipPhases`) */
  done?: boolean;
  /** not taken at this stage: struck through */
  off?: boolean;
  /** a screen's own hooks on the step (`data-phase-state`) */
  hooks?: { [k: `data-${string}`]: string | undefined };
  demo?: string;
};

const CHEVRON = "roomy:[clip-path:polygon(0_0,calc(100%_-_var(--spacing-stack))_0,100%_50%,calc(100%_-_var(--spacing-stack))_100%,0_100%,var(--spacing-stack)_50%)]";
const FIRST = "roomy:first:rounded-l-card roomy:first:pl-card roomy:first:[clip-path:polygon(0_0,calc(100%_-_var(--spacing-stack))_0,100%_50%,calc(100%_-_var(--spacing-stack))_100%,0_100%)]";
const LAST = "roomy:last:rounded-r-card roomy:last:[clip-path:polygon(0_0,100%_0,100%_100%,0_100%,var(--spacing-stack)_50%)]";

export function PathView({ steps, label, mini, className }: { steps: readonly Step[]; label: string; mini?: boolean; className?: string }) {
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);
  const move = (e: React.KeyboardEvent, i: number) => {   // arrow keys move along the path, as a tablist's do
    const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    for (let j = (i + by + steps.length) % steps.length; j !== i; j = (j + by + steps.length) % steps.length) {
      if (steps[j].pick) { refs.current[j]?.focus(); steps[j].pick!(); return; }
    }
  };
  const chosen = Math.max(0, steps.findIndex((s) => s.on && s.pick));
  const picks = steps.some((s) => s.pick);            // a path nobody picks from is a list of its steps, not tabs
  return (
    <div role={picks ? "tablist" : "list"} aria-label={label} style={{ "--n": steps.length } as React.CSSProperties}
      className={cn("path min-w-0 gap-nudge", mini ? "mini flex flex-wrap"
        : "grid grid-cols-1 roomy:grid-cols-[repeat(var(--n),minmax(0,1fr))]", className)}>
      {steps.map((s, i) => {
        if (mini) return <MiniStep key={i} s={s} i={i} chosen={chosen} picks={picks} setRef={(el) => { refs.current[i] = el; }} move={move} />;
        const kids = (
          <>
            <span className="pstep-k truncate text-label font-semibold uppercase opacity-80" title={s.kind}>{s.kind}</span>
            <span className="pstep-n truncate font-semibold" title={s.name}>{s.name}</span>
            <span className={cn("pstep-s truncate text-small opacity-90", s.asks && "font-semibold opacity-100 before:mr-inline before:inline-block before:size-gap before:rounded-full before:align-middle before:content-['']",
              s.asks && (s.on ? "before:bg-on-accent" : "before:bg-accent"))} title={s.sub}>{s.sub}</span>
            {s.people ? <span className="pstep-p flex gap-inline" aria-hidden="true">{s.people}</span> : null}
            {s.ev === undefined || s.ev === null ? null : <span className="pstep-e truncate font-code text-code opacity-80" title={s.ev}>{s.ev}</span>}
          </>
        );
        const look = cn("pstep relative box-border flex min-w-0 flex-col justify-center gap-nudge rounded-control border-0 px-control-x py-control-y text-left font-text text-text",
          "roomy:min-h-[calc(var(--spacing-control)*2)] roomy:rounded-none roomy:py-control-y roomy:pl-card-wide roomy:pr-card-wide",
          mini && "roomy:min-h-[calc(var(--spacing-control)*1.6)]", CHEVRON, FIRST, LAST,
          s.on ? "on bg-accent text-on-accent" : "bg-muted/15",
          s.opt && !s.on && "opt bg-[repeating-linear-gradient(135deg,transparent_0_var(--spacing-inline),var(--color-border)_var(--spacing-inline)_var(--spacing-gap))]",
          s.done && !s.on && "done text-accent", s.off && !s.on && "off line-through opacity-70",
          s.asks && "asks", s.changed && "chg after:absolute after:right-card after:top-gap after:size-gap after:rounded-full after:bg-warning after:content-['']");
        return s.pick ? (
          <button key={i} ref={(el) => { refs.current[i] = el; }} type="button" role="tab" aria-selected={!!s.on} title={s.title || undefined}
            tabIndex={i === chosen ? 0 : -1} data-demo={s.demo} onClick={s.pick} onKeyDown={(e) => move(e, i)} {...s.hooks}
            className={cn(look, "cursor-pointer keyed:-outline-offset-4", !s.on && "hovered:bg-muted/25")}><InLink.Provider value>{kids}</InLink.Provider></button>
        ) : (
          <div key={i} role={picks ? undefined : "listitem"} aria-current={!picks && s.on ? "step" : undefined} className={look}
            title={s.title || undefined} {...s.hooks}>{kids}</div>
        );
      })}
    </div>
  );
}

// A compact strip (`mini`, today's `.mini.in-path`): each step one line, its kind small and muted, its name, its keyword
// and its time, at the kit's control height and small text; the chosen step filled. Steps that find no room go on to the
// next row (nothing scrolls sideways inside the page, tests/stack_page.py INSIDE); on a phone a long step wraps in itself.
function MiniStep({ s, i, chosen, picks, setRef, move }: { s: Step; i: number; chosen: number; picks: boolean;
  setRef: (el: HTMLButtonElement | null) => void; move: (e: React.KeyboardEvent, i: number) => void }) {
  const kids = (
    <>
      {s.kind ? <span className="pstep-k text-label font-semibold uppercase opacity-80">{s.kind}</span> : null}
      <span className="pstep-n font-semibold">{s.name}</span>
      {s.sub ? <span className={cn("pstep-s opacity-90", s.asks && "font-semibold opacity-100")}>{s.sub}</span> : null}
      {s.people ? <span className="pstep-p flex gap-inline" aria-hidden="true">{s.people}</span> : null}
      {s.ev === undefined || s.ev === null ? null : <span className="pstep-e font-code text-code opacity-80">{s.ev}</span>}
    </>
  );
  const look = cn("pstep relative box-border flex min-h-control min-w-0 max-w-full flex-wrap items-baseline gap-x-gap rounded-control border-0 wide:flex-nowrap wide:whitespace-nowrap px-control-x py-inline text-left font-text text-small text-text",
    "roomy:rounded-none roomy:pl-card roomy:pr-card-wide", CHEVRON, FIRST, LAST, s.on ? "on bg-accent text-on-accent" : "bg-muted/15",
    s.opt && !s.on && "opt bg-[repeating-linear-gradient(135deg,transparent_0_var(--spacing-inline),var(--color-border)_var(--spacing-inline)_var(--spacing-gap))]",
    s.asks && "asks", s.changed && "chg", s.done && !s.on && "done text-accent", s.off && !s.on && "off line-through opacity-70");
  return s.pick ? (
    <button ref={setRef} type="button" role="tab" aria-selected={!!s.on} title={s.title || undefined}
      tabIndex={i === chosen ? 0 : -1} data-demo={s.demo} onClick={s.pick} onKeyDown={(e) => move(e, i)} {...s.hooks}
      className={cn(look, "cursor-pointer items-center keyed:-outline-offset-4", !s.on && "hovered:bg-muted/25")}><InLink.Provider value>{kids}</InLink.Provider></button>
  ) : (
    <div role={picks ? undefined : "listitem"} aria-current={!picks && s.on ? "step" : undefined} className={cn(look, "items-center")}
      title={s.title || undefined} {...s.hooks}>{kids}</div>
  );
}
