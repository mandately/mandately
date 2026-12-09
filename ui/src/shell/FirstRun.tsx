// The first run's note (shell.js `firstNote`): while the watch week's first pass has not measured your history, a screen
// that says what fills it (`fills` in its screen.json) shows that sentence on top, with the setup check's first missing
// piece above it (/api/watch `missing`: its words, its fix, the one command it runs, its rule) and Open on the screen
// where the setup is made (`setupHome`, Integrations). Today's words and hooks: `[data-first-run=<key>]`,
// `[data-first-missing]`, `[data-command]`, `[data-fills=<view>]`, `[data-banner-rule]`, `[data-open-setup]`.
import { Button } from "@/kit/controls";
import { Hint, Row, Said } from "@/kit/parts";
import { cn } from "@/lib/cn";

export type Missing = { key: string; says: string; fix?: string | null; command?: string | null; rule: string };

export function FirstRunNote({ view, fills, missing, home, onOpen }: {
  /** the view whose sentence this is (`area:upgrade`) */
  view: string; fills: string; missing?: Missing | null;
  /** the setup's home, its menu label (`Integrations`), where Open goes */
  home?: string | null; onOpen?: () => void;
}) {
  const m = missing;
  return (
    <section role="status" aria-label="Your first week" data-first-run={m ? m.key : ""}
      className={cn("banner first-run grid gap-inline rounded-card border border-solid bg-card px-control-x py-control-y", m ? "warn border-warning" : "border-border")}>
      {m ? <p className="banner-h m-0 font-semibold text-warning" data-first-missing={m.key}><Said text={m.says} /></p> : null}
      {m && m.fix ? <p className="banner-t m-0 text-small"><Said text={m.fix} /></p> : null}
      {m && m.command ? <p className="banner-t m-0 text-small"><code className="ic font-code text-code" data-command="">{m.command}</code></p> : null}
      <p className={cn("m-0", m ? "banner-t text-small" : "banner-h font-semibold")} data-fills={view}><Said text={fills} /></p>
      {m ? <Hint className="banner-r" data-banner-rule=""><Said text={`Rule: ${m.rule}.`} /></Hint> : null}
      {m && home ? <Row><Button data-open-setup="" onClick={onOpen}>{`Open ${home}`}</Button></Row> : null}
    </section>
  );
}
