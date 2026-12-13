// A person's word (shell.js `word`, `sayWord`, `keptQuestion`; UI5, UI12): one pattern for every word (release, go,
// ship, hold, down and the levers). Its button opens the kit's one confirm on it (kit/confirm.tsx, a popover: the click
// rule of the UI kit's plan, STK-4284) that says what the word does; Yes keeps it on the ledger as the person (POST /api/word, cli/admin.py, which
// checks their right), and the watch records it on its next pass as the same word on the board. A toast says it was
// said (the owner's decision of 2026-11-27, STK-4287): the button stays, off, with `data-said`, and the same sentence
// is its description for a screen reader, so nobody presses it twice; a read that says it was said draws it so too.
// A word the watch's pass does not take (a job's Run now, its scheduler's) says what happens next in `after`. A refusal shows under the
// button, in the stack's words. A person who lacks the word's right sees it switched off, naming who may (`MayNot`);
// with no stack the button is off: words go through it.
//
// The question stays open while the screen's read lands under it (STK-3915): the part keeps its state while it stays
// drawn, and a screen that draws it anew under the same `keep` finds the open question again. Hooks kept:
// `[data-word=<word>]`, its `button` (`[data-said=<time>]` once said, `[data-word-said]` its description),
// `.confirm .q`, `.confirm .btn.primary`, `p.status.bad`.
//
// An ask's words drawn as one group (`Words`, STK-5450 build 4, design/kit/ board 7) may each show the answer at once
// (`atOnce`): Yes draws the word said before the stack answers, every word of the group off, so nobody says two, and the
// screen drops what it counts (`onSaying`); a refusal undoes it, says so in the stack's words, and the words are on
// again. On the ask the keyboard is on (`keys`), a word's number key (`n`) opens its question, Enter says it and Escape
// closes it, the question as today's.
//
// `Allow` is the word an ask's `appetite <n>` reply gives (core.appetite): how many more agent runs, then Allow, the
// same word as above with its number (`[data-appetite=<issue>]`, the Inbox's and the issue page's).
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useRights } from "@/lib/rights";
import { clockOf } from "@/lib/words";
import { Confirm, QUESTION } from "./confirm";
import { Button, Input, Key, typing } from "./controls";
import { toasts } from "./overlays";
import { MayNot } from "./people";
import { Hint, Said } from "./parts";

type Asked = { state: "idle" | "asking" | "done"; at: string; error: string };
const AFTER = "Mandately records it on its next pass.";
// keptQuestion: an open question or a refusal by its place (`keep`), for a word drawn anew while it was up
const ASKING = new Map<string, Asked>();
const LIVE = new Map<string, number>();

type Group = { keys: boolean; saying: string | null; say: (w: string | null) => void; open: Map<number, () => void> };
const InWords = React.createContext<Group | null>(null);

/** An ask's words as one group: while one is said the others are off; with `keys`, each word's number key opens it. */
export function Words({ keys = false, said = null, className, children }: { keys?: boolean;
  /** the word of the group said already (a read that says so; the states page's) */
  said?: string | null; className?: string; children: React.ReactNode }) {
  const [saying, say] = React.useState<string | null>(said);
  const [open] = React.useState(() => new Map<number, () => void>());
  React.useEffect(() => {
    if (!keys) return;
    const on = (e: KeyboardEvent) => {
      const go = open.get(Number(e.key));
      if (go && !e.metaKey && !e.ctrlKey && !e.altKey && !typing(e.target)) { e.preventDefault(); go(); }
    };
    document.addEventListener("keydown", on);
    return () => document.removeEventListener("keydown", on);
  }, [keys, open]);
  return (
    <InWords.Provider value={{ keys, saying, say, open }}>
      <div className={cn("words flex min-w-0 flex-wrap items-start gap-gap", className)} data-words="">{children}</div>
    </InWords.Provider>
  );
}

