// Go to (UI36, shell.js `renderGoto`): one box in the header, opened by `/` anywhere outside a field and by a click,
// closed by Esc. Issues, settings and words are the server's (/api/goto, after 120 ms); screens are the menu's own, and
// rules files the Files list's, so Go to and the menu never differ. Enter opens the first, once the server's answer for
// what was typed is in. On a phone it is an icon button with the same name, which opens the field over the header's row:
// Esc, Cancel or a pick closes it, the focus back on the button.
import * as React from "react";
import { useNavigate } from "@tanstack/react-router";
import { Button, FIELD } from "@/kit/controls";
import { Hint, Label, Status } from "@/kit/parts";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { pathOf } from "@/lib/paths";
import { PARAM as SETTING } from "@/lib/reveal";
import { menu, PATHS } from "./screens";

type Found = { kind: "issue"; key: string; title?: string; state?: string; from?: string }
  | { kind: "screen"; view: string; name: string; rank: number }
  | { kind: "setting"; file: string; key: string; title: string; place?: string }
  | { kind: "word"; word: string; does: string };
type Answer = { q: string; issue: Omit<Extract<Found, { kind: "issue" }>, "kind">[]; setting: Omit<Extract<Found, { kind: "setting" }>, "kind">[];
  word: Omit<Extract<Found, { kind: "word" }>, "kind">[]; board?: string };

const KINDS: [Found["kind"], string][] = [["issue", "Issues"], ["screen", "Screens"], ["setting", "Settings"], ["word", "Words"]];
const MAX = 8;

function rank(text: string, q: string): number {
  const t = String(text || "").toLowerCase();
  if (t.startsWith(q)) return 0;
  if (t.split(/[^a-z0-9]+/).some((w) => w && w.startsWith(q))) return 1;
  return q.split(/\s+/).every((p) => p && t.includes(p)) ? 2 : -1;
}

function screens(q: string): Found[] {
  const out: Extract<Found, { kind: "screen" }>[] = [];
  const add = (view: string, path: string[]) => {
    const own = rank(path[path.length - 1], q), whole = rank(path.join(" "), q);
    const r = own >= 0 ? own : whole >= 0 ? whole + 3 : -1;
    if (r >= 0) out.push({ kind: "screen", view, name: path.join(" · "), rank: r });
  };
  for (const [title, items] of menu()) for (const i of items) add(i.view, title ? [title, i.label] : [i.label]);
  return out.sort((a, b) => a.rank - b.rank).slice(0, MAX);
}

const NAME = "Go to an issue, a screen, a setting or a word";

function SearchIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={cn("goto-i size-icon fill-none stroke-muted", className)}>
      <circle cx="11" cy="11" r="7" strokeWidth="1.8" /><path d="M20 20l-4-4" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function GoTo({ files, issueLink, home, keep, phone = false }: { files: string[]; issueLink?: string | null;
  home: string; keep: string; phone?: boolean }) {
  const navigate = useNavigate();
  const [q, setQ] = React.useState(""), [open, setOpen] = React.useState(false);
  const [answer, setAnswer] = React.useState<Answer | null>(null), [error, setError] = React.useState("");
  const input = React.useRef<HTMLInputElement>(null), box = React.useRef<HTMLSpanElement>(null);
  const opener = React.useRef<HTMLButtonElement>(null);
  const [panel, setPanel] = React.useState(false);             // a phone's field, opened from its button
  const folded = phone && !panel;
  const back = React.useRef(false);                            // the focus goes back to the button once it is drawn
  const fold = React.useCallback(() => {
    setOpen(false);
    if (panel) { back.current = true; setPanel(false); }
  }, [panel]);
  React.useEffect(() => {
    if (panel) input.current?.focus();
    else if (back.current) { back.current = false; opener.current?.focus(); }
  }, [panel]);
  const pending = React.useRef<Promise<void> | null>(null), seq = React.useRef(0);
  const term = q.trim().toLowerCase();

  React.useEffect(() => {
    const slash = (e: KeyboardEvent) => {
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || t.closest?.("input, textarea, select"))) return;
      if (opener.current?.getClientRects().length) { e.preventDefault(); setPanel(true); setOpen(true); return; }
      if (!input.current || !input.current.getClientRects().length) return;
      e.preventDefault();
      input.current.focus();
      setOpen(true);
    };
    const away = (e: MouseEvent) => {
      const t = e.target as Node;                // a press that redrew its own button: its target left the page
      if (!t.isConnected || box.current?.contains(t) || opener.current?.contains(t)) return;
      setOpen(false);
      setPanel(false);
    };
    document.addEventListener("keydown", slash);
    document.addEventListener("click", away);
    return () => { document.removeEventListener("keydown", slash); document.removeEventListener("click", away); };
  }, []);

  React.useEffect(() => {
    const typed = q.trim();
    if (!typed) { pending.current = null; return; }
    const mine = ++seq.current;
    let done: () => void = () => {};
    pending.current = new Promise<void>((r) => { done = r; });
    const timer = setTimeout(async () => {
      try {
        const d = await api<Answer>(`/api/goto?q=${encodeURIComponent(typed)}`);
        if (mine === seq.current) { setAnswer(d); setError(""); }
      } catch (e) { if (mine === seq.current) setError((e as Error).message); }
      if (mine === seq.current) pending.current = null;
      done();
    }, 120);
    return () => { clearTimeout(timer); done(); };
  }, [q]);

  const d = answer && answer.q.toLowerCase() === term ? answer : null;
  const results = (): Found[] => {
    if (!term) return [];
    const fileHits = files.map((f) => ({ f, r: rank(f, term) })).filter((x) => x.r >= 0).sort((a, b) => a.r - b.r)
      .slice(0, 3).map(({ f }) => ({ kind: "setting", file: f, key: "", title: f }) as Found);
    const set = new Set(files);
    const settings = [...fileHits, ...(d ? d.setting.filter((s) => !files.length || set.has(s.file)).map((s) => ({ kind: "setting", ...s }) as Found) : [])];
    return [...(d ? d.issue.map((i) => ({ kind: "issue", ...i }) as Found) : []), ...screens(term), ...settings.slice(0, MAX),
      ...(d ? d.word.map((w) => ({ kind: "word", ...w }) as Found) : [])];
  };
  const found = results();
  const go = (path: string | null, search?: Record<string, string>) => {
    if (path) void navigate({ to: path, search: search as never, hash: keep || undefined });
  };
  const pick = (r: Found) => {
    if (input.current) { input.current.blur(); }
    setQ(""); setAnswer(null); fold();
    if (r.kind === "issue") {
      if (r.from === "board" && issueLink) return void window.open(issueLink.replace("{ref}", encodeURIComponent(r.key)), "_blank", "noopener");
      return go(pathOf(`issue:page:${r.key}`, PATHS));
    }
    if (r.kind === "screen") return go(pathOf(r.view, PATHS));
    if (r.kind === "setting")          // its screen, where the setting opens and scrolls into view (lib/reveal.ts), else Files
      return r.place ? go(pathOf(r.place, PATHS), { [SETTING]: `${r.file} ${r.key}` }) : go(pathOf(`file:${r.file}`, PATHS));
    return go(pathOf(home, PATHS));
  };
  const row = (r: Found) => {
    const [name, what] = r.kind === "issue" ? [`${r.key} ${r.title || ""}`.trim(), `issue · ${r.state || "not read yet"}${r.from === "board" ? " · on your board" : ""}`]
      : r.kind === "screen" ? [r.name, "screen"]
      : r.kind === "setting" ? [r.title, r.key ? `setting · ${r.file} · ${r.key}` : "file"]
      : [r.word, `word · ${r.does}`];
    const key = r.kind === "issue" || r.kind === "setting" ? (r.kind === "issue" ? r.key : r.file) : r.kind === "screen" ? r.view : r.word;
    return (
      <button key={`${r.kind}-${key}-${name}`} type="button" className="goto-r grid w-full cursor-pointer rounded-control border-0 bg-transparent px-control-x py-inline text-left text-text hovered:bg-page keyed:outline-offset-0"
        data-goto-kind={r.kind} data-goto-key={key} onClick={() => pick(r)}>
        <span className="goto-n truncate text-small font-medium">{name}</span><Hint as="span" className="truncate text-label">{what}</Hint>
      </button>
    );
  };
  const show = open && !!term;
  const groups = KINDS.map(([kind, title]) => [kind, title, found.filter((r) => r.kind === kind)] as const).filter(([, , rs]) => rs.length);
  if (folded) {
    return (
      <span className="goto-box ml-auto shrink-0" data-goto="">
        <button ref={opener} type="button" aria-label={NAME} aria-expanded={false} data-goto-open=""
          className="grid size-control cursor-pointer place-content-center rounded-button border border-solid border-input-border bg-card hovered:border-text"
          onClick={() => { setPanel(true); setOpen(true); }}>
          <SearchIcon />
        </button>
      </span>
    );
  }
  return (
    <span className="goto-box relative min-w-0 grow" data-goto="">
      <span ref={box} role="search" data-goto-box=""
        className={cn("goto block", panel && "fixed inset-x-0 top-0 z-40 grid gap-gap border-0 border-b border-solid border-border bg-card p-card shadow-overlay")}>
        <span className="flex items-center gap-gap">
        <label className="goto-field relative flex grow items-center">
          <SearchIcon className="pointer-events-none absolute left-control-x" />
          <input ref={input} id="goto-q" type="search" role="combobox" aria-autocomplete="list" data-goto-q=""
            autoComplete="off" spellCheck={false}
            aria-label={NAME} aria-controls="goto-list" aria-expanded={show}
            placeholder="Go to an issue, a screen or a setting" value={q}
            className={cn(FIELD, "pl-section text-small wide:pr-section [&::-webkit-search-cancel-button]:appearance-none")}
            onChange={(e) => { setQ(e.target.value); setOpen(true); if (!e.target.value.trim()) setAnswer(null); }} onClick={() => setOpen(true)}
            onKeyDown={async (e) => {
              if (e.key === "Escape") { e.preventDefault(); input.current?.blur(); fold(); }
              else if (e.key === "Enter") {
                e.preventDefault();
                if (pending.current) await pending.current;
                const first = results()[0];
                if (first) pick(first);
              }
            }} />
          <kbd aria-hidden="true" title="Press / to go to" className="kbd pointer-events-none absolute right-control-x rounded-control border border-solid border-border px-inline font-code text-label text-muted max-wide:hidden">/</kbd>
        </label>
        {panel ? <Button tone="ghost" data-goto-close="" onClick={() => { setQ(""); setAnswer(null); fold(); }}>Cancel</Button> : null}
        </span>
        <div id="goto-list" className={cn("goto-list grid max-h-[60vh] gap-gap overflow-y-auto rounded-card border border-solid border-border bg-card p-gap",
          panel ? "static" : "absolute left-0 right-0 z-30 mt-inline shadow-overlay")}
          data-goto-list="" hidden={!show} aria-label="Go to">
          {error ? <Status tone="bad">{error}</Status> : null}
          {groups.map(([kind, title, rs]) => (
            <div key={kind} className="goto-g grid gap-px" data-goto-group={kind}>
              <Label className="px-control-x">{title}</Label>
              {rs.map(row)}
            </div>
          ))}
          {d && d.board === "searched" && d.issue.length ? <Hint data-goto-board="">From your board's search: the ledger has not read these issues yet.</Hint> : null}
          {d && d.board && d.board !== "searched" ? <Hint data-goto-board="">{d.board}</Hint> : null}
          {!d && !error ? <Hint data-goto-reading="">Searching your issues, settings and words…</Hint>
            : !found.length ? <Hint data-goto-none="">Nothing matches {q.trim()}.</Hint> : null}
        </div>
      </span>
    </span>
  );
}
