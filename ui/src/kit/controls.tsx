// The kit's controls. Each keeps today's element and accessible name (inventory section 4: tests click buttons by
// name, fill fields by label, `select_option` native selects, `.check(` native checkboxes, and read `aria-checked` on a
// radio or a switch), with today's class beside the kit's (`btn`, `s-in`, `sw`, `sseg`) as a test hook only.
//
// Three looks a person must tell apart (the UI kit's plan, STK-4284, rule 3): an editable field is the brightest ground on its card
// with a strong edge; read-only sits flat on the card with a dashed edge, its value at full contrast; off (disabled)
// sinks to the page's colour with a hairline and muted words.
import { Hint } from "./parts";
import * as React from "react";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";
import { useRights } from "@/lib/rights";

type Demo = { "data-demo"?: string };

// --- buttons ------------------------------------------------------------------------------------------------------
// A button keeps its width in a row as one line of words (it never shrinks for its neighbours), but never grows past the
// box it sits in: a label longer than that wraps inside the button, centred, and the button grows taller (STK-5638: a
// step's "Run the commands in the details with your own access on the board" ran past its card on a phone).
const BUTTON = {
  base: "btn inline-flex justify-self-start min-h-control max-w-full shrink-0 items-center justify-center gap-gap rounded-button border border-solid px-card py-inline "
    + "font-text text-small font-medium text-center cursor-pointer no-underline transition-colors "
    + "disabled:cursor-not-allowed disabled:bg-disabled disabled:border-border disabled:text-disabled-text "
    + "busy:cursor-progress",
  quiet: "border-input-border bg-card text-text hovered:border-text",
  primary: "primary border-accent bg-accent text-on-accent hovered:bg-accent-hover hovered:border-accent-hover",
  ghost: "ghost border-transparent bg-transparent text-muted hovered:text-text",
  danger: "danger border-danger bg-card text-danger hovered:bg-page",
} as const;

export type ButtonTone = "quiet" | "primary" | "ghost" | "danger";
/** The Button's look in a tone, for a part drawn as another element with the same look (a link: link.tsx `LinkButton`). */
export const buttonLook = (tone: ButtonTone = "quiet") => cn(BUTTON.base, BUTTON[tone]);
/** A button that reads as a link in its sentence (`.linklike`: a section's name, Edit in a sentence), with what the
 *  place adds (its size, its weight). */
export const linkLook = (more?: string) => cn("linklike cursor-pointer border-0 bg-transparent p-0 text-accent underline", more);
/** The menu's line (shell/Menu.tsx), and a section link in the menu's look (kit/section.tsx `SectionLinks`). */
export const MENU_LINE = "item group relative box-border flex min-h-menu-line w-full items-center gap-gap rounded-control px-control-x py-0 "
  + "text-left font-text text-small text-text no-underline pointer-coarse:min-h-tap hovered:bg-card hovered:text-text";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & Demo & {
  tone?: ButtonTone;
  /** a press on its way: the button stays, says it is busy and takes no second press */
  busy?: boolean;
  /** it starts a change (shell.js `startsChange`): marked `data-starts-change` and switched off for a person who may
   *  change nothing (lib/rights.ts); the screen says why once (`ReadOnlySays`) */
  startsChange?: boolean;
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { tone = "quiet", busy, startsChange, className, type = "button", disabled, onClick, children, ...rest }, ref) {
  const starts = useRights().starts(disabled);
  return (
    <button ref={ref} type={type} disabled={startsChange ? starts.disabled : disabled} aria-busy={busy || undefined}
      data-starts-change={startsChange ? "" : undefined}
      className={cn(BUTTON.base, BUTTON[tone], className)}
      onClick={busy ? (e) => e.preventDefault() : onClick} {...rest}>
      {busy ? <span aria-hidden="true" className="size-icon shrink-0 rounded-full border-2 border-solid border-current border-r-transparent animate-spin" /> : null}
      <InLink.Provider value>{children}</InLink.Provider>
    </button>
  );
});

