// The record of words (shell.js `W`, `refreshWords`, `saidRow`): the words on the ledger in the last two weeks, the
// page's and the board's, each saying where it came from (core.words `trail`, GET /api/words). A word said on the page
// reads it again (kit/word.tsx). Today's hooks: `[data-said]` with `data-from` and `data-state`, `[data-open-issue]`,
// `[data-came-from]`.
import { useRead } from "@/lib/reads";
import { useShownSession } from "@/lib/rights";
import { when } from "@/lib/words";
import { AppLink } from "./link";
import { Badge, Hint, Said as SaidText } from "./parts";

export type Said = { id: string; name: string; word: string; issue: string; from: string; at: string; waiting?: boolean;
  verdict?: string | null; reason?: string | null };

/** The words of the last two weeks, read once for every part that shows them. */
export function useWords() {
  const team = useShownSession()?.mode === "team";
  return useRead<{ words: Said[]; control?: string | null; reading?: boolean }>("/api/words", {}, team);
}

/** One word on the record: who said it, on which issue, where, when, and what the rules made of it. */
export function SaidRow({ w }: { w: Said }) {
  const [tone, tag] = w.waiting ? ["neutral", "Waits for the next pass"] as const : w.verdict === "refuse" ? ["bad", "Refused"] as const : ["ok", "Recorded"] as const;
  return (
    <div className="s-row said flex min-w-0 flex-wrap items-start justify-between gap-gap border-0 border-b border-solid border-border p-card last:border-b-0"
      data-said={w.id} data-from={w.from} data-state={w.waiting ? "waiting" : w.verdict || undefined}>
      <div className="s-row-l grid min-w-0 grow basis-tile gap-inline">
        <p className="s-row-t m-0 [overflow-wrap:anywhere]">{w.name} said {w.word} on {w.issue}</p>
        {w.reason ? <p className="s-row-d m-0 text-small text-muted [overflow-wrap:anywhere]"><SaidText text={w.reason} /></p> : null}
      </div>
      <div className="s-row-c said-c flex min-w-0 flex-wrap items-center gap-gap">
        <AppLink to={`/issues/${encodeURIComponent(w.issue)}`} className="mono whitespace-nowrap font-code text-code" data-open-issue={w.issue}>Open {w.issue}</AppLink>
        <Badge tone={tone}>{tag}</Badge>
        <Badge data-came-from={w.from}>{w.from === "ui" ? "From this page" : "From the board"}</Badge>
        <Hint as="span">{when(w.at)}</Hint>
      </div>
    </div>
  );
}
