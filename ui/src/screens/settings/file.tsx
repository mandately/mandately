// A rules file's own page under Settings > Files (`/settings/files/<path>`, STK-3735, STK-4074), on the kit: the file's
// title, where it is kept and whose it is, drawn at once from its row of the Files list (`useFileRow`), then from its own
// read (/api/file-head), and four sections, each at its own address (`?tab=`, Overview the plain one) and its own read
// (cli/settings.py `FILE_PARTS`, STK-5474), so a big file's text, the default pack's and its versions are read only as
// their section opens. Overview (/api/file-form): its form from its schema (the vendored json-editor, inventory decision
// 3), each key with where its value comes from and the screens that hold it or Files only; a role's or an agent's
// settings and its instructions; lifecycle.yml's own tool; any other file's values. Text (/api/file-text): the whole
// file, checked and saved. Default pack (/api/file-pack): the pack's file and the folder's changes to it. Versions
// (/api/file-versions): each commit with what it changed and what changed since. A change is the page's one change:
// what it does in words, the check, the lines it makes, then on the stack a pull request (the kit's FilePr) and on a
// laptop a save to disk (POST /api/save, /api/edit); leaving with a change not saved asks first, whichever section holds
// it. The app keeps no draft (decision 2). Today's admin.js (`open` to `versions`) and settings.js (`FILES_FORM`) are
// the spec: their words and hooks are kept.
import * as React from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useBlocker } from "@tanstack/react-router";
import { Fold } from "@/kit/advanced";
import { Button, Textarea } from "@/kit/controls";
import { RulesForm, type Starts } from "@/kit/json-editor";
import { AppLink, useGo } from "@/kit/link";
import { Dialog, toasts } from "@/kit/overlays";
import { Page } from "@/kit/page";
import { ReadOnlySays } from "@/kit/people";
import { FilePr, PrOpened, type Entry, type Opened } from "@/kit/pull-request";
import { Badge, Card, Diff, Label, Row, RuleRef, Said, Status, Tabs, type Rule } from "@/kit/parts";
import { Part, sectionsAt } from "@/kit/section";
import { FactsSkeleton, RowsSkeleton } from "@/kit/shapes";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { pathOf } from "@/lib/paths";
import { readKey, useRead } from "@/lib/reads";
import { useRights, useShownSession } from "@/lib/rights";
import { clone, editWords, fromForm, isObj, opsFor, orderLike, type Obj, type Op } from "@/lib/rules-form";
import { useSearchParam } from "@/lib/search";
import { when } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import { Prose } from "@/kit/prose";
import { Value } from "./file-parts";
import { PlaceLink, useFileRow, type FileRow, type Files } from "./index";
import { LifecycleTool, type Pick } from "./lifecycle";

type Version = { sha: string; short: string; subject: string; at: string; author: string };
type Part_ = { reading?: boolean; as_of?: string; path: string };
/** Each section's read (cli/settings.py `FILE_PARTS`): Overview's form, the text, the default pack's, the versions. */
type Form = Part_ & { title: string; capability: string | null; new: boolean; hash: string | null; schema: Obj | null; schema_file: string | null;
  summary: { kind: string; doc?: unknown; front?: unknown; body?: string; message?: string } };
type Text = Part_ & { in_folder: boolean; new: boolean; hash: string | null; text: string | null; pack_text: string | null };
type Pack = Part_ & { in_folder: boolean; pack_text: string | null; pack_diff: string[] };
type Versions_ = Part_ & { versions: Version[] };
type KeyRow = { key: string; title: string; line: string; held: { place: string }[]; whole: boolean;
  files_only: { key: string; why: string }[]; shown: boolean };
type Keys = { reading?: boolean; keys: KeyRow[]; files_only: unknown[]; rules: { held: Rule; files_only: Rule; schema: Rule } };
type Review = { error: string } | { ok: boolean; diff: string[]; problem?: string | null };
type Then = { sha: string; text: string; diff: string[]; to_now: string[] };
type Said_ = { kind: "" | "ok" | "bad"; text: string };
type Tab = "overview" | "text" | "pack" | "versions";
/** What the page holds of the file while it is open (admin.js `S`): the model a tool or a form changes, against the
 *  file as read (`orig`); a markdown file's text below its settings; the review asked for; the version chosen; what
 *  each form first showed. A save or a pull request reads the file again and starts afresh. */
type Ed = { key: string; orig: Obj | null; model: Obj | null; bodyOrig?: string; body?: string; review: Review | null;
  sha: string | null; starts: Starts; gen: number; pick: Pick | null };
type View = { status: Said_ | null; saved: string | null; opened: Opened | null; at: Tab; md: "write" | "preview"; versions: "diff" | "now";
  session: number; pick: Pick | null; deleting: boolean; putBack: Then | null };

const MANY = ["roles", "agents"];         // a capability kept in one file per role or agent: a list, then each file
const TOOLS = ["lifecycle.yml"];          // a capability's own tool; the others show their overview
const ROUTE: Record<Tab, string> = { overview: "/api/file-form", text: "/api/file-text", pack: "/api/file-pack", versions: "/api/file-versions" };
const SHAPE: Record<Tab, React.ReactNode> = { overview: <FactsSkeleton n={6} />, text: <FactsSkeleton n={8} label={false} />,
  pack: <FactsSkeleton n={4} label={false} />, versions: <Card><RowsSkeleton n={4} /></Card> };

