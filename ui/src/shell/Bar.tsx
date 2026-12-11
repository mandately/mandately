// The header's middle and what it says below (shell.js `renderBar`, `renderTeam`, `renderBanners`), from /api/watch
// (core/overview_reads.py `header`) and the page's own: the team and repository, the rules' state in one pill with how the
// stack runs (a popover with the words), and each problem as one line under the header with its Details. Each keeps
// today's words, `data-banner` and its role (a state `status`, a problem `alert`), its rule line `data-banner-rule`.
import * as React from "react";
import { Popover } from "@base-ui/react/popover";
import { Badge, Hint, Label, RuleRef, Said as SaidText, type Rule } from "@/kit/parts";
import { cn } from "@/lib/cn";
import { Word } from "@/kit/word";
import { useRights } from "@/lib/rights";
import { space } from "@/lib/theme";
import { andList, clockOf } from "@/lib/words";
import type { Session } from "@/lib/session";
import type { Missing } from "./FirstRun";

export type Watch = {
  state: string; badge: string; sub?: string; late?: boolean; hold?: { by: string; at: string }; control?: string;
  team?: string; repos?: string[]; banners?: Banner[];
  /** the watch week's first pass has not measured your history yet, and the setup check's first missing piece */
  first?: boolean; missing?: Missing | null;
  /** the watch's last pass, as its record keeps it (cli/overview.py `last_pass`) */
  pass?: Pass | null;
};
export type Pass = { state: string; at: string | null; says: string | null; rule?: Rule };
export type Banner = { key: string; rule?: string; ago?: string; at?: string; read?: string; down?: string; do?: string;
  stack?: string; check?: string };
export type State = { root?: string; folder?: string; branch?: string; check?: string };

const lastPart = (path: string) => String(path || "").split("/").filter(Boolean).pop() || String(path || "");

export function Team({ session, watch, state }: { session: Session; watch?: Watch; state?: State }) {
  let shown = "", full = "";
  if (session.mode === "team") {
    const space = watch?.team || session.workspace || "";
    const repos = session.person && watch ? watch.repos || [] : [];
    shown = [space, repos.length ? lastPart(repos[0]) : ""].filter(Boolean).join(" / ") + (repos.length > 1 ? ` +${repos.length - 1}` : "");
    full = `Workspace ${space}` + (repos.length ? `, ${repos.length > 1 ? "repositories" : "repository"} ${andList(repos)}` : "");
  } else if (state) {
    shown = [lastPart(state.root || ""), state.branch].filter(Boolean).join(" · ");
    full = `Rules in ${state.folder}` + (state.branch ? `, on ${state.branch}` : "");
  }
  if (!shown) return null;
  // signed in on the stack, a phone leaves it out beside the state pill; signed out it names the stack (admin.css `.team`)
  const signedIn = session.mode === "team" && !!session.person;
  return (
    <span className={cn("team min-w-0 truncate font-code text-label text-muted", signedIn && "max-wide:hidden")} data-team=""
      title={full} data-signed-in={signedIn ? "" : undefined}>
      <span aria-hidden="true" data-team-shown="">{shown}</span><span className="sr sr-only">{full}</span>
    </span>
  );
}

const BANNERS: Record<string, (b: Banner, s: { team: boolean; laptop: boolean }) => [string, string]> = {
  watch: (b) => [b.ago ? `The watch last read the board ${b.ago}.` : "The watch has not read the board yet.",
    "Nothing is lost: events wait on the board. Check that the stack is up, or run `mand ready`."],
  board: (b) => ["Multica did not answer the setup check at " + clockOf(b.at || "") + ".",
    (b.read ? `Screens show what was read at ${clockOf(b.read)}.` : "Screens show what the watch read before.")
      + " Your words are kept and recorded on the next pass. Check that Multica is up, then run `mand ready`."],
  writes: () => ["Rules on, writes off for the board.",
    "connections.yml keeps the board's writes off, so Mandately posts nothing. Rules on needs `writes: true`, by pull request."],
  stack: (b) => [b.down || "", `${b.do} Until then this page reads your rules on this machine only.`],
  adopt: () => ["Rules on, writes wait for adopt.",
    "Mandately posts nothing until a person who holds `release` says `adopt` on the control issue. Run `mand adopt --preview` to see what the first writing pass would do."],
  laptop: (b) => [`This page is \`mand admin\` on your machine, pointed at your stack at \`${b.stack}\`.`,
    "Every screen reads your stack as you. Your rules files open and save in this checkout."],
  check: (b, s) => [`The check found a mistake: ${b.check}`, s.team && !s.laptop
    ? "It is in your rules as merged on main. Fix it by a pull request." : "Fix it in the file it names, then check it again."],
};
// How the stack runs, said by the header's pill and its popover (shell.js `QUIET`); every other banner is a problem,
// a line under the header until it clears. Each state's short part of the pill.
const STATES: Record<string, string> = { writes: "writes off", adopt: "writes wait for adopt", laptop: "laptop", stack: "no stack" };

