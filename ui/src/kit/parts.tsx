// The kit's parts that show rather than take a value. Each was drawn by hand in each screen before (inventory section
// 5: tabs in 9 files, tables in 12, badges in 18, banners in 11, chips in 13, inline confirms in 7); a screen now takes
// these. Today's class names stay on each as test hooks (`badge`, `chip`, `confirm`, `banner`, `diff`, `status bad`).
import * as React from "react";
import { Tabs as BaseTabs } from "@base-ui/react/tabs";
import { cn } from "@/lib/cn";
import { useShownSession } from "@/lib/rights";
import { Button } from "./controls";
import { DocsLink, OutLink } from "./link";

export type Tone = "neutral" | "ok" | "warn" | "bad";
const TONE_TEXT: Record<Tone, string> = { neutral: "text-muted", ok: "text-accent", warn: "text-warning", bad: "text-danger" };
const TONE_EDGE: Record<Tone, string> = { neutral: "border-border", ok: "border-accent", warn: "border-warning", bad: "border-danger" };

/** Today's test hooks a part carries onto its element: `data-*` only. */
export type Hooks = { [k: `data-${string}`]: string | number | boolean | undefined };

// --- words with code in them ------------------------------------------------------------------------------------
/** A server's sentence as the page says it: each `x` in backticks drawn as code (admin.js `codeIn`). */
export function Said({ text }: { text: string }) {
  const parts = text.split(/`([^`]+)`/);
  return <>{parts.map((p, i) => (i % 2 ? <code key={i} className="ic rounded-control bg-page px-inline font-code text-code">{p}</code> : p))}</>;
}

// --- a label and a row ---------------------------------------------------------------------------------------------
/** A small label over what it names: uppercase, muted (`.lbl`; a section's, a column's, a field's group). */
export function Label({ children, as: Tag = "p", className, ...rest }: Hooks & {
  children: React.ReactNode; as?: "p" | "span"; className?: string; id?: string;
}) {
  return <Tag className={cn("lbl m-0 text-label font-semibold uppercase text-muted", className)} {...rest}>{children}</Tag>;
}

/** Parts side by side that wrap when the room runs out (`.row`): buttons, a rule beside its file, a name and its badge.
 *  A screen's own hook goes in `className`. */
export function Row({ children, className, ...rest }: React.HTMLAttributes<HTMLDivElement> & Hooks) {
  return <div className={cn("row flex min-w-0 flex-wrap items-center gap-gap", className)} {...rest}>{children}</div>;
}

// --- card, badge, chip ---------------------------------------------------------------------------------------------
export function Card({ className, children, ...rest }: React.HTMLAttributes<HTMLElement> & Hooks) {
  return <section className={cn("s-card grid gap-stack min-w-0 rounded-card border border-solid border-border bg-card p-card wide:p-card-wide", className)} {...rest}>{children}</section>;
}

/** A card that opens with its heading: a part of a screen, named by its heading for a screen reader (`label` where
 *  the heading is more than words). */
export function TitledCard({ title, label, className, children, ...rest }: Hooks & {
  title: React.ReactNode; label?: string; className?: string; children?: React.ReactNode;
}) {
  return (
    <Card className={className} aria-label={label ?? (typeof title === "string" ? title : undefined)} {...rest}>
      <h2 className="m-0 text-subheading">{title}</h2>
      {children}
    </Card>
  );
}

/** A hint: the quieter line under a heading, a value or a row (today's `.hint`), in the small type. */
export function Hint({ as: Tag = "p", small = true, cut, className, children, ...rest }: React.HTMLAttributes<HTMLElement> & Hooks & {
  /** a hint inside a line (`span`), not a line of its own */
  as?: "p" | "span";
  /** false: in its sentence's own size, not the small one */
  small?: boolean;
  /** a hint kept to one line, its words cut as `Cut` cuts them */
  cut?: boolean;
}) {
  return <Tag className={cn("hint m-0 text-muted", small && "text-small", cut && CUT, className)}
    {...(cut ? { title: wordsOf(children) } : {})} {...rest}>{children}</Tag>;
}

/** A small card of one thing a rule names, on a quiet ground (`.rcard`): a role, a connection, the board's projects. Its
 *  name `.rcard-n` (a text, or the screen's own link), its line in code `.rcard-m` and what it is `.rcard-d`, the code
 *  line before what it is with `codeFirst`. */
export function RuleCard({ name, code, says, codeFirst, ...rest }: Hooks & { name: React.ReactNode; code: React.ReactNode;
  says?: React.ReactNode; codeFirst?: boolean }) {
  const line = <span className="rcard-m mono font-code text-label text-muted">{code}</span>;
  const what = says ? <span className="rcard-d text-small text-muted">{says}</span> : null;
  return (
    <div className="rcard grid min-w-0 gap-px rounded-control border border-solid border-border bg-page px-control-x py-control-y" {...rest}>
      {typeof name === "string" ? <span className="rcard-n font-semibold">{name}</span> : name}
      {codeFirst ? line : what}{codeFirst ? what : line}
    </div>
  );
}

/** What a rule says, in a sentence of its own on a quiet ground: a state's wait, a phase's end, a stage's word (the rules
 *  pages' `.say`). */
export function Says({ className, children, ...rest }: React.HTMLAttributes<HTMLParagraphElement> & Hooks) {
  return <p className={cn("say m-0 rounded-control bg-page px-control-x py-control-y text-small", className)} {...rest}>{children}</p>;
}

/** A badge: one line always. Words longer than its room are cut with an ellipsis, all of them in its title and read
 *  whole by a screen reader; it never wraps inside its pill. It is one run of text in the sentence it sits in, so the
 *  sentence reads and copies as one line ("Refused by your rules 2."), not broken around it. */
export function Badge({ tone = "neutral", className, children, title, ...rest }: React.HTMLAttributes<HTMLSpanElement> & Hooks & { tone?: Tone }) {
  return (
    <span title={title ?? wordsOf(children)} className={cn("badge inline-block max-w-full shrink-0 align-middle rounded-button border border-solid bg-card px-gap py-px text-label font-medium normal-case tracking-normal text-left",
      tone !== "neutral" && tone, TONE_TEXT[tone], TONE_EDGE[tone], CUT, className)} {...rest}>
      {children}
    </span>
  );
}

/** An impact class, one look wherever a screen names one: a Badge with the class's name as classes.yml writes it and
 *  its letter ("internal and reversible (D)"), the letter alone where the file names none. Hooks: `.klass`,
 *  `data-klass` (the letter). */
export function ClassBadge({ name, letter, className, ...rest }: Hooks & { name?: string | null; letter?: string | null; className?: string }) {
  const words = name && letter && name !== letter ? `${name} (${letter})` : name || letter || "";
  return <Badge className={cn("klass", className)} data-klass={letter || undefined} {...rest}>{words}</Badge>;
}

// --- words cut to one line --------------------------------------------------------------------------------------
/** Where the page cuts words instead of wrapping them (STK-5638): the places kept to one line, which are chips and
 *  badges, tabs and the menu's lines, the header, an issue's key, and the cells of a table or of a list drawn as one (a
 *  row of columns), and the places kept to two, a list row's sentence under its title (kit/groups.tsx `OpenRow`'s
 *  `sub`). Each cuts with an ellipsis and says its words whole in its title. Everything else wraps, by the page's one
 *  rule (src/theme.css), so a screen cuts words only through `Cut` (tests/test_ui_kit.py). */
const CUT = "min-w-0 truncate";
const CUT_TWO = "min-w-0 line-clamp-2";

/** Words a place cuts (`.cut`): kept to one line, or to two with `lines={2}`; an ellipsis where they do not fit, all of
 *  them in its title. */
export function Cut({ as: Tag = "span", lines, title, className, children, ...rest }: React.HTMLAttributes<HTMLElement> & Hooks & {
  as?: "span" | "code";
  lines?: 2;
}) {
  return <Tag title={title ?? wordsOf(children)} className={cn("cut", lines ? CUT_TWO : CUT, className)} {...rest}>{children}</Tag>;
}

/** The words a part holds, for its title when it cuts them. */
function wordsOf(node: React.ReactNode): string | undefined {
  const out: string[] = [];
  const walk = (n: React.ReactNode) => {
    if (typeof n === "string" || typeof n === "number") out.push(String(n));
    else if (Array.isArray(n)) n.forEach(walk);
    else if (React.isValidElement<{ children?: React.ReactNode; text?: unknown }>(n)) {
      if (typeof n.props.text === "string") out.push(n.props.text.replace(/`/g, ""));   // a part that takes its words as
      else walk(n.props.children);                                                       // `text` (`Said`), unmarked
    }
  };
  walk(node);
  return out.join("").trim() || undefined;
}