/** A file's text as the page opened it: the folder's, the default pack's, or nothing for one the team may add. */
const startText = (f?: Text) => f?.text ?? f?.pack_text ?? "";
/** Why a file the folder lacks still matters: the default pack's applies, or Mandately runs without it. */
const lacks = (f: { new: boolean }) => (f.new ? "Your folder has no copy of this file, and Mandately runs without it."
  : "Your folder has no copy of this file, so the default pack's applies.");
const HINT = "hint m-0 text-small text-muted";
const NOTE = "note m-0 max-w-reading text-muted";

function opened(f: Form | undefined, key: string, pick: Pick | null): Ed {
  const sum = f?.summary;
  const doc = !f || !sum ? null : sum.kind === "yaml" && isObj(sum.doc) ? sum.doc // copy-lint: allow (a file kind, not copy)
    : sum.kind === "markdown" && f.schema ? (isObj(sum.front) ? sum.front : {}) : null;
  const orig = doc && (TOOLS.includes(f!.path) || f!.schema) ? clone(doc) : null;
  const body = sum?.kind === "markdown" ? sum.body : undefined;
  return { key, orig, model: orig ? clone(doc) : null, bodyOrig: body, body, review: null, sha: null, starts: new Map(), gen: 0, pick };
}

export function FilePage({ path }: { path: string }) {
  return <FileView key={path} path={path} />;
}