export type Said = Banner & { head: string; says: string };

/** Every banner the header says: the page's own first (mand admin on a laptop, rules that fail their check), then the
 *  watch's, each with today's words (shell.js `BANNERS`). */
export function banners(session: Session, watch?: Watch, state?: State): Said[] {
  const own: Banner[] = [];
  if (session.laptop?.down) own.push({ key: "stack", ...session.laptop });
  else if (session.laptop && session.mode === "team") own.push({ key: "laptop", stack: session.laptop.stack });
  if (state?.check) own.push({ key: "check", check: state.check });
  const s = { team: session.mode === "team", laptop: !!session.laptop };
  return [...own, ...(session.mode === "team" && session.person ? watch?.banners || [] : [])].filter((b) => BANNERS[b.key])
    .map((b) => { const [head, says] = BANNERS[b.key](b, s); return { ...b, head, says }; });
}
export const isState = (b: Banner) => b.key in STATES;

function Words({ b }: { b: Said }) {
  return (
    <>
      {b.says ? <p className="banner-t m-0"><SaidText text={b.says} /></p> : null}
      {b.rule ? <Hint className="banner-r" data-banner-rule=""><SaidText text={`Rule: ${b.rule}.`} /></Hint> : null}
    </>
  );
}


const sameWords = (a: string, b: string) => a.trim().replace(/\.$/, "").toLowerCase() === b.trim().replace(/\.$/, "").toLowerCase();

/** The rules' state (core/overview_reads.py `header`) in one pill, with how the stack runs after it ("Watch week · day 3 of 7",
 *  "Watch only" once said back after rules on, "Rules on · writes off", "No stack"). Where there is more to say, the pill is a button that opens it: the watch's hint and each state's
 *  words and rule, as the banners said them. A hint a problem's line says already is not drawn again. A hold that stands
 *  says who said it and when, with Release (shell.js `renderBar`), a person's word on the control issue. The popover
 *  sits inside `[data-watch]`, as today's Release sat beside the pill. `say` is the states page's sample. */