export function Chip({ children, onRemove, removeLabel, className, ...rest }: React.HTMLAttributes<HTMLSpanElement> & Hooks & {
  onRemove?: () => void; removeLabel?: string;
}) {
  return (
    <span title={wordsOf(children)} className={cn("chip inline-flex min-w-0 max-w-full items-center gap-inline whitespace-nowrap rounded-control border border-solid border-border bg-page px-gap py-px font-code text-code", className)} {...rest}>
      <span className={CUT}>{children}</span>
      {onRemove ? (
        <button type="button" className="x shrink-0 cursor-pointer border-0 bg-transparent p-0 leading-none text-muted hovered:text-danger"
          aria-label={removeLabel} onClick={onRemove}>×</button>
      ) : null}
    </span>
  );
}

// --- status lines and banners ------------------------------------------------------------------------------------
/** One line that says how something went: `p.status` with its tone (the headless check reads `p.status.bad`). */
export function Status({ tone, children, className, ...rest }: React.HTMLAttributes<HTMLParagraphElement> & Hooks & { tone: "ok" | "warn" | "bad" }) {
  return <p role={tone === "bad" ? "alert" : "status"} className={cn("status m-0 whitespace-pre-wrap", tone, TONE_TEXT[tone], className)} {...rest}>{children}</p>;
}

