// The three layers on every step (UI4) and the chosen step's card (today's shell.js `layer`, `layered`, `core`,
// `editRules`; studio.js `detail`, `colHead`, `keptIn`). Decide: what the team changes, in words, on the step it
// changes. Connect: a bridge, set once in Integrations and shown here as its status. Core: the engine's rules, collapsed
// under Advanced where they act, read-only until Edit rules. Today's hooks stay: `data-layer`, `data-core`, `.adv-h`
// with `aria-expanded`, `.adv-b`, `data-edit-rules`, `.detail`, `.dhead`, `.cols`, `.col`, `.col-h`, `.kept`, `.wide`.
import * as React from "react";
import { cn } from "@/lib/cn";
import { InLink } from "@/lib/in-link";
import { holdWhileSeeking, useSeeking } from "@/lib/reveal";
import { Button, Chevron } from "./controls";
import { DocsLink, FileLink } from "./link";
import { Breaks, Hint } from "./parts";
import { Label } from "./parts";

const LAYERS = { decide: "Decide", connect: "Connect", core: "Core" } as const;
type LayerKind = keyof typeof LAYERS | "ev";

/** A layer's chip: its square and its name (`ev` takes its own words: "How this stage goes · last 90 days"). */
export function Layer({ kind, children, className }: { kind: LayerKind; children?: React.ReactNode; className?: string }) {
  return (
    <span className={cn(`layer l-${kind} inline-flex items-center gap-inline text-label font-semibold uppercase text-muted`,
      kind !== "ev" && "shrink-0 whitespace-nowrap", className)}
      data-layer={kind === "ev" ? undefined : kind}>
      <i aria-hidden="true" className={cn("inline-block size-gap",
        kind === "decide" && "bg-accent", kind === "connect" && "border-2 border-solid border-accent",
        kind === "core" && "bg-muted", kind === "ev" && "bg-warning")} />
      {children ?? (kind === "ev" ? null : LAYERS[kind])}
    </span>
  );
}

/** Where a value comes from (UI30): its layer, its file and its key, and "not set" where the file leaves the key out
 *  (today's stages.js `fpFrom`, drawn on the Flows screens beside each value); `what` names the value first, as
 *  Spend's lines do ("cap: team · prices.yml · caps.agents.month", spend.js `spFrom`). */
export type From = { layer: string; file: string; key: string; set: boolean };
export function ValueFrom({ from, what, as = "p", className }: { from: From; what?: string; as?: "p" | "span"; className?: string }) {
  const Tag = as;
  return (
    <Tag className={cn("from m-0 font-code text-label text-muted", as === "span" && "block", className)} data-from={from.key}>
      {`${what ? `${what}: ` : ""}${from.layer} · `}<Breaks text={from.file} after={<DocsLink file={from.file} className="ms-inline" />} />{" · "}
      <Breaks text={from.key} />{from.set ? "" : ", not set"}
    </Tag>
  );
}

// Which folds are open, kept while the page is open (today's `D.adv`): a fold opened on one screen is open when the
// person comes back to it.
const OPEN = new Set<string>();

type Hooks = { [k: `data-${string}`]: string | undefined };

/** A part folded until asked for (the sweep's rule 4: what is rarely changed starts folded): its title, drawn as given,
 *  in a heading (`as`, h3 unless the fold sits at the page's top, h2: it takes nothing of a heading's look, not the
 *  theme's heading font or balanced wrap), so the page's outline keeps it; what it holds in
 *  a line (`sub`); its chevron, as every fold of the page opens (kit/groups: no Show or Hide of its own, the owner's look
 *  of 2026-12-07). Closed at rest; open or shut, it stays so by `id` while the page is open. The title is
 *  the button's name and `sub` its description, so a test finds it by its title. A screen that keeps its folds itself
 *  (Overview, per person) or opens one from elsewhere passes `open` and `onOpenChange`. While Go to seeks a setting
 *  (lib/reveal.ts), a closed fold draws what it holds hidden, and opens if the setting is in it. Hooks: `.adv-h`
 *  (`aria-expanded`), `.adv-b` (what it holds, drawn only while open, or hidden while a setting
 *  is sought), and the screen's own on the fold. */
