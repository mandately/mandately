// A Flows rules page's layout (Ships, Pull requests, Incidents; STK-4287): one layout, so a page passes only its
// arrows, its stages, its sections and its words. On every tab: who may change nothing here, the page's own warning, the
// arrows (read-only: they show the path and its state, the tabs choose), and where the arrows' values come from with the
// empty company layer. Then PageTabs, one tab per stage and the page's optional last tab, each panel its stage's card
// (the kit's Detail: its head, its columns, what spans them) and what follows it. Last, "Not read yet" where the stack
// has not read. A screen draws it inside ReadScreen (`everywhere`: the rules read on mand admin too).
import type * as React from "react";
import { Detail, ValueFrom, type From } from "./advanced";
import { PageTabs } from "./page";
import { NotRead, Row, type Hooks } from "./parts";
import { PathView, type Step } from "./path";
import { ReadOnlySays } from "./people";
import { SettingCompany } from "./setting";

/** One stage's card: the Detail's head (its kind, its name, a line on what it is, the files it reads), its columns and
 *  what spans them. */
export type StageCard = { kind: string; name: string; about?: React.ReactNode; files?: readonly string[];
  cols: readonly React.ReactNode[]; wide?: React.ReactNode };
/** One tab: its words and hooks, its card, and what follows the card (or, with no card, the tab's sections). */
export type Stage = { value: string; label: string; hooks?: Hooks; card?: StageCard; more?: React.ReactNode };
/** The arrows: one path, or the main one and the states beside it (`mini`); a step never picks, so none is `on`. */
export type StagePath = { label: string; steps: readonly Omit<Step, "pick" | "on">[]; mini?: boolean };

export function Stages({ warn, paths, froms = [], label, stages, notRead }: {
  /** the page's own warning, under who may change nothing (Ships: no ship.yml) */
  warn?: React.ReactNode;
  paths: readonly StagePath[];
  /** where the arrows' values come from, said under them */
  froms?: readonly From[];
  /** the tab row's name */
  label: string;
  stages: readonly Stage[];
  /** the hooks of "Not read yet", drawn last when the stack has not read; none when it has */
  notRead?: Hooks;
}) {
  return (
    <>
      <ReadOnlySays />
      {warn}
      <div className="path-ends grid min-w-0 gap-gap">
        {paths.map((p) => <PathView key={p.label} label={p.label} steps={p.steps} mini={p.mini} />)}
      </div>
      <div className="flex flex-wrap gap-x-stack gap-y-inline" data-path-from="">
        {froms.map((f) => <ValueFrom key={`${f.file} ${f.key}`} from={f} />)}
        <SettingCompany />
      </div>
      <PageTabs label={label} tabs={stages}>
        {(tab) => {
          const s = stages.find((x) => x.value === tab);
          return s ? <>{s.card ? <Detail {...s.card} /> : null}{s.more}</> : null;
        }}
      </PageTabs>
      {notRead ? <Row className="end justify-end"><span {...notRead}><NotRead /></span></Row> : null}
    </>
  );
}
