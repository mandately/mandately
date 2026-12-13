// A press that asks first (16_ui_kit.md "Clicks": a click that confirms opens a popover on its button): Propose, Rerun,
// Not now, Make the control issue. The question and its Yes and Cancel are drawn in a popover inside the part's own
// box, so a row's `.confirm` holds them as today's `.confirm word-q` did; a question can carry a field (Not now's how
// long). The screen holds what happens on Yes (its change, through the one mutation handler) and says it was done; a
// refusal shows under the button in the stack's words. A person's word has its own part with its own words (word.tsx).
//
// The question stays open while the screen's read lands under it (STK-3915, STK-3123): its open state is the screen's
// (`open`, `onOpenChange`), kept while the part stays drawn.
import * as React from "react";
import { Popover } from "@base-ui/react/popover";
import { cn } from "@/lib/cn";
import { useInPlace } from "@/lib/query";
import { Button, Key } from "./controls";
import { space } from "@/lib/theme";
import { Said, Status, type Hooks } from "./parts";

export const QUESTION = "confirm word-q grid gap-gap rounded-card border border-solid border-accent bg-card p-card text-text";

export function Confirm({ label, tone = "quiet", question, children, yes, no = "Cancel", onYes, busy, refused, disabled, open,
  onOpenChange, title, className, askHooks, yesHooks, buttonHooks, keys, "aria-describedby": describedBy, ...rest }: Hooks & {
  /** the button's words */
  label: React.ReactNode;
  tone?: "quiet" | "primary";
  /** the question, a server's sentence with its code as code */
  question: string;
  /** what the question holds beside its words (a field) */
  children?: React.ReactNode;
  /** the button that does it, its words */
  yes: string;
  no?: string;
  onYes: () => void;
  /** Yes on its way: the question stays, its Yes busy */
  busy?: boolean;
  /** the stack's words when it refused */
  refused?: React.ReactNode;
  disabled?: boolean;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** the question's name to a screen reader ("Propose Allow class C to start alone") */
  title?: string;
  /** today's hooks on the open question's box, on its Yes and on the button that opens it (`data-use-own-confirm`,
   *  `data-make-control-yes`, `data-make-control-ask`) */
  askHooks?: Hooks; yesHooks?: Hooks; buttonHooks?: Hooks;
  /** the line beside the button that says why it is off, for a screen reader (Use its own token, Require it on main) */
  "aria-describedby"?: string;
  /** its Yes and Cancel show their keys, Enter and Esc (a word opened by its number key, kit/word.tsx `Words`) */
  keys?: boolean;
  className?: string;
}) {
  const holder = React.useRef<HTMLSpanElement>(null);
  const first = React.useRef<HTMLButtonElement>(null);
  return (
    <span ref={holder} className={cn("ask inline-grid min-w-0 justify-items-start gap-inline", className)} {...rest}>
      <Popover.Root open={open} onOpenChange={(o) => { if (!busy) onOpenChange(o); }}>
        <Popover.Trigger disabled={disabled} render={<Button tone={tone} aria-describedby={describedBy} {...buttonHooks} />}>{label}</Popover.Trigger>
        <Popover.Portal container={holder}>
          <Popover.Positioner sideOffset={space("inline")} align="start" positionMethod="fixed" className="z-40">
            <Popover.Popup initialFocus={first} aria-label={title || question} {...(open ? askHooks : {})}
              // the question is `.confirm`, with its hooks, while it asks: on Cancel it is gone at once, as today's,
              // while the popover leaves
              className={(s) => (s.open ? cn(QUESTION, "w-[min(var(--role-size-panel),calc(100vw-2*var(--role-space-card)))] shadow-overlay") : "hidden")}>
              {children}
              <p className="q m-0 text-small"><Said text={question} /></p>
              <div className="flex flex-wrap items-center gap-gap">
                <Button ref={first} tone="primary" busy={busy} onClick={onYes} {...yesHooks}>{yes}{keys ? <Key>Enter</Key> : null}</Button>
                <Popover.Close render={<Button tone="ghost" disabled={busy} />}>{no}{keys ? <Key>Esc</Key> : null}</Popover.Close>
              </div>
            </Popover.Popup>
          </Popover.Positioner>
        </Popover.Portal>
      </Popover.Root>
      {refused ? <Status tone="bad">{typeof refused === "string" ? <Said text={refused} /> : refused}</Status> : null}
    </span>
  );
}

/** A change asked behind Confirm (lib/query.ts `useInPlace`), with the question's open state: the stack's answer closes
 *  it, and so does a refusal, said under the button, unless the question `stays` open over it. `ask` is Confirm's. */
export function useAsk<T>(call: () => Promise<T>, done?: (r: T) => void, reads?: readonly string[], stays?: boolean) {
  const [open, setOpen] = React.useState(false);
  const m = useInPlace(call, (r) => { setOpen(false); done?.(r); }, reads, stays ? undefined : () => setOpen(false));
  return { m, ask: { open, onOpenChange: (o: boolean) => { setOpen(o); if (o) m.reset(); }, busy: m.isPending, onYes: () => m.mutate() } };
}