// --- fields -------------------------------------------------------------------------------------------------------
export const FIELD = "s-in block w-full min-w-0 min-h-control rounded-control border border-solid border-input-border "
  + "bg-input px-control-x py-control-y font-text text-body text-text placeholder:text-muted transition-colors "
  + "hovered:border-text "
  + "focused:outline-2 focused:outline-solid focused:outline-focus-ring focused:outline-offset-0 focused:border-focus-ring "
  + "ro:bg-read-only ro:border-dashed ro:border-read-only-border ro:text-text "
  + "disabled:bg-disabled disabled:border-border disabled:text-disabled-text disabled:cursor-not-allowed "
  + "invalid:border-danger invalid:focused:outline-danger";

type FieldExtra = Demo & { invalid?: boolean };

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement> & FieldExtra>(
  function Input({ className, invalid, type = "text", ...rest }, ref) {
    return <input ref={ref} type={type} aria-invalid={invalid || undefined} className={cn(FIELD, className)} {...rest} />;
  });

export const Textarea = React.forwardRef<HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement> & FieldExtra>(function Textarea({ className, invalid, ...rest }, ref) {
  return <textarea ref={ref} aria-invalid={invalid || undefined}
    className={cn(FIELD, "font-code text-code", className)} {...rest} />;
});

/** A number with its unit after it (today's `numIn`): empty means unset. */
export function NumberInput({ unit, className, ...rest }: React.InputHTMLAttributes<HTMLInputElement> & FieldExtra
  & { unit?: string }) {
  const field = <Input type="number" inputMode="decimal" min={0} step="any" className={cn("num w-number", className)}
    {...rest} />;
  return unit ? <span className="num-u inline-flex items-center gap-gap text-small text-muted">{field}<span>{unit}</span></span>
    : field;
}

// A native select, so a phone shows its own picker and tests keep `select_option` (decision 2). Read-only: shown at full
// contrast and focusable, its value unchangeable (a native select has no `readonly`).
type SelectProps = React.SelectHTMLAttributes<HTMLSelectElement> & FieldExtra & {
  options: readonly (readonly [string, string])[];
  readOnly?: boolean;
};

export const NativeSelect = React.forwardRef<HTMLSelectElement, SelectProps>(function NativeSelect(
  { options, readOnly, invalid, className, onChange, onKeyDown, onMouseDown, ...rest }, ref) {
  const hold = (e: React.SyntheticEvent) => e.preventDefault();
  return (
    <span className="relative inline-grid w-full min-w-0">
      <select ref={ref} aria-invalid={invalid || undefined} aria-readonly={readOnly || undefined}
        data-read-only={readOnly ? "" : undefined}
        className={cn(FIELD, "sel appearance-none pr-section cursor-pointer ro:cursor-default", className)}
        onChange={readOnly ? hold : onChange}
        onMouseDown={readOnly ? hold : onMouseDown}
        onKeyDown={readOnly ? (e) => { if (e.key !== "Tab") e.preventDefault(); } : onKeyDown} {...rest}>
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
      <Chevron className="pointer-events-none absolute right-control-x top-0 bottom-0 my-auto text-muted" />
    </span>
  );
});