/** A line that says what a person's act did, kept or opened (a word said, a pull request opened), in the accent: a status. */
export const Posted = (p: React.HTMLAttributes<HTMLParagraphElement> & Hooks) => <p role="status" className="posted m-0 text-small text-accent" {...p} />;

/** A banner: a heading and its lines. Quiet ones are a status, the rest an alert (shell.js `BANNERS`, `QUIET`). */
export function Banner({ tone = "neutral", title, children, quiet, className, ...rest }: Omit<React.HTMLAttributes<HTMLDivElement>, "title"> & Hooks & {
  tone?: Tone; title: React.ReactNode; quiet?: boolean;
}) {
  return (
    <div role={quiet ? "status" : "alert"} className={cn("banner grid gap-inline rounded-card border border-solid bg-card px-control-x py-control-y",
      tone !== "neutral" && tone, TONE_EDGE[tone], className)} {...rest}>
      <p className={cn("banner-h m-0 font-semibold", tone !== "neutral" && TONE_TEXT[tone])}>{title}</p>
      {children ? <div className="grid gap-inline text-small">{children}</div> : null}
    </div>
  );
}

// --- an inline confirm ---------------------------------------------------------------------------------------------
/** A question asked in place before a change (today's `.confirm`): the question, then Yes and Cancel. While the yes is
 *  on its way the button is busy; a refusal shows under the question and the box stays. */
export function InlineConfirm({ question, yes, no = "Cancel", onYes, onNo, sending, refused, className, ...rest }: Hooks & {
  question: React.ReactNode; yes: string; no?: string; onYes?: () => void; onNo?: () => void; sending?: boolean;
  refused?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("confirm grid gap-gap rounded-card border border-solid border-accent bg-card px-control-x py-control-y", className)} {...rest}>
      <div className="flex flex-wrap items-center gap-gap">
        <p className="q m-0 grow text-small">{question}</p>
        <Button tone="primary" busy={sending} onClick={onYes}>{yes}</Button>
        <Button tone="ghost" disabled={sending} onClick={onNo}>{no}</Button>
      </div>
      {refused ? <Status tone="bad">{refused}</Status> : null}
    </div>
  );
}