export function StatePill({ watch, states, problems = [], say }: { watch?: Watch; states: Said[]; problems?: Said[];
  say?: () => Promise<{ at: string }> }) {
  const rights = useRights();
  const holder = React.useRef<HTMLSpanElement>(null);
  const tone = !watch ? "neutral" : watch.state === "hold" || watch.late ? "warn" : watch.state === "on" ? "ok" : "neutral";
  const hint = watch && (watch.state === "hold" && watch.hold ? `${watch.hold.by} said hold at ${clockOf(watch.hold.at)}` : watch.sub);
  const sub = hint && !problems.some((p) => sameWords(p.head, hint)) ? hint : undefined;
  const parts = [watch?.badge, ...states.map((b) => STATES[b.key])].filter(Boolean) as string[];
  const release = watch?.state === "hold" && watch.control ? (
    <div className="grid justify-items-start gap-inline" data-watch-hold="">
      <Word word="release" label="Release" target={watch.control} does="Agents get new items again." issue={watch.control}
        text="release" right={rights.rightOf("release")} keep="bar" say={say} />
    </div>
  ) : null;
  if (!parts.length) return null;
  const label = parts.join(" · ");
  const words = label.charAt(0).toUpperCase() + label.slice(1);
  const pill = (
    <Badge tone={tone} data-watch-badge="" data-state={watch?.state}>
      <i aria-hidden="true" className="dot mr-inline inline-block size-gap rounded-full bg-current align-middle" />{words}
    </Badge>
  );
  return (
    <span className="watch flex min-w-0 shrink items-center gap-gap" data-watch="">
      <span ref={holder} className="contents" />
      <span className="watch-line flex min-w-0 items-center gap-gap" data-watch-line="" data-state={watch?.state}>
        {sub || watch?.pass || states.length || release ? (
          <Popover.Root>
            <Popover.Trigger data-watch-open=""
              className="flex min-w-0 cursor-pointer rounded-button border-0 bg-transparent p-0 keyed:outline-offset-0">{pill}</Popover.Trigger>
            <Popover.Portal container={holder}>
              <Popover.Positioner sideOffset={space("inline")} align="start" positionMethod="fixed" className="z-40">
                <Popover.Popup className="grid w-[min(var(--role-size-panel),calc(100vw-2*var(--role-space-card)))] gap-stack rounded-card border border-solid border-border bg-card p-card text-small text-text shadow-overlay"
                  data-watch-says="">
                  {sub ? <p className="m-0 text-muted" data-watch-sub="">{sub}</p> : null}
                  {watch?.pass ? <PassLine p={watch.pass} /> : null}
                  {release}
                  {states.map((b) => (
                    <div key={b.key} role="status" data-banner={b.key} className="banner grid gap-inline">
                      <p className="banner-h m-0 font-semibold"><SaidText text={b.head} /></p>
                      <Words b={b} />
                    </div>
                  ))}
                </Popover.Popup>
              </Popover.Positioner>
            </Popover.Portal>
          </Popover.Root>
        ) : pill}
        {sub ? <Hint as="span" className="truncate max-roomy:hidden" title={sub}>{sub}</Hint> : null}
      </span>
    </span>
  );
}

/** The watch's last pass (cli/overview.py `last_pass`): when, and what it read, recorded, refused and removed, with
 *  its rule; "Not read yet" before the first. A chain that does not hold, or a credential removed, in its tone. */
function PassLine({ p }: { p: Pass }) {
  const tone = p.state === "broke" ? "text-danger" : p.state === "removed" ? "text-warning" : undefined;
  return (
    <div className="grid gap-inline" data-watch-pass="" data-state={p.state}>
      <Label as="span">Last pass</Label>
      <p className={cn("m-0", tone)}>
        {p.at ? <span data-watch-pass-at="">{clockOf(p.at)}{p.says ? " · " : ""}</span> : null}
        {p.says ? <SaidText text={p.says} /> : null}
      </p>
      <RuleRef rule={p.rule} />
    </div>
  );
}

/** What needs doing, one line each under the header until it clears: its headline in the warning colour and Details,
 *  which shows what to do and the rule. */
export function Problems({ problems }: { problems: Said[] }) {
  if (!problems.length) return null;
  return (
    <div className="banners grid gap-inline px-card pb-gap wide:px-card-wide" data-banners="">
      {problems.map((b) => <Problem key={b.key} b={b} />)}
    </div>
  );
}

function Problem({ b }: { b: Said }) {
  const [open, setOpen] = React.useState(false);
  const id = `banner-${b.key}`;
  return (
    <div role="alert" data-banner={b.key} className="banner warn grid gap-inline border-0 border-l-2 border-solid border-warning py-inline pl-control-x">
      <div className="flex items-start gap-card">
        <p className="banner-h m-0 min-w-0 text-small font-semibold text-warning"><SaidText text={b.head} /></p>
        <button type="button" aria-expanded={open} aria-controls={id} data-banner-open=""
          className="shrink-0 cursor-pointer whitespace-nowrap rounded-control border-0 bg-transparent p-0 text-small text-accent underline underline-offset-2 hovered:text-accent-hover"
          onClick={() => setOpen(!open)}>Details</button>
      </div>
      <div id={id} hidden={!open} className="grid gap-inline text-small"><Words b={b} /></div>
    </div>
  );
}