function FileView({ path }: { path: string }) {
  const client = useQueryClient();
  const session = useShownSession();
  const may = useRights().may(null);
  const opensPr = session?.mode === "team" && !session.laptop;      // admin.js `opensPr`: the stack, not a laptop
  const query = React.useMemo(() => ({ path }), [path]);
  const head = useRead<Files>("/api/file-head", query), listed = useFileRow(path);
  const list = head.data ?? listed?.[0], h: FileRow | undefined = head.data?.files[0] ?? listed?.[1];
  const [tabAt, setTabAt] = useSearchParam("tab");
  const [tab, links] = sectionsAt<Tab>(tabAt, h?.title || path, location.pathname, { overview: "Overview", text: "Text", pack: "Default pack",
    versions: h?.versions.count ? `Versions (${h.versions.count})` : "Versions" }, undefined, (t) => ({ ahead: [[ROUTE[t], query]] }));
  const reads = { overview: useRead<Form>(ROUTE.overview, query, tab === "overview"), text: useRead<Text>(ROUTE.text, query, tab === "text"),
    pack: useRead<Pack>(ROUTE.pack, query, tab === "pack"), versions: useRead<Versions_>(ROUTE.versions, query, tab === "versions") };
  const f = reads.overview.data, t = reads.text.data;
  const keys = useRead<Keys>("/api/files/keys", query, tab === "overview" && !!(f ? f.schema : h?.schema));

  const [view, setView] = React.useState<View>({ status: null, saved: null, opened: null, at: tab, md: "write", versions: "diff", session: 0,
    pick: null, deleting: false, putBack: null });
  const [was, setWas] = React.useState(tab);      // a section opened: what was said in another goes
  if (was !== tab) { setWas(tab); if (view.at !== tab) setView((v) => ({ ...v, status: null, saved: null, opened: null })); }
  const key = `${f?.hash}\n${view.session}`;
  const [ed, setEd] = React.useState<Ed>(() => opened(f, key, null));
  if (ed.key !== key) setEd(opened(f, key, view.pick));       // the file read again: its page as it opens
  const edRef = React.useRef(ed);
  React.useLayoutEffect(() => { edRef.current = ed; });
  const update = React.useCallback((fn: (e: Ed) => Ed) => {
    const next = fn(edRef.current);
    edRef.current = next;
    setEd(next);
  }, []);
  // the Text section's text, from its own read, kept while another section shows
  const textKey = `${t?.hash}\n${view.session}`;
  const [text, setText] = React.useState({ key: textKey, text: startText(t) });
  if (text.key !== textKey) setText({ key: textKey, text: startText(t) });
  const textRef = React.useRef(text.text);
  React.useLayoutEffect(() => { textRef.current = text.text; });
  const [flushes] = React.useState(() => new Set<() => void>());

  const ops = ed.orig && ed.model ? opsFor(ed.orig, ed.model) : [];
  const bodyDirty = ed.body !== undefined && ed.body !== ed.bodyOrig;
  const textDirty = !!t && text.text !== startText(t);
  const dirty = textDirty || ops.length > 0 || bodyDirty;
  const editsOf = (e: Ed): Entry => ({ path, hash: f?.hash ?? null, ops: e.orig && e.model ? opsFor(e.orig, e.model) : [],
    ...(e.body !== undefined && e.body !== e.bodyOrig ? { body: e.body } : {}) });

  // --- leaving with changes not saved: the page's own dialog, Keep editing first --------------------------------------
  const guard = React.useRef({ dirty, gone: false });
  React.useLayoutEffect(() => { guard.current.dirty = dirty; });
  // the page's sections are in its address (`?tab=`, `?lifecycle=`): a move between them stays on the page
  const leave = useBlocker({ shouldBlockFn: ({ current, next }) => current.pathname !== next.pathname && guard.current.dirty
    && !guard.current.gone, withResolver: true,
    enableBeforeUnload: () => guard.current.dirty && !guard.current.gone });
  const n = ops.length + (bodyDirty ? 1 : 0);
  const what = n ? `${n} ${n === 1 ? "change" : "changes"}` : "an edit to its text";
  const title = h?.title || f?.title || path;

  // --- what reads the file again, and each change's own way to the file ------------------------------------------------
  const reopen = async (pick: Pick | null = null) => {
    await Promise.all([client.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith("/api/file-")
      && (q.queryKey[1] as { path?: string } | undefined)?.path === path }),
    ...["/api/state", "/api/files/keys", "/api/files"].map((r) => client.invalidateQueries({ queryKey: [r] }))]);
    setView((v) => ({ ...v, session: v.session + 1, pick }));
  };
  const said = (at: Tab, kind: Said_["kind"], words: string) => setView((v) => ({ ...v, at, status: { kind, text: words } }));
  const say = (kind: Said_["kind"], words: string) => said(tab, kind, words);
  const savedHere = (words: string) => setView((v) => ({ ...v, at: tab, saved: words }));
  const prDone = async (r: Opened) => {                       // the file reads as merged again, and says what opened
    toasts.add({ title: `Opened ${r.pull_request || "the pull request"}` });   // the click rule: a toast, and the line in place
    await reopen();
    setView((v) => ({ ...v, at: tab, opened: r, status: tab === "text" ? null : v.status }));
  };
  const read = <T,>(at: Tab) => client.fetchQuery({ queryKey: readKey(ROUTE[at], query), queryFn: () => api<T>(`${ROUTE[at]}?path=${encodeURIComponent(path)}`) });
  const review = async () => {
    for (const flush of [...flushes]) flush();                // Review reads the field just left (STK-3765)
    const asked = editsOf(edRef.current), was_ = JSON.stringify(asked);
    let r: Review;
    try { r = await api<Review>("/api/edit", asked); } catch (e) { r = { error: (e as Error).message }; }
    if (JSON.stringify(editsOf(edRef.current)) === was_) update((e) => ({ ...e, review: r }));   // a change since: asked again
  };
  const saveTool = async () => {
    try { await api("/api/edit", { ...editsOf(edRef.current), save: true }); } catch (e) {
      update((x) => ({ ...x, review: { error: (e as Error).message } }));
      return;
    }
    await reopen(edRef.current.pick);
    savedHere(`Saved .mandately/${path}. Commit it and open a pull request to change your rules.`);
  };
  const save = async () => {
    if (!dirty && t?.in_folder) return say("ok", "Nothing to save: the file on disk holds this text.");
    try { await api("/api/save", { path, text: textRef.current, hash: t?.hash ?? null }); } catch (e) { return say("bad", (e as Error).message); }
    await reopen();
    said("text", "ok", `Saved .mandately/${path}. Commit it and open a pull request to change your rules.`);
  };
  const check = async () => {
    try {
      const r = await api<{ ok: boolean; problem?: string }>("/api/check", { path, text: textRef.current });
      say(r.ok ? "ok" : "bad", r.ok ? "Your rules pass the check with this change." : `The check found a mistake: ${r.problem}`);
    } catch (e) { say("bad", (e as Error).message); }
  };
  const go = useGo();
  const remove = async () => {
    try { await api("/api/save", { path, delete: true, hash: t?.hash ?? null }); } catch (e) {
      setView((v) => ({ ...v, deleting: false }));
      return say("bad", (e as Error).message);
    }
    const left = await api<{ files: { path: string }[] }>("/api/state");
    void client.invalidateQueries({ queryKey: ["/api/state"] });
    if (!left.files.find((x) => x.path === path)) {                       // its list: Agents > Roles, or Agents
      guard.current.gone = true;
      return go(`area:${path.split("/")[0]}`);
    }
    await reopen();
    setView((v) => ({ ...v, deleting: false, at: "text",
      status: { kind: "ok", text: `Deleted .mandately/${path}. Commit it and open a pull request to change your rules.` } }));
  };
  const packText = async () => (await read<Pack>("pack")).pack_text;
  const writePack = useMutation({ mutationFn: async () => api("/api/save", { path, text: await packText(), hash: null }),
    onSuccess: async () => {
      await reopen();
      savedHere(`Saved .mandately/${path}, the default pack's text. Commit it and open a pull request to change your rules.`);
    } });
  // Discard takes back the settings and keeps the text below them, as today's change bar did (admin.js `changeBar`)
  const discard = () => update((e) => ({ ...e, model: e.orig ? clone(e.orig) : e.model, review: null, gen: e.gen + 1 }));
  const putBack = async (v: Then) => {
    const now = await read<Text>("text");                     // the Text section's read first: the text goes over it
    update((e) => ({ ...e, model: e.orig ? clone(e.orig) : e.model, body: e.bodyOrig, gen: e.gen + 1 }));
    setText({ key: `${now.hash}\n${view.session}`, text: v.text });
    setTabAt("text");
    setView((x) => ({ ...x, putBack: null, at: "text", status: { kind: "", text: `This is the text at ${v.sha.slice(0, 7)}. Save to put it back.` } }));
  };
  const formChange = (fn: (m: Obj) => Obj) => update((e) => ({ ...e, model: fn(e.model as Obj), review: null }));
  const fromTheForm = (val: unknown, start: unknown) =>
    update((e) => ({ ...e, model: fromForm(val, f?.schema || undefined, e.orig, start) as Obj, review: null }));

  // --- what the last save did, said once: saved to disk here, or on the stack the pull request it opened (STK-3078) ----
  const savedLine = view.opened ? <PrOpened r={view.opened} />
    : view.saved ? <Status tone="ok">{view.saved}</Status> : null;

  // --- the change bar: what a tool changed, the lines it makes, the check, then save -----------------------------------
  const r = ed.review;
  const bar = (fm: Form) => (
    <div data-bar="">
      {n || r ? (
        <section className="changes grid min-w-0 gap-stack rounded-card border border-solid border-accent bg-card p-card" role="region" aria-label="Your changes">
          <Row>
            <strong>{`${n} ${n === 1 ? "change" : "changes"} not saved`}</strong>
            <span className="spacer grow" />
            <Button tone="ghost" onClick={discard}>Discard</Button>
            <Button tone="primary" startsChange onClick={() => void review()}>{r ? "Check again" : opensPr ? "Review the change" : "Review and save"}</Button>
          </Row>
          {!r ? null : "error" in r ? <Status tone="bad"><Said text={r.error} /></Status> : (
            <div className="grid min-w-0 gap-stack">
              <ul className={cn(NOTE, "grid gap-inline pl-card")} data-edit-words="">
                {editWords(ops as Op[], fm.schema, ed.orig).map((w, i) => <li key={i}><Said text={w} /></li>)}
              </ul>
              <Status tone={r.ok ? "ok" : "bad"}><Said text={r.ok ? `Your rules pass the check with these changes. ${opensPr ? "The pull request" : "Saving"} changes these lines in .mandately/${path}:`
                : `The check found a mistake: ${r.problem}`} /></Status>
              {r.ok || !fm.schema_file ? null : <p className="from m-0 font-code text-label text-muted" data-rule={`${fm.schema_file} properties`}>{`Held to ${fm.schema_file}`}</p>}
              <Diff lines={r.diff} />
              {r.ok ? (
                <Row>
                  {opensPr ? <FilePr entry={() => editsOf(edRef.current)} what={`Change ${path}`} ready done={(x) => void prDone(x)} />
                    : <Button tone="primary" startsChange onClick={() => void saveTool()}>Save</Button>}
                  <span className="note text-small text-muted">{opensPr ? "Nothing is saved here; the owner's go merges it." : "It commits nothing: open a pull request to change your rules."}</span>
                </Row>
              ) : null}
            </div>
          )}
        </section>
      ) : null}
    </div>
  );

  // --- the sections ----------------------------------------------------------------------------------------------------
  const summary = (fm: Form) => {
    const s = fm.summary, form = { f: fm, ed, keys, ops: ops as Op[], flushes, may, formChange };
    if (s.kind === "error") return <Status tone="bad"><Said text={s.message || ""} /></Status>;
    if (s.kind === "markdown") {
      const label = MANY.includes(fm.capability || "") ? "Instructions" : "Text";
      return (
        <div className="grid min-w-0 gap-stack">
          {savedLine}{bar(fm)}
          {fm.schema && ed.model ? (
            <FileForm {...form} name="front" title="Settings" onChange={fromTheForm} />
          ) : isObj(s.front) || s.front ? <Card><h3 className="m-0 text-subheading">Settings</h3><Value v={s.front} /></Card> : null}
          <Card className="md-card">
            <div className="md-head flex min-w-0 flex-wrap items-center justify-between gap-stack">
              <h3 className="m-0 text-subheading">{label}</h3>
              <Tabs label="Write or preview" value={view.md} tabs={[{ value: "write", label: "Write" }, { value: "preview", label: "Preview" }]}
                onValueChange={(md) => setView((v) => ({ ...v, md, saved: null, opened: null }))} />
            </div>
            {view.md === "write" ? (
              <Textarea className="md min-h-[40vh] resize-y font-text text-body" spellCheck aria-label={`The text of ${fm.title}`} value={ed.body || ""}
                readOnly={!may} onChange={(e) => { const body = e.target.value; update((x) => ({ ...x, body, review: null })); }} />
            ) : (
              <div className="preview prose-box min-w-0">
                {(ed.body || "").trim() ? <Prose text={ed.body || ""} /> : <p className="empty m-0 text-muted">Nothing to preview yet.</p>}
              </div>
            )}
          </Card>
        </div>
      );
    }
    if (s.kind === "yaml" && fm.schema && !TOOLS.includes(path) && ed.model) { // copy-lint: allow (a file kind, not copy)
      return (
        <div className="grid min-w-0 gap-stack">
          {savedLine}
          {fm.new ? <p className={NOTE}>{`${lacks(fm)} Set a value below and save to add .mandately/${path}.`}</p> : null}
          {bar(fm)}
          <FileForm {...form} name="file" fresh={fm.new} onChange={fromTheForm} />
        </div>
      );
    }
    if (TOOLS.includes(path) && ed.model) {
      return (
        <div className="grid min-w-0 gap-stack">
          {savedLine}{bar(fm)}
          <LifecycleTool model={ed.model} orig={ed.orig || {}} schema={fm.schema} pick={ed.pick} gen={`${ed.key} ${ed.gen}`} may={may}
            starts={ed.starts} flushes={flushes} formChange={formChange}
            onPick={(pick) => { update((e) => ({ ...e, pick })); setView((v) => ({ ...v, saved: null, opened: null })); }}
            change={(fn, pick) => update((e) => {
              const m = clone(e.model as Obj);
              fn(m);
              return { ...e, model: m, review: null, pick: pick === undefined ? e.pick : pick };
            })} />
        </div>
      );
    }
    return <Card><Value v={s.doc} /></Card>;
  };

  const edit = (tx: Text) => {
    const many = tx.in_folder && MANY.includes(h?.capability || "");       // a role's or an agent's own file may go
    const intro = opensPr ? (tx.in_folder
      ? "Open as a pull request checks your whole rules folder with this change, the way every mand reads it. It walks a request of each impact class to done, then opens a pull request with the file. Nothing is saved here; the owner's go merges it."
      : `${lacks(tx)} Open as a pull request adds this text to .mandately/, after the same check, and your copy applies once it merges.`)
      : tx.in_folder
        ? "Save checks your whole rules folder with this change, the way every mand reads it, and writes the file only when it passes. It commits nothing: open a pull request to change your rules."
        : `${lacks(tx)} Save puts this text into .mandately/, after the check, and from then on your copy applies.`;
    const st = view.status;
    const line = st ? st.text : dirty ? "Changes not saved yet." : "";
    return (
      <div className="grid min-w-0 gap-stack">
        {savedLine}
        <p className={NOTE}>{intro}</p>
        <Textarea spellCheck={false} wrap="off" aria-label={`The text of ${path}`} value={text.text} readOnly={!may}
          className="min-h-[60vh] resize-y whitespace-pre"
          onChange={(e) => { const v = e.target.value; setText((x) => ({ ...x, text: v })); setView((x) => ({ ...x, status: null })); }}
          onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); if (!opensPr) void save(); } }} />
        <Row>
          {opensPr ? (
            <FilePr entry={() => ({ path, hash: tx.hash, text: textRef.current })} what={`${tx.in_folder ? "Change" : "Add"} ${path}`}
              ready={textDirty} empty="Change the text first: it holds your rules as merged." done={(x) => void prDone(x)} />
          ) : <Button tone="primary" startsChange onClick={() => void save()}>{tx.in_folder ? "Save" : "Save into .mandately/"}</Button>}
          <Button onClick={() => void check()}>Check</Button>
          <Button tone="ghost" onClick={() => { setText((x) => ({ ...x, text: startText(tx) })); setView((v) => ({ ...v, status: null })); }}>Undo changes</Button>
          {many && opensPr ? (
            <FilePr label="Delete file" tone="danger" entry={() => ({ path, hash: tx.hash, delete: true })} what={`Delete ${path}`}
              ready done={(x) => void prDone(x)} />
          ) : many ? <Button tone="danger" startsChange onClick={() => setView((v) => ({ ...v, deleting: true }))}>Delete file</Button> : null}
        </Row>
        <p role="status" aria-live="polite" className={cn("status m-0 min-h-stack whitespace-pre-wrap break-words", st?.kind,
          st?.kind === "ok" && "text-accent", st?.kind === "bad" && "text-danger")}>{line ? <Said text={line} /> : null}</p>
      </div>
    );
  };

  const pack = (p: Pack) => {
    if (p.pack_text === null) return <p className={NOTE}>The default pack has no file of this name: this one is your team's own.</p>;
    const shown = <Card><pre className="text m-0 overflow-x-auto font-code text-code">{p.pack_text}</pre></Card>;
    if (!p.in_folder) return <div className="grid min-w-0 gap-stack"><p className={NOTE}>Your folder has no copy of this file, so the default pack's applies:</p>{shown}</div>;
    if (!p.pack_diff.length) return <p className={NOTE}>Same as the default pack's file, line for line.</p>;
    return (
      <div className="grid min-w-0 gap-stack">
        <p className={NOTE}>Your changes to the default pack's file: lines with + are yours, lines with - are the pack's.</p>
        <Diff lines={p.pack_diff} />
        <Fold id={`pack ${path}`} title="The default pack's file" hooks={{ "data-pack-file": path }}>{() => shown}</Fold>
      </div>
    );
  };

  const body = {
    overview: summary, text: edit, pack,
    versions: (d: Versions_) => <Versions path={path} versions={d.versions} git={list?.git !== false} sha={ed.sha} as={view.versions}
      pick={(sha) => { update((e) => ({ ...e, sha })); setView((v) => ({ ...v, versions: "diff" })); }}
      show={(as) => setView((v) => ({ ...v, versions: as }))}
      putBack={(v) => (dirty ? setView((x) => ({ ...x, putBack: v })) : void putBack(v))} />,
  }[tab] as (d: unknown) => React.ReactNode;

  const kept = !h ? null : h.in_folder ? `Kept in .mandately/${path}` : h.new ? `Mandately runs without ${path} until your folder holds one`
    : `Kept in the default pack as ${path}: your folder has no copy`;
  const cap = h?.capability || "";
  return (
    <Page kicker="Settings" title={title}>
      {MANY.includes(cap) ? (
        <AppLink to={pathOf(`area:${cap}`, PATHS) || "/"} className="crumb justify-self-start text-small no-underline">
          {`← ${list?.capabilities?.[cap] || cap}`}
        </AppLink>
      ) : null}
      {h ? (
        <div className="head grid min-w-0 gap-gap">
          <p className="file m-0 text-muted [overflow-wrap:anywhere]">{kept}</p>
          <Row>
            <Badge>{h.section}</Badge>
            {!h.in_folder ? <Badge tone="warn">{h.new ? "Not set up" : "The default pack's applies"}</Badge> : null}
            {h.uncommitted ? <Badge tone="warn">Not committed</Badge> : null}
            {h.in_folder && h.in_pack ? <Badge>{h.differs ? "Differs from the default pack" : "Same as the default pack"}</Badge> : null}
            {h.docs ? <a href={h.docs} target="_blank" rel="noopener" className="text-small">Read about this file</a> : null}
          </Row>
          <FileHead h={h} opensPr={opensPr} prDone={(x) => void prDone(x)} pack={packText}
            write={() => writePack.mutate()} writing={writePack.isPending} />
        </div>
      ) : head.isError ? <Status tone="bad"><Said text={head.error.message} /></Status> : <FactsSkeleton n={2} label={false} />}
      <ReadOnlySays />
      <div className="grid min-w-0 gap-card">
        {links}
        <Part key={tab} name={tab} read={reads[tab] as ReturnType<typeof useRead<Part_>>} className="page-panel" hooks={{ "data-panel": tab }} shape={SHAPE[tab]}>{body}</Part>
      </div>
      <Dialog open={leave.status === "blocked"} onOpenChange={(o) => { if (!o) leave.reset?.(); }} title="Discard your changes?"
        ok="Discard and leave" cancel="Keep editing" tone="danger" onOk={() => leave.proceed?.()}>
        <p className="m-0">{`${title} has ${what} that you have not saved. Leaving this page discards ${n === 1 || !n ? "it" : "them"}.`}</p>
      </Dialog>
      <Dialog open={!!view.putBack} onOpenChange={(o) => { if (!o) setView((v) => ({ ...v, putBack: null })); }} title="Replace your changes?"
        ok="Replace them" cancel="Keep editing" tone="danger" onOk={() => { if (view.putBack) void putBack(view.putBack); }}>
        <p className="m-0">{`${title} has changes you have not saved. Putting this version back replaces them with its text.`}</p>
      </Dialog>
      <Dialog open={view.deleting} onOpenChange={(o) => { if (!o) setView((v) => ({ ...v, deleting: false })); }} title={`Delete .mandately/${path}?`}
        ok="Delete" cancel="Keep it" tone="danger" onOk={() => void remove()}>
        <p className="m-0">The check runs first, and nothing is committed.</p>
      </Dialog>
    </Page>
  );
}

