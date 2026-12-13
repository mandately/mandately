// What every part of Flows · Issues reads: the rules files the header and the path draw from (playbooks, classes,
// people), the 14 days, the chosen playbook, phase and class, and what is open for a change (Edit rules, Change whose
// word, a table chosen); the files only a phase's parts read (lifecycle, selection, sensitive) are read where one is
// drawn (`More`), and the state's roles and selection tables likewise (`useRoles`). And one value as a setting in place
// (flows.js `flSet`, `flOps`): a key under a block the file lacks writes the block holding it.
import * as React from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { useLate } from "@/kit/section";
import { Setting, type Op, type SettingProps, type Where } from "@/kit/setting";
import { cn } from "@/lib/cn";
import { docOf, roleNamesIn, rolesIn, useRulesFile, useStateFiles, type RulesFile, type StateFile } from "@/lib/rules";
import { isObj, type Lifecycle, type Obj, type People } from "./data";

export type FlowsRead = { reading?: boolean; as_of?: string; untyped?: number; playbooks?: Record<string, Record<string, [string, string][]>>;
  weeks?: [string, string][]; by_week?: Record<string, Record<string, number[]>>; watching?: string | null;
  would?: Record<string, Record<string, { judged: number; alone: number; asked: number; same: number; rules: string[] }>>;
  recorded?: Record<string, Record<string, boolean>>; states?: Record<string, Record<string, number>> };
type SelMeta = { tables: Record<string, unknown>; compared: string[]; order_keys: Record<string, string[]>; locked_facts: string[] };
export type Edit = { rules: boolean; who: string | null; dec: Record<string, string>; lcKind: Record<string, string>;
  lcState: Record<string, string>; marks: Record<string, string[]> };

export type Ctx = {
  files: Record<string, RulesFile | null | undefined>;
  pb: Obj | null; cls: Obj | null; people: People;
  // lifecycle.yml, selection.yml and sensitive.yml, under `More` alone
  sens?: Obj | null; lc?: Lifecycle & { categories: Record<string, Record<string, Cat>> }; sel?: Obj | null; selPack?: Obj | null;
  team: boolean; flows: UseQueryResult<FlowsRead, Error>;
  book: string; klass: string;
  edit: Edit; setEdit: (f: (e: Edit) => Edit) => void;
};
export type Cat = { category: string; set: boolean; from: { layer: string; file: string; key: string } };

export const FlowsCtx = React.createContext<Ctx | null>(null);
export const useCtx = () => React.useContext(FlowsCtx)!;

/** The register's roles and the selection tables' metadata (/api/state), read where a part draws them. */
export function useRoles() {
  const d = useStateFiles().data as { files: StateFile[]; selection?: SelMeta } | undefined;
  return { roles: rolesIn(d?.files), roleNames: roleNamesIn(d?.files), selMeta: d?.selection };
}

const MORE = ["lifecycle.yml", "selection.yml", "sensitive.yml"];
const packOf = (f?: RulesFile | null) => (isObj(f?.pack_doc) ? (f!.pack_doc as Obj) : null);
/** A part that reads lifecycle.yml, selection.yml and sensitive.yml (an open phase's loops and Advanced, the request
 *  template): its shape while they are read, then the part with them in the context. */
export function More({ shape, children }: { shape: React.ReactNode; children: () => React.ReactNode }) {
  const ctx = useCtx(), reads = [useRulesFile(MORE[0]), useRulesFile(MORE[1]), useRulesFile(MORE[2])], [lc, sel, sens] = reads.map((r) => r.data);
  const busy = reads.some((r) => r.isPending), late = useLate(busy);
  if (busy) return <div aria-busy="true" data-skeleton="" className={cn("grid min-w-0 gap-stack", !late && "invisible")}>{shape}</div>;
  return (
    <FlowsCtx.Provider value={{ ...ctx, files: { ...ctx.files, ...Object.fromEntries(MORE.map((f, i) => [f, reads[i].data])) }, sens: docOf(sens),
      lc: { doc: docOf(lc), pack: packOf(lc), categories: (lc as { categories?: Record<string, Record<string, Cat>> } | null | undefined)?.categories || {} },
      sel: docOf(sel), selPack: packOf(sel) }}>{children()}</FlowsCtx.Provider>
  );
}

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v ?? null));
function withAt(doc: Obj, path: string[], v: unknown): Obj {
  let node = doc;
  for (const k of path.slice(0, -1)) { if (!isObj(node[k])) node[k] = {}; node = node[k] as Obj; }
  if (v === null || v === undefined) delete node[path[path.length - 1]]; else node[path[path.length - 1]] = v;
  return doc;
}
/** Where the team's file lacks a block the key sits in, the change writes the block holding it; a lifecycle.yml block
 *  the team's file leaves out is read whole from the default pack, so it is written whole, with the change. */
function opsFor(ctx: Ctx, file: string, key: string[]): ((v: unknown) => Op[]) | null {
  const f = ctx.files[file];
  if (!f || !f.in_folder) return null;
  let node: unknown = file.endsWith(".md") ? f.summary?.front : f.summary?.doc;
  const pack = isObj(f.pack_doc) ? (f.pack_doc as Obj) : {};
  for (let i = 0; i < key.length - 1; i++) {
    const k = key[i];
    const next = Array.isArray(node) && /^\d+$/.test(k) ? node[Number(k)] : isObj(node) ? node[k] : undefined;
    if (next !== undefined && next !== null) { node = next; continue; }
    if (!isObj(node)) return null;
    const from = file === "lifecycle.yml" && i === 0 && isObj(pack[k]) ? (pack[k] as Obj) : {};
    return (v) => [{ op: "put", key: key.slice(0, i + 1), value: withAt(clone(from), key.slice(i + 1), v) }];
  }
  return null;
}

/** One setting of this screen: `pick` the values whose word, a state or a holder may take; `chips` a list where one
 *  value or a list is written. Why a person with no right changes nothing is said once, at the top (`whySaid`). */
export function FlSet({ file, at, where, error, ...opts }: { file: string; at: string[]; where?: Where | null; error?: string | null }
  & Omit<SettingProps, "file" | "at" | "where" | "error">) {
  const ctx = useCtx();
  const ops = opsFor(ctx, file, at);
  return <Setting file={file} at={at} where={where} error={error} ops={ops} whySaid {...opts} />;
}