// --- tabs ----------------------------------------------------------------------------------------------------------
/** Tabs (Base UI: role tablist and tab, `aria-selected`, arrow keys). Each tab keeps today's `data-tab`; a screen whose
 *  tab is in its address passes `value` and `onValueChange` from its route. The row scrolls sideways when it is wider
 *  than its place; with `wrap` its tabs go on to a second row instead, so none is cut at a phone's edge (Overview's,
 *  the owner's look of 2026-12-07 on STK-5114). */
export function Tabs<T extends string>({ tabs, value, onValueChange, label, children, className, wrap }: {
  tabs: readonly { value: T; label: React.ReactNode; count?: number; disabled?: boolean; demo?: string;
    /** a screen's own hooks on the tab (`data-filter` on Pull requests' and Starting's) */
    hooks?: Hooks }[];
  value: T; onValueChange?: (v: T) => void; label: string; children?: React.ReactNode; className?: string; wrap?: boolean;
}) {
  return (
    <BaseTabs.Root value={value} onValueChange={(v) => onValueChange?.(v as T)} className={cn("grid gap-stack min-w-0", className)}>
      <BaseTabs.List aria-label={label} data-wrap={wrap ? "" : undefined}
        className={cn("tabs flex gap-inline border-0 border-b border-solid border-border", wrap ? "flex-wrap" : "overflow-x-auto overflow-y-hidden")}>
        {tabs.map((t) => (
          <BaseTabs.Tab key={t.value} value={t.value} disabled={t.disabled} data-tab={t.value} data-demo={t.demo} {...t.hooks}
            className={cn("tab -mb-px inline-flex items-center gap-inline whitespace-nowrap border-0 border-b-2 border-solid border-transparent bg-transparent px-control-x py-control-y font-text text-small font-medium text-muted cursor-pointer",
              "hovered:text-text aria-selected:text-text aria-selected:border-accent keyed:-outline-offset-2",
              "disabled:cursor-not-allowed disabled:text-disabled-text")}>
            {/* its words and its count one run of text, as today's tab read ("Blocked until you answer 3") */}
            <span>{t.label}{t.count !== undefined ? <span className="count text-muted">{` ${t.count}`}</span> : null}</span>
          </BaseTabs.Tab>
        ))}
      </BaseTabs.List>
      {children}
    </BaseTabs.Root>
  );
}

// --- a table -------------------------------------------------------------------------------------------------------
/** A table's cell whose words may break at any point (an id, a path, a hash), on the `td` or `th` itself. A table keeps
 *  its words whole and scrolls in its own box (src/theme.css), so a column of such words takes this, and only inside a
 *  table (tests/test_ui_kit.py); the cell keeps room for a plain word, which never breaks inside (STK-5638: "prompts"
 *  over three lines in Company's prices at a phone's width). */
export const CELL_BREAKS = "min-w-number [overflow-wrap:anywhere]";

/** A table in its own box (`.table`), which scrolls sideways inside itself at a phone's width and is positioned, so a
 *  person's screen-reader line stays inside it (AGENTS.md: STK-3732). While it scrolls, the box takes the keyboard's
 *  focus, so arrow keys scroll it, and is a region named by its caption. */