// --- the file's head: the screens that hold its keys, and the default pack's file written into the folder ----------------
function FileHead({ h, opensPr, prDone, pack, write, writing }: { h: FileRow; opensPr: boolean;
  prDone: (r: Opened) => void; pack: () => Promise<string | null>; write: () => void; writing: boolean }) {
  const places = h.screens;
  return (
    <div className="set-fhead grid min-w-0 justify-items-start gap-gap empty:hidden" data-file-head="">
      {places.length ? (
        <p className={HINT} data-file-held={places.map((x) => x.place).join(" ")}>
          Its keys on {places.map((x, i) => <React.Fragment key={x.place}>{i ? ", " : ""}<PlaceLink place={x.place} hooks={{ "data-held": x.place }} /></React.Fragment>)}: each holds a setting of it as a field.
        </p>
      ) : null}
      {!h.in_folder && h.in_pack ? (
        <div className="set-pack grid min-w-0 justify-items-start gap-gap" data-pack-applies="">
          <p className={HINT}>Your folder has no copy, so the default pack's applies. Write its text into your folder to make it yours, then change it there.</p>
          {opensPr ? (
            <FilePr label="Write it into your folder" tone="quiet" entry={async () => ({ path: h.path, hash: null, create: await pack() })}
              what={`Add ${h.path}`} ready done={prDone} hooks={{ "data-write-pack": h.path }} />
          ) : <Button startsChange data-write-pack={h.path} busy={writing} onClick={write}>Write it into your folder</Button>}
        </div>
      ) : null}
    </div>
  );
}

