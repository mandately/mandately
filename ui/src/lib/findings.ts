// A finding the watch keeps on the ledger (core.health `keep`), as Overview's system-health line and a finding's page
// (screens/finding/) say it: its state in words and its tone, its subject without the ledger's prefix, its page's
// address and a time to heal in minutes.
import type { Tone } from "@/kit/parts";

export type Finding = { key: string; kind: string; subject: string; state: string; since: string; attempts: number; spell: number };

/** Each state of core.health STATES: its words and its tone. `escalated` is a finding that went on to a role or a person. */
export const STATES: Record<string, [string, Tone]> = { open: ["Open", "warn"], healing: ["Healing", "neutral"],
  verifying: ["Checking", "neutral"], escalated: ["Went on", "bad"], resolved: ["Cleared", "ok"] };

/** A finding's subject as a person reads it: `board:WX-3` is WX-3, `git:org/repo#12` is org/repo#12; none for the kind. */
export const subjectOf = (subject: string) => subject.replace(/^(board|git|found|agent):/, "");

/** The finding's page, under Overview. */
export const findingPath = (key: string) => `/findings/${encodeURIComponent(key)}`;

/** Minutes as a tile says them: "25 min", "3.5 h" past two hours. */
export const minutes = (m: number) => (m < 120 ? `${Math.round(m)} min` : `${Math.round(m / 6) / 10} h`);