export function Table({ head, children, caption, className, ...rest }: React.HTMLAttributes<HTMLDivElement> & Hooks & {
  head: readonly React.ReactNode[]; caption?: string;
}) {
  const box = React.useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = React.useState(false);
  React.useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const look = () => setScrolls(el.scrollWidth > el.clientWidth);
    const seen = new ResizeObserver(look);
    seen.observe(el);
    if (el.firstElementChild) seen.observe(el.firstElementChild);
    look();
    return () => seen.disconnect();
  }, []);
  return (
    <div ref={box} className={cn("table relative overflow-x-auto rounded-card border border-solid border-border bg-card", className)}
      tabIndex={scrolls ? 0 : undefined} role={scrolls && caption ? "region" : undefined} aria-label={scrolls ? caption : undefined} {...rest}>
      <table className="w-full border-collapse text-small">
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead>
          <tr>{head.map((h, i) => <th key={i} scope="col" className="border-0 border-b border-solid border-border px-control-x py-control-y text-left align-top text-label font-semibold uppercase text-muted">{h}</th>)}</tr>
        </thead>
        <tbody className="[&_td]:border-0 [&_td]:border-b [&_td]:border-solid [&_td]:border-border [&_td]:px-control-x [&_td]:py-control-y [&_td]:align-top [&_tr:last-child_td]:border-b-0">
          {children}
        </tbody>
      </table>
    </div>
  );
}

/** The rows a table shows while it reads (its skeleton: `rows` lines of its cells' type), when it has none and when its
 *  read failed: one row across every column. */
export function TableState({ columns, state, rows = 3, children }: { columns: number; state: "loading" | "empty" | "error"; rows?: number;
  children?: React.ReactNode }) {
  if (state === "loading") {
    return <>{Array.from({ length: rows }, (_, r) => <tr key={r} aria-hidden="true">{Array.from({ length: columns }, (_, c) =>
      <td key={c}><Bone w={c ? "w-1/2" : WIDE[r % 3]} /></td>)}</tr>)}</>;
  }
  return <tr><td colSpan={columns}>{children}</td></tr>;
}

// --- reading, empty, failed, not read, not built ------------------------------------------------------------------
/** A grey bar where words will be. Hidden from a screen reader: the page says once that it is reading. */
export function Skeleton({ className, lines = 1 }: { className?: string; lines?: number }) {
  return (
    <span aria-hidden="true" data-skeleton="" className={cn("grid gap-gap", className)}>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} className={cn("block h-stack rounded-control bg-muted/20 animate-pulse", i === lines - 1 && lines > 1 && "w-2/3")} />
      ))}
    </span>
  );
}

/** One line of a type, empty and pulsing at that type's own line height: the piece every shaped skeleton is made of
 *  (kit/shapes.tsx), so what lands in its place is the same height. */
export function Bone({ type = "small", w = "w-3/5", className }: {
  type?: "small" | "label" | "body" | "number" | "subheading"; w?: string; className?: string;
}) {
  return <span aria-hidden="true" data-bone="" className={cn("block rounded-control bg-muted/20 animate-pulse", `text-${type}`, w, className)}>{"\u00a0"}</span>;
}
/** The widths of a list's lines, so a skeleton's lines are not all one length. */
export const WIDE = ["w-3/5", "w-3/4", "w-2/5"];

/** What a screen says when it has nothing to show: its words, and what to do next if there is something. */
export function Empty({ children, action, className, ...rest }: React.HTMLAttributes<HTMLDivElement> & Hooks & { action?: React.ReactNode }) {
  return (
    <div className={cn("empty-state grid justify-items-start gap-gap text-muted", className)} {...rest}>
      <p className="m-0">{children}</p>
      {action}
    </div>
  );
}

/** A read that failed: the error's own words as `p.status.bad`, and a way to read it again. */
export function ErrorState({ error, onRetry, retry, className, ...rest }: Hooks & {
  error: React.ReactNode; className?: string;
} & ({ onRetry?: undefined; retry?: undefined } | { onRetry: () => void; retry: string })) {
  return (
    <div className={cn("grid justify-items-start gap-gap", className)} {...rest}>
      <Status tone="bad">{error}</Status>
      {onRetry ? <Button onClick={onRetry}>{retry}</Button> : null}
    </div>
  );
}

