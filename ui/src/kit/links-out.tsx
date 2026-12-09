// Where the detail lives (STK-5114, the owner's looks of 2026-12-07): one compact card, a row per link out, the board, the
// clock, the charts and the record, each with the one short fact a screen's read says of it under its name and an arrow,
// on one line at 390 px and never cut with an ellipsis (cli/overview.py `links`). The
// record opens the Record screen, whose Export tab exports it. A link whose address the stack lacks stays, off, naming
// the setting that gives it (STK-3178), as every element not built does. Today's hooks: `.out[data-out]`,
// `[data-off-link]`, `[data-out-why]`, `[data-holds]`, `[data-record]`.
import { useMutation } from "@tanstack/react-query";
import { useShownSession } from "@/lib/rights";
import { apiFile } from "@/lib/api";
import { LinkCard } from "./link-card";
import { Card, Hint, Said } from "./parts";

const OUT = [["board", "Board", "Multica", "MULTICA_APP_URL"],
  ["hatchet", "Clock", "Hatchet", "HATCHET_URL"],
  ["grafana", "Charts", "Grafana", "GRAFANA_URL"]] as const;

const ROW = "out flex items-center justify-between gap-gap rounded-none border-0 border-b border-solid border-border px-card py-nudge last:border-b-0";

/** The links out and the record, a row each, with what each holds (`detail`, keyed board, hatchet, grafana and ledger). */
export function LinksOut({ detail = {} }: { detail?: Record<string, string | null | undefined> }) {
  const session = useShownSession();
  const team = session?.mode === "team";
  const links = session?.links || {};
  const holds = (k: string) => (detail[k] ? <Hint as="span" className="break-words" data-holds={k}>{detail[k]}</Hint> : null);
  const name = (what: string, tool: string) => <span className="out-n text-small"><span className="font-semibold">{what}</span> · {tool}</span>;
  const arrow = <span aria-hidden="true" className="out-a shrink-0 text-muted">→</span>;
  return (
    <section className="outs-sec grid min-w-0 gap-gap" aria-label="Where the detail lives">
      <h2 className="m-0 text-subheading">Where the detail lives</h2>
      <Card className="outs gap-0 p-0 wide:p-0">
        {OUT.map(([k, what, tool, key]) => (links[k] ? (
          <LinkCard key={k} className={ROW} href={links[k]} data-out={k}>
            <span className="grid min-w-0">{name(what, tool)}{holds(k)}</span>{arrow}
          </LinkCard>
        ) : (
          <LinkCard key={k} className={ROW} off data-out={k} data-off-link="">
            <span className="grid min-w-0">{name(what, tool)}
              {team ? <Hint as="span" data-out-why=""><Said text={`Set \`${key}\` in \`deploy/.env\` to link it.`} /></Hint> : holds(k)}</span>
          </LinkCard>
        )))}
        <LinkCard className={ROW} to="/record" data-record="">
          <span className="grid min-w-0">{name("Record", "Ledger")}{holds("ledger")}</span>{arrow}
        </LinkCard>
      </Card>
    </section>
  );
}

/** The signed record's export (STK-3103): POST /api/record answers the zip of its 4 files, signed with the key the
 *  stack's setting names; it is saved under the name the stack gives it. A refusal is said in place; a session that
 *  ended shows the sign-in, as any call's does (lib/api.ts). */
export function useRecordExport() {
  return useMutation({
    mutationFn: () => apiFile("/api/record", {}),
    meta: { inPlace: true },
    onSuccess: ({ blob, name }) => {
      const url = URL.createObjectURL(blob);
      const a = Object.assign(document.createElement("a"), { href: url, download: name || "mandately-record.zip", hidden: true });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    },
  });
}