// --- the form and each key's lines (settings.js FILES_FORM.keys, .unshown) -----------------------------------------------
type FormProps = { f: Form; ed: Ed; keys: ReturnType<typeof useRead<Keys>>; ops: Op[]; flushes: Set<() => void>; may: boolean;
  formChange: (fn: (m: Obj) => Obj) => void; name: string; title?: string; fresh?: boolean; onChange: (val: unknown, start: unknown) => void };

/** A file whose form runs past the bar at rest even with its keys folded (STK-4287's final sweep): its keys from this one
 *  on are its More settings, in one fold, as lifecycle.yml's are. */
const MORE_FROM: Record<string, string> = { "classes.yml": "released_with_parent" };
/** The file's schema in two: the keys before `from`, then the rest; null where the file has no such key. */
function splitAt(sch: Obj, from: string | undefined): [Obj, Obj] | null {
  const props = isObj(sch.properties) ? sch.properties : {}, names = Object.keys(props), at = from ? names.indexOf(from) : -1;
  if (at < 1) return null;
  const part = (ks: string[]) => ({ ...sch, properties: Object.fromEntries(ks.map((k) => [k, props[k]])) });
  return [part(names.slice(0, at)), part(names.slice(at))];
}
const keysOf = (o: unknown, sub: Obj) => (isObj(o) ? Object.fromEntries(Object.entries(o).filter(([k]) => k in (sub.properties as Obj))) : {});

