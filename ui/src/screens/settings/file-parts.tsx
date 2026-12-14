// What a rules file's page shows of a value with no form of its own (admin.js `value`, `fmt`): chips and tables. Its
// Markdown is the kit's Prose (kit/prose.tsx).
import * as React from "react";
import { CELL_BREAKS, Chip, Table } from "@/kit/parts";
import { isObj } from "@/lib/rules-form";

const fmt = (x: unknown) => (x === null || x === undefined ? "none" : typeof x === "object" ? JSON.stringify(x) : String(x));
const NONE = <span className="empty text-muted">none</span>;

/** A value as the page shows one no tool or form draws: a list of words as chips, a list of rows as a table (six
 *  columns at most), a mapping as a table of its keys, else its words. */
export function Value({ v }: { v: unknown }): React.ReactElement {
  if (v === null || v === undefined) return NONE;
  if (Array.isArray(v)) {
    if (!v.length) return NONE;
    if (v.every((x) => x === null || typeof x !== "object")) {
      return <div className="chips flex min-w-0 flex-wrap gap-inline">{v.map((x, i) => <Chip key={i}>{fmt(x)}</Chip>)}</div>;
    }
    if (v.every(isObj)) {
      const cols = [...new Set(v.flatMap((x) => Object.keys(x)))];
      if (cols.length <= 6) {
        return (
          <Table head={cols}>
            {v.map((x, i) => <tr key={i}>{cols.map((c) => <td key={c}>{c in x ? <Value v={x[c]} /> : ""}</td>)}</tr>)}
          </Table>
        );
      }
    }
    return <div className="grid min-w-0 gap-stack">{v.map((x, i) => <Value key={i} v={x} />)}</div>;
  }
  if (typeof v === "object") {
    const keys = Object.keys(v as object);
    if (!keys.length) return NONE;
    return (
      <Table head={[]}>
        {keys.map((k) => <tr key={k}><td className="key font-code text-code text-muted">{k}</td><td className={CELL_BREAKS}><Value v={(v as Record<string, unknown>)[k]} /></td></tr>)}
      </Table>
    );
  }
  return <span className={typeof v === "string" ? undefined : "mono font-code text-code"}>{String(v)}</span>;
}

// --- Markdown -------------------------------------------------------------------------------------------------------
