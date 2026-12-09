// What every part of Flows · Issues reads: the rules files (playbooks, classes, people, sensitive, lifecycle and
// selection), the state's roles and selection tables, the 14 days, the chosen playbook, phase and class, and what is
// open for a change (Edit rules, Change whose word, a table chosen). And one value as a setting in place (flows.js
// `flSet`, `flOps`): a key under a block the file lacks writes the block holding it.
import * as React from "react";
import { Setting, type Op, type SettingProps, type Where } from "@/kit/setting";
import type { RoleRow, RulesFile } from "@/lib/rules";
import { isObj, type Lifecycle, type Obj, type People } from "./data";

export type FlowsRead = { reading?: boolean; as_of?: string; untyped?: number; playbooks?: Record<string, Record<string, [string, string][]>>;
  weeks?: [string, string][]; by_week?: Record<string, Record<string, number[]>>; watching?: string | null;
  would?: Record<string, Record<string, { judged: number; alone: number; asked: number; same: number; rules: string[] }>>;
  recorded?: Record<string, Record<string, boolean>>; states?: Record<string, Record<string, number>> };
export type SelMeta = { tables: Record<string, unknown>; compared: string[]; order_keys: Record<string, string[]>; locked_facts: string[] };
export type Edit = { rules: boolean; who: string | null; dec: Record<string, string>; lcKind: Record<string, string>;
  lcState: Record<string, string>; marks: Record<string, string[]> };

export type Ctx = {
  files: Record<string, RulesFile | null | undefined>;
  pb: Obj | null; cls: Obj | null; people: People; sens: Obj | null; lc: Lifecycle & { categories: Record<string, Record<string, Cat>> };
  sel: Obj | null; selPack: Obj | null; selMeta: SelMeta; roles: RoleRow[]; roleNames: string[];
  team: boolean; flows: { data?: FlowsRead; error?: string | null; pending: boolean };
  book: string; klass: string;
  edit: Edit; setEdit: (f: (e: Edit) => Edit) => void;
};
export type Cat = { category: string; set: boolean; from: { layer: string; file: string; key: string } };

export const FlowsCtx = React.createContext<Ctx | null>(null);
export const useCtx = () => React.useContext(FlowsCtx)!;

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v ?? null));
function withAt(doc: Obj, path: string[], v: unknown): Obj {
  let node = doc;
  for (const k of path.slice(0, -1)) { if (!isObj(node[k])) node[k] = {}; node = node[k] as Obj; }
  if (v === null || v === undefined) delete node[path[path.length - 1]]; else node[path[path.length - 1]] = v;
  return doc;
}
/** Where the team's file lacks a block the key sits in, the change writes the block holding it; a lifecycle.yml block
 *  the team's file leaves out is read whole from the default pack, so it is written whole, with the change. */
export function opsFor(ctx: Ctx, file: string, key: string[]): ((v: unknown) => Op[]) | null {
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