/** What a key's change does, in one line, as the change bar words it. */
const keySaid = (k: string, p: FormProps) => editWords(p.ops.filter((o) => o.key[0] === k), p.f.schema, p.ed.orig).join(" ");

function FileForm(p: FormProps) {
  const { f, ed, keys, flushes, may, name, title, fresh, onChange, formChange } = p;
  const [holder, setHolder] = React.useState<HTMLElement | null>(null);
  const [moreHolder, setMoreHolder] = React.useState<HTMLElement | null>(null);
  const slots = [...useKeySlots(holder, keys.data), ...useKeySlots(moreHolder, keys.data)];
  const sum = <KeysSum keys={keys} />;
  const split = title ? null : splitAt(f.schema!, MORE_FROM[f.path]);
  // each part's value into the file's, the other part's keys as they are (lifecycle.tsx `MoreSettings`)
  const part = (sub: Obj) => (val: unknown, start: unknown) => formChange((m) => {
    const next = fromForm(val, sub, keysOf(ed.orig, sub), start) as Obj;
    return orderLike(ed.orig, { ...Object.fromEntries(Object.entries(m).filter(([k]) => !(k in (sub.properties as Obj)))), ...next }) as Obj;
  });
  const form = (
    <RulesForm key={`${ed.key} ${ed.gen}`} schema={split ? split[0] : f.schema!} doc={split ? keysOf(ed.model, split[0]) : ed.model}
      name={name} starts={ed.starts} fresh={fresh} flushes={flushes} disabled={!may} onChange={split ? part(split[0]) : onChange}
      onReady={setHolder} />
  );
  const more = split ? (
    <Fold id={`more ${f.path}`} title="More settings" hooks={{ "data-more-settings": f.path }}>
      {() => <RulesForm key={`${ed.key} ${ed.gen}`} schema={split[1]} doc={keysOf(ed.model, split[1])} name={`${name} more`}
        starts={ed.starts} fresh={fresh} flushes={flushes} disabled={!may} onChange={part(split[1])} onReady={setMoreHolder} />}
    </Fold>
  ) : null;
  const lines = slots.map(([k, el]) => createPortal(<KeyMeta k={k} said={keySaid(k.key, p)} />, el, k.key));
  if (title) {
    return <Card className="form-card"><h3 className="m-0 text-subheading">{title}</h3>{sum}{form}{lines}</Card>;
  }
  const left = keys.data?.keys.filter((k) => !k.shown) || [];
  return (
    <>
      {sum}
      <Card className="form-card overflow-x-auto">{form}{more}{lines}</Card>
      <div className="set-unshown grid min-w-0 gap-gap empty:hidden" data-files-unshown="">
        {left.length ? (
          <Card>
            <Label>Not on the form</Label>
            {left.map((k) => <div key={k.key} data-key={k.key} className="grid min-w-0 gap-inline"><KeyMeta k={k} said={keySaid(k.key, p)} /></div>)}
          </Card>
        ) : null}
      </div>
    </>
  );
}

