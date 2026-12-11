// One file's change opened as a pull request (today's shell.js `filePr`, STK-3078): a button, the question asked in
// place, then POST /api/pull-request with that one file. The stack's refusal is the one mutation handler's toast
// (lib/query.ts); the answer goes to `done`, which says what opened where it was asked.
import * as React from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { READ_ONLY, useShownSession } from "@/lib/rights";
import { Button } from "./controls";
import { Hint, InlineConfirm, Status, type Hooks } from "./parts";
import { OutLink } from "./link";

/** A file's draft entry, as /api/setting and the file page make it (cli/admin.py `_pull_request`). */
export type Entry = { path: string; hash?: string | null; delete?: boolean; skill?: boolean; folder?: string } & Record<string, unknown>;
/** What /api/pull-request answers. */
export type Opened = { pull_request?: string; title?: string; url?: string; held?: boolean } & Record<string, unknown>;


export function FilePr({ label = "Open as a pull request", tone = "primary", entry, what, ready, empty, done, from = "library",
  notes = [], hooks, asked = null }: {
  label?: string; tone?: "primary" | "quiet" | "danger";
  /** the file's draft entry, or a promise of it */
  entry: () => Entry | Promise<Entry>;
  /** names the change in the pull request's title */
  what: string;
  /** whether there is a change to open */
  ready: boolean;
  /** said beside the button while there is none */
  empty?: string;
  done: (r: Opened) => void;
  /** where it was asked (cli/admin.py `PR_FROM`) */
  from?: string;
  /** what it changes, in words */
  notes?: (string | null | undefined)[];
  hooks?: Hooks;
  /** opens with its question asked (the states page) */
  asked?: Entry | null;
}) {
  const [asking, setAsking] = React.useState<Entry | null>(asked);
  const readOnly = !!useShownSession()?.person?.read_only;    // shell.js filePr: no right, the one line beside it
  const [error, setError] = React.useState("");
  const box = React.useRef<HTMLDivElement>(null);
  const asked_ = React.useRef(false);                 // the person asked: the question takes the focus
  const open = useMutation({
    mutationFn: (e: Entry) => api<Opened>("/api/pull-request", { files: [e], title: what, from, notes: notes.filter(Boolean) }),
    onSuccess: (r) => { setAsking(null); done(r); },
    onError: () => setAsking(null),
  });
  React.useEffect(() => {
    if (asking && asked_.current) box.current?.querySelector<HTMLButtonElement>(".confirm button")?.focus();
    asked_.current = false;
  }, [asking]);
  if (asking) {
    const does = asking.delete ? "deletes" : asking.hash === null ? "adds" : "changes";
    const where = asking.skill ? `${asking.folder}/${asking.path}` : `.mandately/${asking.path}`;
    return (
      <div ref={box} className="word pr grid min-w-0 gap-gap" data-file-pr="" role="group" aria-label="Open it as a pull request">
        <InlineConfirm className="word-q" question={`Open this as a pull request? It ${does} ${where}. Nothing is saved here; the owner's go merges it.`}
          yes="Open the pull request" sending={open.isPending} onYes={() => open.mutate(asking)} onNo={() => setAsking(null)} />
      </div>
    );
  }
  const off = readOnly || !ready;
  return (
    <div ref={box} className="word pr flex min-w-0 flex-wrap items-center gap-gap" data-file-pr="">
      <Button tone={tone} disabled={off} {...hooks} onClick={async () => {
        try { setError(""); asked_.current = true; setAsking(await entry()); } catch (e) { setError((e as Error).message); }
      }}>{label}</Button>
      {readOnly ? <Hint as="span">{READ_ONLY}</Hint>
        : off && empty ? <Hint as="span">{empty}</Hint> : null}
      {error ? <Status tone="bad" data-pr-refused="">{error}</Status> : null}
    </div>
  );
}

/** A pull request opened from a screen (shell.js `prOpened`): its number and title, and who decides its merge, with a
 *  link to it. B's `SettingOpened` says a setting's own; this is the line of any other (Overview's ship question). */
export function PrOpened({ r }: { r: Opened }) {
  return (
    <p className="posted m-0 text-small text-accent" role="status" data-pr-opened={r.pull_request || ""}>
      Opened {r.pull_request || "the pull request"}: {r.title}. {r.held ? "It waits for the owner's go." : "The merge check decides the merge."}{" "}
      {r.url ? <OutLink href={r.url}>Open the pull request</OutLink> : null}
    </p>
  );
}