type WordProps = {
  /** the word as the confirm and the said line name it (`down`, `release`, `ship`) */
  word: string;
  /** the button's words; the word itself where none */
  label?: string;
  /** what it is said on, as the person reads it (`WX-90`, `3 issues`) */
  target?: string;
  /** what the word does, after the question */
  does?: string;
  /** the issue the word is kept on, and its text as a person types it on the board (`capacity Builder 2`) */
  issue?: string | null;
  text?: string;
  /** a screen's own call in place of POST /api/word (a word of several issues); answers `{at}` where it has one */
  say?: () => Promise<{ at?: string } | unknown>;
  /** what happens once it is said, where the watch's pass is not what takes it (a job's Run now: its scheduler) */
  after?: string;
  /** the button a screen recommends */
  primary?: boolean;
  /** the people.yml right it needs (`release`), null for anyone it names; left out: no right asked here */
  right?: string | null;
  /** when it was said, where the read says it waits for the watch's pass */
  said?: string | null;
  /** its place, so a screen that draws it anew keeps an open question (shell.js `keptQuestion`) */
  keep?: string;
  /** run once it was said (a screen that reads again) */
  onSaid?: (answer: unknown) => void;
  /** drawn said on Yes, before the stack answers, and undone if it refuses (in `Words`) */
  atOnce?: boolean;
  /** its number key in its `Words` group with `keys` */
  n?: number;
  /** said at once (true), or undone by a refusal (false): the screen's count follows */
  onSaying?: (on: boolean) => void;
  className?: string;
  /** the states page's: the question drawn open in place (asking, or its Yes on its way), said at once at 12:05 before
   *  the stack answers, or a refusal */
  demo?: "asking" | "sending" | "said" | { refused: string };
};

export function Word({ word: w, label, target, does, issue, text, say, after = AFTER, primary, right, said, keep, onSaid, atOnce, n, onSaying,
  className, demo }: WordProps) {
  const rights = useRights();
  const group = React.useContext(InWords);
  const client = useQueryClient();
  const saidId = React.useId();
  const key = keep ? `${keep} ${w} ${issue || ""} ${target || ""}` : null;
  const [st, setSt] = React.useState<Asked>(() => (!said && key && ASKING.get(key))
    || (demo ? { state: demo === "said" ? "done" : typeof demo === "string" ? "asking" : "idle", at: "12:05", error: typeof demo === "string" ? "" : demo.refused }
      : { state: said ? "done" : "idle", at: said ? clockOf(said) : "", error: "" }));
  const set = React.useCallback((next: Partial<Asked>) => setSt((prev) => {
    const v = { ...prev, ...next };
    if (key) { if (v.state === "asking" || v.error) ASKING.set(key, v); else ASKING.delete(key); }
    return v;
  }), [key]);
  React.useEffect(() => {                      // a question is kept only while a word of its place is drawn
    if (!key) return;
    LIVE.set(key, (LIVE.get(key) || 0) + 1);
    return () => {
      LIVE.set(key, (LIVE.get(key) || 1) - 1);
      setTimeout(() => { if (!LIVE.get(key)) { LIVE.delete(key); ASKING.delete(key); } }, 0);
    };
  }, [key]);
  const call = say || (rights.team && issue && text ? () => api<{ at?: string }>("/api/word", { issue, text }) : null);
  const mutation = useMutation({
    mutationFn: async () => call!(),
    meta: { inPlace: true },
    onMutate: () => {
      if (!atOnce) return;
      set({ state: "done", at: clockOf(new Date().toISOString()), error: "" });
      group?.say(w);
      onSaying?.(true);
    },
    onSuccess: (r) => {
      const at = clockOf((r as { at?: string } | undefined)?.at || new Date().toISOString());
      set({ state: "done", at, error: "" });
      toasts.add({ title: `You said ${w} on ${target} at ${at}.`, description: after });
      void client.invalidateQueries({ queryKey: ["/api/words"] });
      onSaid?.(r);
    },
    onError: (e: Error) => {
      set({ state: "idle", error: atOnce ? `Your ${w} was undone: ${e.message}` : e.message });
      if (atOnce) { group?.say(null); onSaying?.(false); }
    },
  });
  const keyed = !!(group?.keys && n);
  React.useEffect(() => {                      // its number key opens its question
    if (!keyed || !call) return;
    group!.open.set(n!, () => set({ state: "asking", error: "" }));
    return () => { group!.open.delete(n!); };
  });
  // a read that says the word was said (in another tab, by the watch's pass) wins over an open question or a refusal
  const shown = said && st.state !== "done" ? { ...st, state: "done" as const, at: clockOf(said), error: "" } : st;
  React.useEffect(() => { if (said && key) ASKING.delete(key); }, [said, key]);   // its question is no longer kept
  // in a group, its button is one of the row's and what it says goes under the row (`contents`, `order-last`)
  const box = (kids: React.ReactNode) => (
    <div className={cn("word grid min-w-0 justify-items-start gap-inline", group && "contents", className)} data-word={w}>{kids}</div>
  );
  const under = group ? "order-last basis-full" : undefined;

  if (right !== undefined && !rights.may(right)) {
    return box(<MayNot label={label || w} right={right} what={`say ${w}`} />);
  }
  if (!call) {
    return box(
      <span className="not-built inline-flex flex-wrap items-center gap-gap">
        <Button disabled>{label || w}</Button>
        <Hint as="span">Words go through your stack.</Hint>
      </span>,
    );
  }
  if (shown.state === "done") {
    return box(
      <>
        <Button tone={primary ? "primary" : "quiet"} disabled data-said={shown.at} aria-describedby={saidId}>{label || w}</Button>
        {atOnce ? (
          <Hint as="span" className={cn("text-text", group && "order-last")}>
            <svg viewBox="0 0 16 16" aria-hidden="true" className="me-inline inline size-icon align-text-bottom fill-none stroke-current text-accent"><path d="M3 8.5l3 3 7-7" strokeWidth="1.5" /></svg>
            <span id={saidId} data-word-said="">{`You said ${w} at ${shown.at}.${mutation.isPending || demo === "said" ? "" : ` ${after}`}`}</span>
          </Hint>
        ) : <span id={saidId} className="sr-only" data-word-said="">{`You said ${w} on ${target} at ${shown.at}. ${after}`}</span>}
      </>,
    );
  }
  const question = `Say ${w} on ${target}? ${does || ""}`.trim();
  if (demo === "asking" || demo === "sending") {      // the states page: the question drawn open in place
    return box(
      <>
        <Button tone={primary ? "primary" : "quiet"}>{label || w}{keyed ? <Key>{n}</Key> : null}</Button>
        <div role="group" aria-label={`Say ${w}`} className={cn(QUESTION, under)}>
          <p className="q m-0 text-small"><Said text={question} /></p>
          <div className="flex flex-wrap items-center gap-gap">
            <Button tone="primary" busy={demo === "sending"}>{label || w}{keyed ? <Key>Enter</Key> : null}</Button>
            <Button tone="ghost" disabled={demo === "sending"}>Cancel{keyed ? <Key>Esc</Key> : null}</Button>
          </div>
        </div>
      </>,
    );
  }
  return box(
    <Confirm label={<>{label || w}{keyed ? <Key>{n}</Key> : null}</>} keys={keyed} disabled={!!group?.saying && group.saying !== w}
      className={group ? "contents [&>.status]:order-last [&>.status]:basis-full" : undefined}
      tone={primary ? "primary" : "quiet"} question={question} yes={label || w} title={`Say ${w}`}
      onYes={() => mutation.mutate()} busy={mutation.isPending} refused={shown.error || undefined}
      open={st.state === "asking"} onOpenChange={(open) => set({ state: open ? "asking" : "idle", ...(open ? { error: "" } : {}) })} />,
  );
}