/** Each key's lines go under the key's title in the form json-editor drew (`data-schemapath`): after the title of a
 *  block, before its fields; after the field of a value. */
function useKeySlots(holder: HTMLElement | null, keys?: Keys): [KeyRow, HTMLElement][] {
  const [slots, setSlots] = React.useState<[KeyRow, HTMLElement][]>([]);
  React.useEffect(() => {
    if (!holder || !keys) return;
    const made: [KeyRow, HTMLElement][] = [];
    for (const k of keys.keys.filter((x) => x.shown)) {
      const box = holder.querySelector(`[data-schemapath="root.${CSS.escape(k.key)}"]`);
      if (!box || box.querySelector(`:scope > .set-key[data-key="${CSS.escape(k.key)}"]`)) continue;
      const el = document.createElement("div");
      el.className = "set-key grid min-w-0 gap-inline mt-inline mb-gap [overflow-wrap:anywhere] in-data-[folded=true]:hidden";   // folds with its key
      el.dataset.key = k.key;
      const inner = box.querySelector(":scope > .je-indented-panel, :scope > div > .je-indented-panel, :scope > .je-object__container");
      if (inner && inner.parentElement === box) box.insertBefore(el, inner); else box.append(el);
      made.push([k, el]);
    }
    setSlots(made);                                    // eslint-disable-line react-hooks/set-state-in-effect
    return () => made.forEach(([, el]) => el.remove());
  }, [holder, keys]);
  return slots;
}