export function Chevron({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className={cn("size-icon fill-none stroke-current", className)}>
      <path d="M4 6l4 4 4-4" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// --- checkbox, switch, radio group ---------------------------------------------------------------------------------
const BOX = "peer size-check shrink-0 appearance-none rounded-control border border-solid border-input-border bg-input "
  + "grid place-content-center cursor-pointer transition-colors "
  + "checked:bg-accent checked:border-accent hovered:border-text checked:hovered:bg-accent-hover "
  + "ro:bg-read-only ro:border-dashed ro:border-read-only-border ro:checked:bg-read-only ro:cursor-default "
  + "disabled:bg-disabled disabled:border-border disabled:cursor-not-allowed disabled:checked:bg-disabled "
  + "invalid:border-danger";

/** A native checkbox and its words (decision 2): the tick is drawn over it, so `.check(` and its label keep working. */
export function Checkbox({ label, readOnly, invalid, className, onChange, onClick, ...rest }:
  Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> & FieldExtra & { label?: React.ReactNode }) {   // copy-lint: allow (a prop's name)
  const box = (
    <span className="relative inline-grid size-check shrink-0">
      <input type="checkbox" aria-invalid={invalid || undefined} aria-readonly={readOnly || undefined}
        data-read-only={readOnly ? "" : undefined} className={cn(BOX, className)}
        onClick={readOnly ? (e) => e.preventDefault() : onClick} onChange={readOnly ? undefined : onChange}
        readOnly={readOnly} {...rest} />
      <svg viewBox="0 0 16 16" aria-hidden="true"
        className="pointer-events-none absolute inset-0 m-auto size-icon fill-none stroke-on-accent opacity-0 peer-checked:opacity-100 peer-disabled:stroke-disabled-text peer-data-read-only:stroke-text">
        <path d="M3.5 8.5l3 3 6-7" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
  if (!label) return box;
  return (
    <label className={cn("check inline-flex items-center gap-gap cursor-pointer",
      rest.disabled && "cursor-not-allowed text-disabled-text")}>{box}<span>{label}</span></label>
  );
}

/** A switch: today's `sw`, a button with role switch and `aria-checked`. */
export function Switch({ on, label, onChange, disabled, readOnly, className, ...rest }: Demo & {
  on: boolean; label: string; onChange?: (on: boolean) => void; disabled?: boolean; readOnly?: boolean;
  className?: string; id?: string; "aria-describedby"?: string;
} & { [k: `data-${string}`]: string | undefined }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled}
      aria-readonly={readOnly || undefined} data-read-only={readOnly ? "" : undefined}
      onClick={readOnly ? undefined : () => onChange?.(!on)}
      className={cn("sw relative inline-block shrink-0 w-switch-w h-switch-h rounded-button border border-solid cursor-pointer transition-colors",
        on ? "sw-on bg-accent border-accent hovered:bg-accent-hover" : "bg-input border-input-border hovered:border-text",
        "ro:cursor-default ro:border-dashed ro:border-read-only-border ro:bg-read-only",
        "disabled:cursor-not-allowed disabled:bg-disabled disabled:border-border", className)} {...rest}>
      <span aria-hidden="true" className={cn("absolute top-0 bottom-0 my-auto size-knob rounded-full",
        on ? "right-nudge bg-on-accent" : "left-nudge bg-input-border",
        disabled && (on ? "bg-disabled-text" : "bg-border"), readOnly && (on ? "bg-text" : "bg-read-only-border"))} />
    </button>
  );
}

/** One option of a Segmented: its value and words, and what it is in a sentence as its title (a playbook's `when`:
 *  issue.js `opts`), or the same as an object, which may also be switched off on its own (`disabled`). */
type SegOption<T extends string> = readonly [T, string] | readonly [T, string, string | null | undefined]
  | { value: T; label: string; title?: string | null; disabled?: boolean };

/** One choice of a few, side by side: today's `seg`, a radiogroup of buttons with role radio and `aria-checked`
 *  (tests read the attribute: a native radio has none). Arrow keys move the choice, one tab stop for the group. An
 *  option switched off on its own is drawn and announced as off, and the arrow keys pass over it; the rest stay. */
/** A tablist's arrow keys on item `i` of `n`: the next item the arrow points to that `may` take it, round from the end,
 *  handed to `go`; any other key does nothing. */
export function arrowTo(e: React.KeyboardEvent, i: number, n: number, go: (j: number) => void, may = (_j: number) => true) {
  const by = ({ ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 } as Record<string, number>)[e.key];
  if (!by) return;
  e.preventDefault();
  for (let j = (i + by + n) % n; j !== i; j = (j + by + n) % n) if (may(j)) return go(j);
}

/** Whether a key pressed belongs to what has the keyboard (a field, a question, a dialog), not to the page's keys. */
export const typing = (t: EventTarget | null) => t instanceof Element
  && !!t.closest("input, textarea, select, [contenteditable=true], [role=dialog], .confirm");

/** A key that does it, on its button (`1`, Enter, Esc): in the button's own colour, hidden on a phone, where there are
 *  no keys, and from a screen reader, which reads the button's name alone. */
export const Key = ({ children }: { children: React.ReactNode }) => (
  <kbd aria-hidden="true" className="rounded-control border border-solid border-current/40 px-inline font-code text-label font-normal max-wide:hidden">{children}</kbd>
);

export function Segmented<T extends string>({ options, value, onPick, label, disabled, readOnly, className, demo, opens }: {
  options: readonly SegOption<T>[]; value: T | null | undefined; onPick?: (v: T) => void; label: string;
  disabled?: boolean; readOnly?: boolean; className?: string; demo?: string;
  /** what each choice draws, for Go to (`data-opens`, lib/reveal.ts) */
  opens?: (v: T) => string | undefined;
}) {
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);
  const opts = options.map((o) => ("value" in o ? { title: null, disabled: false, ...o } : { value: o[0], label: o[1], title: o[2] ?? null, disabled: false }));
  const off = (i: number) => !!disabled || opts[i].disabled;
  const chosen = opts.findIndex((o) => o.value === value);
  const at = chosen >= 0 && !off(chosen) ? chosen : Math.max(0, opts.findIndex((_, i) => !off(i)));   // the tab stop
  const move = (e: React.KeyboardEvent, i: number) => readOnly || arrowTo(e, i, opts.length, (j) => { refs.current[j]?.focus(); onPick?.(opts[j].value); },
    (j) => !off(j));
  return (
    <div role="radiogroup" aria-label={label} aria-readonly={readOnly || undefined} aria-disabled={disabled || undefined}
      data-read-only={readOnly ? "" : undefined}
      className={cn("sseg inline-flex justify-self-start flex-wrap gap-px rounded-button border border-solid border-input-border bg-input p-nudge",
        "ro:border-dashed ro:border-read-only-border ro:bg-read-only", disabled && "bg-disabled border-border", className)}>
      {opts.map(({ value: v, label: t, title }, i) => {
        const on = v === value;
        return (
          <button key={v} ref={(el) => { refs.current[i] = el; }} type="button" role="radio" aria-checked={on} title={title || undefined}
            tabIndex={i === at ? 0 : -1} disabled={off(i)} data-demo={i === 0 ? demo : undefined} data-opens={opens?.(v)}
            data-read-only={readOnly ? "" : undefined}
            onClick={readOnly ? undefined : () => onPick?.(v)} onKeyDown={(e) => move(e, i)}
            className={cn("rounded-button border-0 px-control-x py-inline font-text text-small font-medium leading-none cursor-pointer transition-colors",
              on ? "on bg-accent text-on-accent" : "bg-transparent text-muted hovered:text-text",
              "keyed:outline-offset-0 ro:cursor-default", readOnly && on && "bg-text text-card",
              "disabled:cursor-not-allowed disabled:bg-transparent disabled:text-disabled-text",
              off(i) && on && "disabled:bg-border disabled:text-text")}>{t}</button>
        );
      })}
    </div>
  );
}

// --- a labelled field --------------------------------------------------------------------------------------------
/** A field with its label above and its hint or problem below (today's `field`, `.d-field`): the label names the
 *  control for `get_by_label`. */
export function Field({ label, hint, problem, children, className, id }: {
  label: React.ReactNode; hint?: React.ReactNode; problem?: React.ReactNode; children: React.ReactElement;
  className?: string; id?: string;
}) {
  const auto = React.useId();
  const fid = id || auto;
  const say = problem ? `${fid}-problem` : hint ? `${fid}-hint` : undefined;
  const control = React.cloneElement(children as React.ReactElement<Record<string, unknown>>, {
    id: fid, "aria-describedby": say, ...(problem ? { invalid: true } : {}),
  });
  return (
    <div className={cn("d-field grid gap-inline min-w-0", className)}>
      <label htmlFor={fid} className="d-label text-small font-medium text-text">{label}</label>
      {control}
      {problem ? <p id={say} role="alert" className="status bad m-0 text-small text-danger">{problem}</p>
        : hint ? <Hint id={say}>{hint}</Hint> : null}
    </div>
  );
}
