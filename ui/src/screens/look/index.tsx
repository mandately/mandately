// A look's page (STK-4844, cli/look.py over core.look_kit): the kit a person answering an agent's `test` ask sees, the
// same a deputy reads through `mand look`. What is asked and its replies, each a word kept as you (kit/word.tsx), a reply
// that ends in what you fill in with its field; the consent's `visual` reference; then each frame beside its frame
// before (kit/frames.tsx), the base commit's from the box or what the last look saw, with what the box measured on it
// and, where the look says nothing should change, its comparison pixel by pixel with the look's result in one line. The
// frames come one at a time (GET /api/look-frame), read from your board as you, and the comparison when asked (GET
// /api/look-compare), every frame at once for a look that says nothing should change. The view is `look:page:<key>`, at
// `/looks/<key>`, under the Inbox, which opens it from the look's row.
//
// Hooks kept: `[data-look-page=<key>]` holds the read, `[data-look-ask]`, `[data-look-same]`, `[data-look-reference]`,
// `[data-look-from]`, `[data-look-before]`, `[data-look-unread]`, `[data-look-result]` (a `same` look's one line), each
// `[data-frame=<name>]` (kit/frames.tsx) with its `[data-measure-line]` and `[data-compared]`, `[data-fill=<word>]`.
import * as React from "react";
import { FramePair } from "@/kit/frames";
import { Button, Input } from "@/kit/controls";
import { LinkButton } from "@/kit/link";
import { ReadScreen, type Kept } from "@/kit/page";
import { Badge, Banner, Hint, IssueRef, Row, RuleRef, Said, TitledCard, type Rule } from "@/kit/parts";
import { Word } from "@/kit/word";
import { useRead } from "@/lib/reads";
import { useSearchParam } from "@/lib/search";
import { clockOf } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Frame = { name: string; missing: boolean; before: string | null; route?: string | null; width?: number | null;
  overflow?: boolean | null; error?: string | null; says: string[] };
type Reply = { word: string; label: string; issue: string; text: string; fill: string | null; does: string; primary: boolean };
type LookRead = Kept & {
  ask: null | { id: string; issue: string; on: string; what: string; since: string; open: boolean; state: string; same: boolean;
    replies: string[]; asked_by?: string | null; word?: string | null; by?: string | null; heads: string[] };
  reference: { text: string; url: string | null } | null;
  frames: Frame[]; from: { issue: string; at: string } | null; unread: string | null;
  before: { source: "base" | "look" | null; sha?: string | null; word?: string | null; by?: string | null; why?: string | null } | null;
  words: Reply[]; right: string; looks: { id: string; since: string; open: boolean; word?: string | null }[];
  rules: Record<"look" | "same" | "before" | "measures", Rule>;
};
type Shown = { name: string; src: string };
type Compared = { says: string; same?: boolean; error?: string };
type ComparedAll = { frames: Record<string, Compared>; result: { same: number; changed: number; not: number; says: string } };

export default function LookScreen({ view }: ScreenProps) {
  const key = view.startsWith("look:page:") ? view.slice("look:page:".length).trim().toUpperCase() : "";
  const [ask] = useSearchParam("ask");
  if (!key) return null;
  return (
    <ReadScreen<LookRead> route="/api/look" query={{ key, ...(ask ? { ask } : {}) }} keep kicker="Inbox · Look"
      title={`The look on ${key}`} hook="look-page" hookValue={key} errorHook="look-error" again="look-read"
      lead="Each frame beside its frame before, what the box measured on it, and the reference the work was agreed against."
      isEmpty={(d) => !d.ask} empty={<Said text={`No look was asked on ${key}. A look is an agent's \`test\` ask, and its kit opens here from its row in the Inbox.`} />}>
      {(d) => <Body d={d as Asked} k={key} />}
    </ReadScreen>
  );
}

type Asked = LookRead & { ask: NonNullable<LookRead["ask"]> };

function Body({ d, k }: { d: Asked; k: string }) {
  const a = d.ask;
  // Where the look says nothing should change, every frame is compared at once, with the look's result in one line.
  const all = useRead<ComparedAll & Kept>("/api/look-compare", { key: k, ask: a.id }, a.same && !d.unread && d.frames.length > 0);
  return (
    <>
      <TitledCard title="What is asked" data-look-ask={a.id}>
        <p className="m-0"><Said text={a.what} /></p>
        <Row>
          {a.same ? <Badge data-look-same="">Nothing should change</Badge> : null}
          <Hint as="span">Asked {clockOf(a.since)} on <IssueRef issue={a.on} />{a.asked_by ? ` by ${a.asked_by}` : ""}.</Hint>
          <RuleRef rule={d.rules.look} />
        </Row>
        {a.open ? <Replies d={d} /> : (
          <Hint data-look-answered="">{a.word ? <>Answered <Said text={`\`${a.word}\``} /> by {a.by}.</> : `Closed as ${a.state}.`}</Hint>
        )}
      </TitledCard>
      <TitledCard title="The reference" data-look-reference="">
        {d.reference?.url ? <Row><LinkButton href={d.reference.url}>Open the reference</LinkButton><Hint as="span"><Said text={d.reference.text} /></Hint></Row>
          : d.reference ? <p className="m-0"><Said text={d.reference.text} /></p>
            : <Hint><Said text="The consent names no `visual` line, so this look has no reference beside its frames." /></Hint>}
      </TitledCard>
      {d.unread ? <Banner title="No frames to show" data-look-unread=""><Said text={d.unread} /></Banner> : (
        <section className="grid min-w-0 gap-card" aria-label="The frames">
          <Row>
            <Hint as="span" data-look-from="">{d.frames.length === 1 ? "1 frame" : `${d.frames.length} frames`}, posted on <IssueRef issue={d.from!.issue} /> at {clockOf(d.from!.at)}.</Hint>
            <Hint as="span" data-look-before={d.before?.source || "none"}><BeforeSays d={d} /></Hint>
            <RuleRef rule={d.rules.before} />
          </Row>
          {a.same ? (
            <Hint data-look-result={all.data ? (all.data.result.changed || all.data.result.not ? "not-same" : "same") : "reading"}>
              {all.isPending ? "Comparing every frame pixel by pixel…" : all.error ? all.error.message : all.data?.result.says}
            </Hint>
          ) : null}
          {d.frames.map((f) => <FrameRow key={f.name} f={f} d={d} k={k}
            all={a.same ? { pending: all.isPending, error: all.error?.message, got: all.data?.frames[f.name] } : null} />)}
        </section>
      )}
      {d.looks.length > 1 ? (
        <Hint data-look-others="">This issue had {d.looks.length} looks. The page shows the open one, else the latest.</Hint>
      ) : null}
    </>
  );
}

