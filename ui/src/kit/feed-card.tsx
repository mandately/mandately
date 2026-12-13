// The feed's card (the Inbox's, the owner's look at its canvas, 2026-12-05; Overview's What is off since STK-5114): every
// card has the same parts in the same order, each left out when it has nothing to say, so the eye learns where each thing
// is. Its head: its kind as a tag, toned (`bad` red for a problem or something that broke, `warn` amber for late work, else
// the accent), what follows it (a key), then on the right who, its class and its age. Its title. What it asks or what
// is happening, with the lines its state adds. A banner that must stand out. The one box its kind needs. What happens
// with no answer, or what clears it, each a line with a clock (`FeedDue`). Its foot: its actions on the left, the reason
// for its place and its rule behind an info mark (`RuleTip`) on the right. Today's classes stay as test hooks (`.need`,
// `.need-h`, `.tag`, `.need-title`, `.need-ask`, `.need-box`, `.need-due`, `.need-f`, `.in-acts`, `.need-rules`).
import * as React from "react";
import { Popover } from "@base-ui/react/popover";
import { RuleRef, type Hooks, type Rule } from "@/kit/parts";
import { cn } from "@/lib/cn";
import { space } from "@/lib/theme";

type FeedTone = "bad" | "warn" | "accent";
const TAG: Record<FeedTone, string> = { bad: "text-danger", warn: "text-warning", accent: "text-accent" };

/** The card's box and its foot, which its skeleton (kit/shapes.tsx) shares. */
export const CARD = "grid min-w-0 gap-stack rounded-card border border-solid border-border bg-card p-card wide:p-card-wide";
export const FOOT = "flex min-w-0 flex-wrap items-center gap-x-stack gap-y-gap border-0 border-t border-solid border-border pt-stack";

export function FeedCard({ tag, tone = "accent", head, aside, title, banner, box, due, acts, why, label, hooks, className, children }: {
  tag: React.ReactNode; tone?: FeedTone;
  /** after the tag: the key, and any key beside it */
  head?: React.ReactNode;
  /** on the head's right: who, the class, the age */
  aside?: React.ReactNode;
  title?: React.ReactNode;
  /** what stands out over the box (a step's run that did not work) */
  banner?: React.ReactNode;
  /** the one box its kind needs */
  box?: React.ReactNode;
  /** what happens with no answer, or what clears it: `FeedDue` lines */
  due?: React.ReactNode;
  /** the foot's left: its replies and actions */
  acts?: React.ReactNode;
  /** the foot's right: the reason for its place, its rule and whom it waits on */
  why?: React.ReactNode;
  label: string; hooks?: Hooks; className?: string;
  /** what it asks, or what is happening, and the lines its state adds */
  children?: React.ReactNode;
}) {
  return (
    <article className={cn("need", CARD, className)}
      aria-label={label} {...hooks}>
      <div className="need-h flex min-w-0 flex-wrap items-center gap-x-gap gap-y-inline">
        <span className={cn("tag text-label font-semibold uppercase", TAG[tone])}>{tag}</span>
        {head}
        <span className="grow" aria-hidden="true" />
        {aside}
      </div>
      {title ? <h2 className="need-title m-0 max-w-reading text-subheading">{title}</h2> : null}
      {children ? <div className="need-ask grid min-w-0 max-w-reading gap-inline empty:hidden">{children}</div> : null}
      {banner}
      {box ? <div className="need-box grid min-w-0 gap-gap rounded-control border border-solid border-border bg-page px-stack py-gap">{box}</div> : null}
      {due ? <div className="need-due grid max-w-reading gap-inline text-small text-muted">{due}</div> : null}
      <div className={cn("need-f", FOOT)}>
        <div className="in-acts flex min-w-0 flex-wrap items-center gap-gap">{acts}</div>
        {why ? <div className="ml-auto flex min-w-0 items-center gap-gap">{why}</div> : null}
      </div>
    </article>
  );
}

/** A line of the card's foot-note: what happens with no answer, by when, or what clears it, beside a clock (`blank`:
 *  the clock's room, under a line that has one). */
export function FeedDue({ blank, children, ...rest }: Hooks & { blank?: boolean; children: React.ReactNode }) {
  return (
    <p className="m-0 flex items-start gap-inline" {...rest}>
      {blank ? <span className="size-icon shrink-0" aria-hidden="true" /> : <Clock />}
      <span>{children}</span>
    </p>
  );
}

/** A clock, beside what happens with no answer. */
function Clock() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="mt-nudge size-icon shrink-0 fill-none stroke-current">
      <circle cx="8" cy="8" r="6.2" strokeWidth="1.4" /><path d="M8 4.8V8l2.2 1.4" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

/** The rule behind a line, as an info mark: its file and key, with the file's docs, open on hover, on focus or on a tap
 *  (the kit's popover, kept inside the window). Its name to a screen reader says the rule, so it is read without
 *  opening. */
export function RuleTip({ rule }: { rule?: Rule | null }) {
  if (!rule) return null;
  return (
    <Popover.Root>
      <Popover.Trigger openOnHover delay={100} aria-label={`The rule behind it: ${rule.file} ${rule.key}`}
        data-rule={`${rule.file} ${rule.key}`}
        className="need-rule relative inline-grid size-icon shrink-0 cursor-help place-items-center rounded-full border-0 bg-transparent p-0 align-middle text-muted after:absolute after:-inset-3 after:content-[''] hovered:text-accent keyed:outline-2 keyed:outline-accent">
        <svg viewBox="0 0 16 16" aria-hidden="true" className="size-icon fill-none stroke-current">
          <circle cx="8" cy="8" r="6.2" strokeWidth="1.4" /><path d="M8 7.3v4" strokeWidth="1.4" strokeLinecap="round" />
          <circle cx="8" cy="4.9" r=".6" className="fill-current" strokeWidth="0" />
        </svg>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner side="top" sideOffset={space("inline")} collisionPadding={space("gap")} className="z-40">
          <Popover.Popup className="max-w-dialog rounded-control border border-solid border-border bg-card p-gap text-text shadow-overlay"
            data-rule-tip="">
            <RuleRef rule={rule} />
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}
