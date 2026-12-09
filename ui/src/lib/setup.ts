// The setup check's pieces (cli/ready.py, `mand ready`) as Integrations and Settings > Setup check say them alike: a
// piece's state as its tone and word, and when and where it was last read.
import type { Rule, Tone } from "@/kit/parts";
import { ago } from "./words";

/** One piece of the setup check, as the stack reads it for Integrations and Settings > Setup check. */
export type Piece = { key: string; label: string; state: string; detail?: string; fix?: string; command?: string; at: string; where: string; rule?: Rule };

const STATE: Record<string, [Tone, string]> = { ok: ["ok", "ok"], note: ["ok", "note"], missing: ["bad", "missing"], unread: ["warn", "not read"],
  later: ["warn", "later"], skipped: ["neutral", "skipped"] };

/** A piece's state as its tone and its word; one the page does not know, in its own word. */
export const pieceState = (state: string): [Tone, string] => STATE[state] || ["neutral", state];

/** When and where a piece was read: "2 minutes ago, on your stack", "an hour ago, by mand ready on ci". */
export const readAt = (at: string, where: string) => `${ago(at)}, ${where === "stack" ? "on your stack" : `by mand ready on ${where}`}`;