/** A word on one job of schedule.yml (Run now, Stop this run: core.queue `ask`, `stop_run`, STK-4491, STK-4762): the Word
 *  over POST /api/jobs/<job>/<act>, which its scheduler takes once on its next beat, who asked while it waits
 *  (`[data-run-asked]`, `[data-stop-asked]`), the lines under it and the rules it names. With no stack, no call. */
export function JobWord({ job, act = "run", hook, asked, rules, team = true, className, children, ...word }: Omit<WordProps, "say" | "className"> & {
  job: string; act?: "run" | "stop"; hook: Record<string, string>; asked?: string | null; rules: React.ReactNode; team?: boolean;
  className: string; children?: React.ReactNode }) {
  return (
    <div className={cn("grid min-w-0 gap-inline", className)} {...hook}>
      <Word right="release" {...word} say={team ? () => api("/api/jobs/" + encodeURIComponent(job) + "/" + act, {}) : undefined} />
      {asked ? <Hint {...{ [act === "stop" ? "data-stop-asked" : "data-run-asked"]: "" }}>{asked}</Hint> : null}
      {children}
      {rules}
    </div>
  );
}

/** An ask's `appetite <n>` reply: the number of agent runs to allow, then the word that gives them (`Word`); `does`
 *  says what it does with `{n}` for the number. */
export function Allow({ issue, does, target, keep }: { issue: string; does: string; target?: string; keep?: string }) {
  const [n, setN] = React.useState("");
  const t = n.trim();
  return (
    <div className="row flex flex-wrap items-start gap-gap" data-appetite={issue}>
      <Input aria-label={`More agent runs for ${issue}`} placeholder="6" value={n} onChange={(e) => setN(e.target.value)} className="w-number" />
      <div>
        {/^[1-9]\d{0,3}$/.test(t)
          ? <Word word={`appetite ${t}`} label={`Allow ${t} more`} target={target || issue} does={does.replace("{n}", t)}
            issue={issue} text={`appetite ${t}`} keep={keep || "appetite"} />
          : <Hint as="span" data-missing="">Say how many more agent runs, such as 6.</Hint>}
      </div>
    </div>
  );
}