function BeforeSays({ d }: { d: Asked }) {
  const b = d.before;
  if (b?.source === "base") return <>Frames before: the base commit {String(b.sha || "").slice(0, 12)}, framed by the box check.</>;
  if (b?.source === "look" && b.why) return <>Frames before: none, as {b.why}.</>;
  if (b?.source === "look") return <>Frames before: the frames the last look saw, answered <Said text={`\`${b.word}\``} /> by {b.by}.</>;
  return <>Frames before: none, as {b?.why}.</>;
}

type AllOf = { pending: boolean; error?: string; got?: Compared } | null;

// One frame beside its frame before, each read when it is drawn; what the box measured on it; and its comparison pixel
// by pixel: where the look says nothing should change, from the look's one read of them all (`all`), a frame with no
// frame before included; else on Compare.
function FrameRow({ f, d, k, all }: { f: Frame; d: Asked; k: string; all: AllOf }) {
  const q = { key: k, ask: d.ask.id, name: f.name };
  const now = useRead<Shown & Kept>("/api/look-frame", q, !f.missing, true);         // another ask's frame: the last kept
  const before = useRead<Shown & Kept>("/api/look-frame", { ...q, before: "1" }, Boolean(f.before), true);
  const [asked, setAsked] = React.useState(false);
  const one = useRead<Compared & Kept>("/api/look-compare", q, !all && asked && Boolean(f.before));
  const compared: { isPending: boolean; error: { message: string } | null; data?: Compared } = all
    ? { isPending: all.pending, error: all.error ? { message: all.error } : null, data: all.got }
    : { isPending: one.isPending, error: one.error, data: one.data };
  const title = f.route ? `${f.route} at ${f.width} px` : f.name;
  const pic = (r: typeof now, caption: string, gone: boolean) => ({ caption, loading: !gone && r.isPending,
    src: r.data?.src, missing: gone ? "Your board did not give this frame." : r.error?.message || null });
  return (
    <FramePair name={f.name} title={title} now={pic(now, "Now", f.missing)}
      before={f.before ? pic(before, "Before", false) : null} none="No frame before to set beside it.">
      {f.error || f.overflow ? <Hint data-measure-line="check">The box check: {f.error || "the page is wider than the screen"}.</Hint> : null}
      {f.says.map((s) => <Hint key={s} data-measure-line=""><Said text={s} /></Hint>)}
      {all || (f.before && asked) ? (
        <Hint data-compared={compared.data ? (compared.data.same ? "same" : compared.data.error ? "not" : "changed") : "reading"}>
          {compared.isPending ? "Comparing pixel by pixel…" : compared.error ? compared.error.message : compared.data?.says}
        </Hint>
      ) : f.before ? <Row><Button data-compare={f.name} onClick={() => setAsked(true)}>Compare pixel by pixel</Button></Row> : null}
    </FramePair>
  );
}

// The look's replies, the recommended first: each a word kept as you; one that ends in what you fill in (`changes:
// <what to fix>`) says your words after it, and waits for them.
function Replies({ d }: { d: Asked }) {
  return (
    <Row className="items-start">
      {d.words.map((w) => w.fill ? <Filled key={w.word} w={w} right={d.right} /> : (
        <Word key={w.word} word={w.text} label={w.label} target={w.issue} does={w.does} issue={w.issue} text={w.text}
          primary={w.primary} right={d.right} keep={`look ${d.ask.id}`} />
      ))}
    </Row>
  );
}

function Filled({ w, right }: { w: Reply; right: string }) {
  const [said, setSaid] = React.useState("");
  const text = `${w.text} ${said.trim()}`;
  return (
    <div className="grid min-w-0 gap-inline" data-fill={w.word}>
      <Input aria-label={`${w.label}: ${w.fill}`} placeholder={w.fill?.replace(/^<|>$/g, "")} value={said}
        onChange={(e) => setSaid(e.target.value)} />
      {said.trim() ? <Word word={w.word} label={w.label} target={w.issue} does={`${w.does} You say: ${text}`} issue={w.issue}
        text={text} primary={w.primary} right={right} /> : <Button disabled>{w.label}</Button>}
    </div>
  );
}