export const NOT_READ = "Not read yet: this comes from your stack.";
/** `mand admin` with no stack: the one line every screen of the stack says (shell.js `notRead`). */
export function NotRead({ run, card, className }: { run?: string; card?: boolean; className?: string }) {
  const line = (
    <p data-not-read="" className={cn(!card && "hint", "m-0 text-small text-muted", className)}>
      {NOT_READ}{run ? <> In a terminal, <code>{run}</code> does the same.</> : null}
    </p>
  );
  return card ? <Card className="nb-area">{line}</Card> : line;
}

/** A control drawn but not built: its button off, and what builds it beside it (shell.js `notBuilt`), from the stack's
 *  `not_built` row for its key unless the screen gives them. */
export function NotBuilt({ label, keyName, what, issue, tone = "primary" }: {
  label: string; keyName: string; what?: string; issue?: string; tone?: "primary" | "quiet";
}) {
  const row = useShownSession()?.not_built?.[keyName];          // what and issue the stack names for it, by its key
  const id = `nb-${keyName}-${React.useId()}`;
  return (
    <span className="not-built inline-flex min-w-0 max-w-full flex-wrap items-center gap-gap" data-not-built={keyName}>
      <Button tone={tone} disabled aria-describedby={id}>{label}</Button>
      <NotBuiltSays id={id} what={what ?? row?.what} issue={issue ?? row?.issue} />
    </span>
  );
}

/** "Not built yet: <what>, <issue>" alone, where no control goes with it (shell.js `notBuiltSays`): a part of a
 *  screen that is not built, as Reports' issue age. A screen takes `what` and `issue` from /api/session `not_built`. */
export function NotBuiltSays({ what, issue, id, className }: { what?: string; issue?: string; id?: string; className?: string }) {
  const says = `Not built yet${what ? `: ${what}` : ""}`;
  return (
    <Badge tone="warn" id={id} className={cn("nb", className)} title={issue ? `${says}, ${issue}` : says}>
      {says}
      {issue ? <>, <IssueRef issue={issue} className="whitespace-nowrap" /></> : null}
    </Badge>
  );
}

// --- the rule that decides it --------------------------------------------------------------------------------------
export type Rule = { file: string; key: string };

/** The rule a line, a number or a verdict reads, with its file (UI31): `.from[data-rule="<file> <key>"]`, as every
 *  screen drew it with its own helper (pullsRule, rpRule, ovRule and 14 more). `name` is the engine's own name for
 *  it, before the file (issue.js `ipRule`: "command.release · people.yml roles.release"); `said` follows it (a number's
 *  definition after ` · `, Work > Starting's why after `: `); a missing rule draws nothing. A long path may break
 *  after each slash or dot (`<wbr>`, admin.js `wrapPath`), so the text a person copies is the path itself. A rules file
 *  links its docs page after its name (`DocsLink`, row 2.118), an icon that adds no words. */
export function RuleRef({ rule, name, said, sep = " · ", as: Tag = "span", className }: {
  rule: Rule | null | undefined; name?: string | null; said?: React.ReactNode; sep?: string; as?: "span" | "p"; className?: string;
}) {
  if (!rule) return null;
  return (
    <Tag className={cn("from m-0 font-code text-label text-muted", className)} data-rule={`${rule.file} ${rule.key}`}>
      {name ? <><Breaks text={name} />{" · "}</> : null}<Breaks text={rule.file} after={<DocsLink file={rule.file} className="ms-inline" />} />{" "}
      <Breaks text={rule.key} />{said ? <>{sep}{said}</> : null}
    </Tag>
  );
}

/** A card's rules on one line, by file: "ship.yml (?) preflight, smoke · schedule.yml (?) jobs.departure.at", so the
 *  rules a card reads take one line, not a ref each (STK-5188). Each rule keeps its `.from[data-rule="<file> <key>"]`,
 *  its file said before its key for a screen reader; a rule twice is drawn once; none draws nothing. A file and its
 *  keys wrap as one where they fit a line, and a file's name never breaks ("connections." then "yml"). */