/** Above the form: how many keys only Files changes, with the rules that decide it. */
function KeysSum({ keys }: { keys: FormProps["keys"] }) {
  const d = keys.data;
  const only = d ? d.files_only.length : 0, held = d ? d.keys.filter((k) => k.held.length).length : 0;
  return (
    <div className="set-keys grid min-w-0 justify-items-start gap-gap" data-files-keys="">
      {keys.isError ? <Status tone="warn" data-files-keys-refused=""><Said text={keys.error.message} /></Status>
        : !d ? <p className={HINT}>Reading where each key is changed…</p> : (
          <>
            <p className="m-0" data-files-only-count={String(only)}>{only
              ? `${only} ${only === 1 ? "key is" : "keys are"} changed here only, each marked Files only.${held ? " The others say the screen that holds them." : ""}`
              : "Every key is held on a screen as well; this form changes them too."}</p>
            <RuleRef rule={d.rules.held} as="p" /><RuleRef rule={d.rules.files_only} as="p" /><RuleRef rule={d.rules.schema} as="p" />
          </>
        )}
    </div>
  );
}

/** One key's lines: where its value comes from, the screens that hold it or Files only with why, and its change. */
function KeyMeta({ k, said }: { k: KeyRow; said: string }) {
  const only = k.files_only, whole = only.length === 1 && only[0].key === k.key;
  return (
    <>
      <p className="from m-0 font-code text-label text-muted [overflow-wrap:anywhere]" data-key-from={k.key}>{k.line}</p>
      {k.held.length ? (
        <p className={HINT} data-key-held={k.held.map((x) => x.place).join(" ")}>
          {k.whole ? "On " : "Also on "}{k.held.map((x, i) => <React.Fragment key={x.place}>{i ? ", " : ""}<PlaceLink place={x.place} /></React.Fragment>)}.
        </p>
      ) : null}
      {whole ? <p className={HINT}><Badge data-key-only={k.key}>Files only</Badge>{` ${only[0].why}.`}</p>
        : only.map((o) => <p key={o.key} className={HINT}><Badge data-key-only={o.key}>Files only</Badge> <Said text={`\`${o.key}\`: ${o.why}.`} /></p>)}
      <p className="setting-says m-0 font-medium" data-key-diff={k.key} hidden={!said}>{said}</p>
    </>
  );
}

// --- the versions ----------------------------------------------------------------------------------------------------------
function Versions({ path, versions, git, sha, as, pick, show, putBack }: { path: string; versions: Version[]; git: boolean; sha: string | null; as: "diff" | "now";
  pick: (sha: string) => void; show: (as: "diff" | "now") => void; putBack: (v: Then) => void }) {
  const then = useQuery<Then, Error>({ queryKey: ["/api/version", { path, sha }], enabled: !!sha,
    queryFn: () => api<Then>(`/api/version?path=${encodeURIComponent(path)}&sha=${encodeURIComponent(sha || "")}`) });
  if (!git) return <p className={NOTE}>This folder is not in a git repository, so it has no versions.</p>;
  if (!versions.length) return <p className={NOTE}>No commit holds this file yet. Its versions start with its first commit.</p>;
  let detail: React.ReactNode;
  if (!sha) detail = <p className={NOTE}>Choose a version to see what it changed.</p>;
  else if (then.isError) detail = <Status tone="bad"><Said text={then.error.message} /></Status>;
  else if (!then.data) detail = <FactsSkeleton n={4} label={false} />;
  else {
    const v = then.data, lines = as === "diff" ? v.diff : v.to_now;
    detail = (
      <div className="grid min-w-0 gap-stack">
        <Row>
          <Button tone={as === "diff" ? "primary" : "quiet"} onClick={() => show("diff")}>What this version changed</Button>
          <Button tone={as === "now" ? "primary" : "quiet"} onClick={() => show("now")}>From this version to now</Button>
          <Button tone="ghost" onClick={() => putBack(v)}>Put this version back</Button>
        </Row>
        {lines.length ? <Diff lines={lines} />
          : <p className={NOTE}>{as === "diff" ? "This version changed nothing in the file." : "The file on disk is the same as this version."}</p>}
      </div>
    );
  }
  return (
    <div className="split grid min-w-0 items-start gap-card roomy:grid-cols-[minmax(0,var(--role-size-menu))_minmax(0,1fr)]">
      <ul className="versions card m-0 grid min-w-0 list-none gap-px rounded-card border border-solid border-border bg-card p-inline">
        {versions.map((v) => (
          <li key={v.sha}>
            <button type="button" aria-current={sha === v.sha ? "true" : "false"} onClick={() => pick(v.sha)}
              className={cn("version grid w-full cursor-pointer grid-cols-[auto_minmax(0,1fr)] gap-x-stack gap-y-px rounded-control border-0 bg-transparent px-gap py-inline text-left font-text text-small text-text hovered:bg-page",
                sha === v.sha && "bg-page outline-1 outline-solid outline-border")}>
              <span className="sha font-code text-code text-muted">{v.short}</span>
              <span className="s min-w-0 [overflow-wrap:anywhere]">{v.subject}</span>
              <span className="m col-start-2 text-muted">{`${when(v.at)} · ${v.author}`}</span>
            </button>
          </li>
        ))}
      </ul>
      {detail}
    </div>
  );
}
