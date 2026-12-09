// Flows · Issues (STK-2976, board 26; reworked to the canvas's AppFlowsIssues, STK-3722; edited in place, STK-4066 and
// STK-4067): how a piece of work moves, by its playbook. A playbook switch beside the class switch; the playbook's
// phases as the path, the optional ones hatched, whose word ends each as people's marks; the chosen phase's last 14 days
// (/api/flows) and, in the watch week, what the rules would have decided; the rule changes forming at it; its budget,
// what ends it and whose word by class, who does the work; the request template and the loops on it; and under Advanced
// the rule tables that decide it and the lifecycle editor, read-only until Edit rules. Each value is a setting in place,
// its change a pull request. The playbook, phase and class chosen are in the address (`?playbook=&phase=&class=`).
// Today's flows.js (its new screen, not today's editor `flow:request-today`) is the spec: its words and hooks kept.
import { Held } from "@/kit/advanced";
import { Hint, Label, Skeleton } from "@/kit/parts";
import { Page } from "@/kit/page";
import { PathView } from "@/kit/path";
import { ReadOnlySays, Who } from "@/kit/people";
import { Segmented } from "@/kit/controls";
import { useKept } from "@/lib/kept";
import { useRead } from "@/lib/reads";
import { docOf, roleNamesIn, rolesIn, useRulesFile, useStateFiles } from "@/lib/rules";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import type { ScreenProps } from "@/shell/screens";
import { FlowsCtx, type Ctx, type Edit, type FlowsRead, type SelMeta } from "./ctx";
import { books, classesOf, isObj, phaseName, phasesOf, whoOf, whoPeople, whoShort, type Obj } from "./data";
import { BookCard, PhaseDetail, TemplateCard } from "./phase";

const LEAD = "How a piece of work moves, by its playbook, and how each phase performs. Rule changes form from your own answers; Mandately writes each as a pull request, and your go merges it.";
const FILES = ["playbooks.yml", "classes.yml", "people.yml", "sensitive.yml", "lifecycle.yml", "selection.yml"];

export default function Flows(_: ScreenProps) {
  const session = useSession().session;
  const team = session?.mode === "team";
  const reads = [useRulesFile(FILES[0]), useRulesFile(FILES[1]), useRulesFile(FILES[2]), useRulesFile(FILES[3]),
    useRulesFile(FILES[4]), useRulesFile(FILES[5])];
  const state = useStateFiles();
  const flows = useRead<FlowsRead>("/api/flows", {}, team);
  const [edit, setEdit] = useKept<Edit>("flows edit", { rules: false, who: null, dec: {}, lcKind: {}, lcState: {}, marks: {} });
  const [bookAt, setBook] = useSearchParam("playbook");
  const [phaseAt, setPhase] = useSearchParam("phase");
  const [klassAt, setKlass] = useSearchParam("class");
  const files = Object.fromEntries(FILES.map((f, i) => [f, reads[i].data])) as Ctx["files"];
  if (reads.some((r) => r.isPending) || state.isPending) return <Page kicker="Flows" title="Issues" lead={LEAD}><div aria-busy="true" className="grid gap-stack"><Skeleton lines={6} /></div></Page>;
  const pb = docOf(files["playbooks.yml"]), cls = docOf(files["classes.yml"]);
  const all = Object.keys(books(pb));
  if (!all.length) return <Page kicker="Flows" title="Issues" lead="Neither your rules nor the default pack have a playbooks.yml, so there is no playbook to show." />;
  const has = (b: string) => phasesOf(pb, b).some((p) => p.name === phaseAt);       // a link to a phase picks a playbook with it
  const book = bookAt && all.includes(bookAt) ? bookAt : ["change", ...all].find((b) => all.includes(b) && has(b)) || (all.includes("change") ? "change" : all[0]);
  const ks = Object.keys(classesOf(cls)), def = cls?.default as string | undefined;
  const klass = klassAt && ks.includes(klassAt) ? klassAt : def && ks.includes(def) ? def : ks[0];
  const phs = phasesOf(pb, book);
  const phase = phs.find((p) => p.name === phaseAt) || phs[0];
  const lcFile = files["lifecycle.yml"];
  const sel = files["selection.yml"];
  const stateData = state.data as unknown as { files: Parameters<typeof rolesIn>[0]; selection?: SelMeta };
  const ctx: Ctx = {
    files, pb, cls, sens: docOf(files["sensitive.yml"]),
    people: { doc: docOf(files["people.yml"]), signed: session?.rights },
    lc: { doc: docOf(lcFile), pack: isObj(lcFile?.pack_doc) ? (lcFile!.pack_doc as Obj) : null,
      categories: ((lcFile as unknown as { categories?: Ctx["lc"]["categories"] })?.categories) || {} },
    sel: docOf(sel), selPack: isObj(sel?.pack_doc) ? (sel!.pack_doc as Obj) : null,
    selMeta: stateData.selection || { tables: {}, compared: [], order_keys: {}, locked_facts: [] },
    roles: rolesIn(stateData.files), roleNames: roleNamesIn(stateData.files),
    team, flows: { data: flows.data, error: flows.isError ? flows.error.message : null, pending: flows.isPending },
    book, klass, edit, setEdit,
  };
  const evShort = (p: string) => { const ev = flows.data?.playbooks?.[book]?.[p]; return ev && ev.length ? `${ev[0][0].toLowerCase()} ${ev[0][1]}` : " "; };
  const className = (k: string) => (classesOf(cls)[k]?.name as string) || k;
  return (
    <FlowsCtx.Provider value={ctx}>
      <Page kicker="Flows" title="Issues" lead={LEAD}>
        <ReadOnlySays />
        <div className="switches flex flex-wrap items-center gap-x-card gap-y-gap">
          <div className="csw inline-flex flex-wrap items-center gap-gap"><Label as="span">Playbook</Label>
            <Segmented label="Choose a playbook" value={book} options={all.map((b) => [b, b] as const)} onPick={(v) => { setBook(v); setPhase(null); }}
              opens={(b) => (phasesOf(pb, b).some((p) => p.exit?.includes("ship")) ? "selection.yml" : undefined)} /></div>
          <div className="csw inline-flex flex-wrap items-center gap-gap"><Label as="span">Class</Label>
            <Segmented label="Choose an impact class" value={klass} options={ks.map((k) => [k, className(k)] as const)} onPick={setKlass} /></div>
          <Hint as="span" data-when="">{String(books(pb)[book]?.when || "")}</Hint>
        </div>
        <PathView label="The playbook's phases" steps={phs.map((p) => {
          const exit = p.exit || [];
          const ppl = exit.length ? whoPeople(ctx.people, whoOf(p, klass)) : [];
          return { kind: p.optional ? "Optional" : "Phase", name: phaseName(p.name), on: p === phase, opt: !!p.optional,
            sub: exit.length ? `${exit.join(", ")} · ${whoShort(ctx.people, whoOf(p, klass))}` : "ends on its result",
            people: ppl.length ? ppl.map((n) => <Who key={n} name={n} mark />) : undefined,
            ev: team ? evShort(p.name) : null, title: p.optional ? `Optional: ${p.optional}` : null, pick: () => setPhase(p.name) };
        })} />
        {phase ? <PhaseDetail ph={phase} /> : null}
        {phs.map((p) => (p === phase ? null : <Held key={p.name} open={() => setPhase(p.name)}><PhaseDetail ph={p} /></Held>))}
        <TemplateCard />
        <BookCard />
      </Page>
    </FlowsCtx.Provider>
  );
}

