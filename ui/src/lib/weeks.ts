// The week a time falls in, Monday to Sunday by this machine's clock, as the Work pages group their history by it
// (Ships' trains, Incidents' closed ones, STK-5188): its key, the Monday's date, which a folded group is kept under, and
// its name, "30 Nov to 6 Dec" or "23 to 29 Nov", the year added for a week outside this one.
export type Week = { key: string; name: string };

const month = (d: Date) => d.toLocaleDateString("en-GB", { month: "short" });
const pad = (n: number) => String(n).padStart(2, "0");

export function weekOf(iso: string): Week {
  const d = new Date(iso);
  const monday = new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7));
  const sunday = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6);
  const year = sunday.getFullYear() === new Date().getFullYear() ? "" : ` ${sunday.getFullYear()}`;
  const from = month(monday) === month(sunday) ? `${monday.getDate()}` : `${monday.getDate()} ${month(monday)}`;
  return { key: `${monday.getFullYear()}-${pad(monday.getMonth() + 1)}-${pad(monday.getDate())}`,
    name: `${from} to ${sunday.getDate()} ${month(sunday)}${year}` };
}

/** Rows by the week of their time (`at`), the newest week first, each week's rows in the order given. */
export function byWeek<T>(rows: readonly T[], at: (row: T) => string): { week: Week; rows: T[] }[] {
  const out = new Map<string, { week: Week; rows: T[] }>();
  for (const r of rows) {
    const week = weekOf(at(r));
    if (!out.has(week.key)) out.set(week.key, { week, rows: [] });
    out.get(week.key)!.rows.push(r);
  }
  return [...out.values()].sort((a, b) => (a.week.key < b.week.key ? 1 : a.week.key > b.week.key ? -1 : 0));
}