export function Fold({ id, title, count, sub, as: Tag = "h3", mark, aside, hooks, open, onOpenChange, children }: {
  id: string; title: string; sub?: React.ReactNode; as?: "h2" | "h3" | "h4";
  /** how many it holds, after its title (a fold that reads on open, kit/section.tsx `ReadFold`) */
  count?: number;
  /** beside the title, before Show: Advanced's Core chip */
  mark?: React.ReactNode;
  /** beside the head, outside its button: a row's own links (a train's issue) */
  aside?: React.ReactNode;
  hooks?: Hooks;
  /** the fold kept by the screen: whether it is open, and its change */
  open?: boolean; onOpenChange?: (open: boolean) => void;
  children: React.ReactNode | (() => React.ReactNode);
}) {
  const [at, setAt] = React.useState(() => ({ id, shown: OPEN.has(id) }));
  if (at.id !== id) setAt({ id, shown: OPEN.has(id) });     // the same place drawing another fold (another phase): its own state
  const shown = open ?? (at.id === id ? at.shown : OPEN.has(id));
  const setShown = (v: boolean) => setAt({ id, shown: v });
  const uid = React.useId().replace(/[^A-Za-z0-9_-]+/g, "-");
  const flip = () => {
    if (open !== undefined) return onOpenChange?.(!open);
    if (shown) OPEN.delete(id); else OPEN.add(id);
    setShown(!shown);
  };
  // Go to's setting (lib/reveal.ts): while it is sought, a closed fold draws what it holds, hidden, and opens if it holds it
  const [body, seeking] = useHeld(!shown, () => {
    if (open !== undefined) return onOpenChange?.(true);
    OPEN.add(id);
    setShown(true);
  });
  const head = (
    <Tag className={cn("m-0 [font:inherit] [text-wrap:inherit]", aside != null && "min-w-0 grow")}>
      <button type="button" className="adv-h group box-border flex w-full cursor-pointer items-start gap-gap border-0 bg-transparent p-0 text-left font-text text-text"
        aria-expanded={shown} aria-controls={shown ? `adv-${uid}` : undefined} aria-label={count === undefined ? title : `${title} ${count}`}
        aria-describedby={sub ? `adv-s-${uid}` : undefined} onClick={flip}>
        <InLink.Provider value>
          <Chevron className={cn("chev mt-inline shrink-0 text-muted transition-transform", !shown && "-rotate-90")} />
          <span className="adv-t grid min-w-0 grow gap-px">
            <span className="strong font-semibold group-hover:text-accent">{title}{count === undefined ? null : <span className="font-normal text-muted">{` ${count}`}</span>}</span>
            {sub ? <Hint as="span" id={`adv-s-${uid}`}>{sub}</Hint> : null}
          </span>
          {mark}
        </InLink.Provider>
      </button>
    </Tag>
  );
  return (
    <div className="adv fold grid min-w-0 gap-gap" {...hooks}>
      {aside != null ? <div className="fold-head flex min-w-0 flex-wrap items-start justify-between gap-gap">{head}{aside}</div> : head}
      {shown || seeking ? <div ref={body} id={`adv-${uid}`} hidden={!shown} className="adv-b grid min-w-0 gap-stack pl-card-wide">{typeof children === "function" ? children() : children}</div> : null}
    </div>
  );
}

/** A part a screen does not draw now (another tab, phase or table): while Go to seeks a setting (lib/reveal.ts), drawn
 *  hidden, and opened by `open` if it holds the setting; else nothing. */
export function Held({ open, children }: { open: () => void; children: React.ReactNode }) {
  const [body, seeking] = useHeld(true, open);
  return seeking ? <div ref={body} hidden>{children}</div> : null;
}

/** Whether a part drawn `shut` draws what it holds, hidden, while Go to seeks a setting, and the ref of that body,
 *  which `open` opens if it holds the setting. */
function useHeld(shut: boolean, open: () => void) {
  const body = React.useRef<HTMLDivElement>(null), seeking = useSeeking() && shut;
  React.useEffect(() => (seeking && body.current ? holdWhileSeeking(body.current, open) : undefined));
  return [body, seeking] as const;
}

/** Core: what most teams never change, collapsed where it acts (a Fold: "Advanced: " before its title, the Core chip,
 *  `data-core`). Show opens it; Hide closes it. */
