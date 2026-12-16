// The page's small text helpers, as today's page wrote them: shell.js `andList`, `orList`, `pluralOf`, `clockOf`;
// admin.js `when`; integrations.js `ago` (agents.js `agAgo` the same); runner.js `rnAgo` (`agoInFull`).
export const andList = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}` : xs.join(""));
/** A name as a file or branch name takes it: "Rules for Q4!" as "rules-for-q4". */
export const slug = (s: string) => String(s || "").toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
export const orList = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} or ${xs[xs.length - 1]}` : xs.join(""));

/** "1 run", "3 runs". */
/** Words with a capital where they start a sentence. */
export const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export const pluralOf = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The time of day, "14:05"; no time, "". */
export const clockOf = (iso?: string | null) => (iso ? new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "");

/** Whether a time falls on today, by this machine's clock. */
export const isToday = (iso: string) => new Date(iso).toDateString() === new Date().toDateString();

/** A day, "26 November"; `o` changes its parts: `{ month: "short" }` "26 Nov", `{ weekday: "long" }` "Thursday 26
 *  November", `{ year: "numeric" }` "26 November 2026". */
export const dayOf = (iso: string, o: Intl.DateTimeFormatOptions = {}) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", ...o });

/** The time of day when it is today, else its day (`dayOf`, with `o`) and its time, `sep` between them: "14:05",
 *  "20 November, 00:01" (issue.js `time`), "26 Nov 14:05" with `{ month: "short" }` and " " (ships.js `at`). No
 *  time, ""; a value that is no time, as it came. */
export function clockOrDay(iso?: string | null, o: Intl.DateTimeFormatOptions = {}, sep = ", "): string {
  if (!iso) return "";
  if (isNaN(new Date(iso).getTime())) return iso;
  return isToday(iso) ? clockOf(iso) : `${dayOf(iso, o)}${sep}${clockOf(iso)}`;
}

/** A day and its time, short: "26 Nov, 14:05"; a value that is no time, as it came. */
export function whenShort(iso: string): string {
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

/** A day and its time, "26 November 2026 at 14:05"; a value that is no time, as it came. */
export function when(iso: string): string {
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso
    : d.toLocaleString("en-GB", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export const minutesSince = (iso: string) => Math.round((Date.now() - new Date(iso).getTime()) / 60000);

/** A span of minutes, short: "5 min", up to 48 hours "30 h", then "3 d". */
export const minutesShort = (min: number) => (min < 60 ? `${min} min` : min < 48 * 60 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} d`);

/** A time with its day where it is not today, short: "14:05", "26 Nov 14:05" (ships.js `at`). */
export const atShort = (iso?: string | null) => clockOrDay(iso, { month: "short" }, " ");

/** How long ago, short: "just now", "5 min ago", "2 h ago", past a day "on <when>". */
export function ago(iso: string): string {
  const min = minutesSince(iso);
  if (isNaN(min)) return iso;
  if (min < 1) return "just now";
  if (min < 60) return `${min} min ago`;
  return min < 24 * 60 ? `${Math.round(min / 60)} h ago` : `on ${when(iso)}`;
}

/** How long ago, in full words: "just now", "6 minutes ago", up to 90 minutes, then "2 hours ago". */
export function agoInFull(iso: string): string {
  const min = Math.max(0, minutesSince(iso));
  if (min < 1) return "just now";
  if (min < 90) return `${pluralOf(min, "minute", "minutes")} ago`;
  return `${pluralOf(Math.round(min / 60), "hour", "hours")} ago`;
}