export function RuleRefs({ rules, className, ...rest }: Hooks & { rules: readonly (Rule | null | undefined)[]; className?: string }) {
  const by = new Map<string, string[]>();
  for (const r of rules) {
    if (!r) continue;
    const keys = by.get(r.file) ?? [];
    if (!keys.includes(r.key)) keys.push(r.key);
    by.set(r.file, keys);
  }
  if (!by.size) return null;
  return (
    <p className={cn("rules m-0 font-code text-label text-muted", className)} data-rules="" {...rest}>
      {[...by].map(([file, keys], i) => (
        <React.Fragment key={file}>
          {i ? <span aria-hidden="true">{" · "}</span> : null}
          {/* a file and its keys wrap as one where they fit a line, and a file's name never breaks */}
          <span className="inline-block max-w-full">
            <span className="whitespace-nowrap">{file}<DocsLink file={file} className="ms-inline" /></span>{" "}
            {keys.map((k, j) => (
              <React.Fragment key={k}>
                {j ? ", " : null}
                <span className="from" data-rule={`${file} ${k}`}><span className="sr-only">{`${file} `}</span><Breaks text={k} /></span>
              </React.Fragment>
            ))}
          </span>
        </React.Fragment>
      ))}
    </p>
  );
}

/** A path or a dotted key with a place to break after each slash or dot that a name follows, so a narrow column breaks
 *  it at its parts (`params.filing.needs`), not inside a name. `<wbr>` adds no text: the copied value stays exact.
 *  `after` (a file's DocsLink) stays on the line of the last part. */
export function Breaks({ text, after }: { text: string; after?: React.ReactNode }) {
  const parts = text.split(/(?<=[/.])(?=[^/.])/);
  const last = parts.length - 1;
  return <>{parts.map((p, i) => <React.Fragment key={i}>{i ? <wbr /> : null}
    {i === last && after ? <span className="whitespace-nowrap">{p}{after}</span> : p}</React.Fragment>)}</>;
}

/** An issue's key, linked to the team's board where the stack knows its address (/api/session `issue_link`). A key
 *  never breaks across a line ("WX-" and "58" at a phone's width). */
export function IssueRef({ issue, className }: { issue?: string | null; className?: string }) {
  const link = useShownSession()?.issue_link;
  if (!issue) return null;
  return link
    ? <OutLink href={link.replace("{ref}", encodeURIComponent(issue))} data-issue={issue}
      className={cn("whitespace-nowrap", className)}>{issue}</OutLink>
    : <span className={cn("mono whitespace-nowrap font-code text-code", className)} data-issue={issue}>{issue}</span>;
}


// --- a diff --------------------------------------------------------------------------------------------------------
/** A unified diff (`pre.diff`, admin.js `diffView`), each line as written: a file's own text keeps its backticks. The
 *  file headers (`---`, `+++`) and each hunk's `@@` line are headers, muted, never an add or a delete; an empty line
 *  keeps its line's height. With `wrap` a long line wraps in its box (a setting's change, a role's text). */
export function Diff({ lines, wrap, className, ...rest }: React.HTMLAttributes<HTMLPreElement> & Hooks & { lines: readonly string[]; wrap?: boolean }) {
  return (
    <pre className={cn("diff m-0 overflow-x-auto rounded-control border border-solid border-border bg-page py-gap font-code text-code", className)} {...rest}>
      {lines.map((l, i) => {
        const kind = /^(\+\+\+|---|@@)/.test(l) ? "hunk" : l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "";
        return (
          <span key={i} className={cn("block px-control-x", wrap ? "whitespace-pre-wrap" : "whitespace-pre", kind,
            kind === "add" && "bg-accent/10 text-accent", kind === "del" && "bg-danger/10 text-danger", kind === "hunk" && "text-muted")}>{l || " "}</span>
        );
      })}
    </pre>
  );
}

// --- the time a read is as of -------------------------------------------------------------------------------------
/** "As of HH:MM." (admin.js `asOf`): the headless check needs it wherever a read carries `as_of`. */
export function AsOf({ iso }: { iso: string }) {
  const t = new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return <Hint as="span" data-as-of="">As of {t}.</Hint>;
}