export function Advanced({ id, title, sub, as, children }: {
  id: string; title: string; sub: string; as?: "h2" | "h3" | "h4"; children: React.ReactNode | (() => React.ReactNode);
}) {
  return (
    <Fold id={id} title={`Advanced: ${title}`} sub={sub} as={as} mark={<Layer kind="core" className="mt-inline" />}
      hooks={{ "data-core": id }}>{children}</Fold>
  );
}

/** Edit rules: the step's fields in place, or back to reading them. A change of the rules, so marked as one. Go to
 *  presses it for a setting under `opens` that only editing draws (lib/reveal.ts). */
export function EditRules({ editing, onToggle, hooks, opens }: {
  editing: boolean; onToggle: () => void; hooks?: { [k: `data-${string}`]: string | undefined }; opens?: string;
}) {
  return (
    <Button tone={editing ? "primary" : "quiet"} startsChange data-opens={opens} {...(hooks || { "data-edit-rules": "" })}
      onClick={onToggle}>{editing ? "Done editing" : "Edit rules"}</Button>
  );
}

/** A column's head: its layer's label and the question it answers. */
export function ColHead({ label, question }: { label: string; question: string }) {
  return (
    <>
      <Label>{label}</Label>
      <p className="col-h m-0 font-semibold">{question}</p>
    </>
  );
}

/** A value of the chosen step that the rules give and nobody changes here: its label beside it on a wide screen, above it
 *  on a phone (studio.js `field` over a read-only value). */
export function DetailFact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="d-field grid min-w-0 gap-inline wide:grid-cols-[var(--spacing-number)_minmax(0,1fr)] wide:items-center wide:gap-gap">
      <span className="d-label text-small font-medium">{label}</span>{children}
    </div>
  );
}

/** Where a step's rules are kept: each file, opened in Settings > Files. */
function KeptIn({ files }: { files: readonly string[] }) {
  return (
    <p className="kept m-0 text-small text-muted">
      Kept in {files.map((p, i) => (
        <React.Fragment key={p}>{i ? ", " : ""}<FileLink path={p} className="mono font-code text-code">{`.mandately/${p}`}</FileLink></React.Fragment>
      ))}
    </p>
  );
}

/** The chosen step: its kind, name and what it is, where its rules are kept, its columns side by side (one under the
 *  other under the `roomy` width), then what spans them (`wide`, each a `DetailWide`). */
export function Detail({ kind, name, about, files, cols, wide }: {
  kind: string; name: string; about?: React.ReactNode; files?: readonly string[]; cols: readonly React.ReactNode[]; wide?: React.ReactNode;
}) {
  return (
    <section className="s-card detail grid min-w-0 rounded-card border border-solid border-border bg-card" aria-label={`The chosen step: ${name}`}>
      <div className="dhead flex flex-wrap items-start justify-between gap-x-card-wide gap-y-gap border-0 border-b border-solid border-border p-card wide:p-card-wide">
        <div className="dhead-t grid max-w-reading gap-inline">
          <Label>{kind}</Label>
          <h2 className="m-0 text-heading">{name}</h2>
          {about ? <Hint>{about}</Hint> : null}
        </div>
        {files && files.length ? <KeptIn files={files} /> : null}
      </div>
      <Cols cols={cols} />
      {wide}
    </section>
  );
}

/** A step's columns side by side, one under the other under the `roomy` width. */
export const Cols = ({ cols }: { cols: readonly React.ReactNode[] }) => (
  <div className="cols grid min-w-0 grid-cols-1 roomy:grid-cols-[repeat(var(--cols),minmax(0,1fr))]" style={{ "--cols": cols.length } as React.CSSProperties}>
    {cols.map((c, i) => (
      <div key={i} className="col flex min-w-0 flex-col gap-stack border-0 border-solid border-border p-card wide:p-card-wide [&+&]:border-t roomy:[&+&]:border-t-0 roomy:[&+&]:border-l">{c}</div>
    ))}
  </div>
);

/** What spans a step's columns: its milestones, how it went, its Advanced fold. */
export function DetailWide({ children, className, ...rest }: React.HTMLAttributes<HTMLDivElement> & { [k: `data-${string}`]: string | undefined }) {
  return <div className={cn("wide grid min-w-0 gap-stack border-0 border-t border-solid border-border p-card wide:p-card-wide", className)} {...rest}>{children}</div>;
}
