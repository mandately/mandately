// Each view's address (/api/session `paths`, cli/page.py `paths`): a view id as today's page names it
// (`issue:page:WX-3`) to its path (`/issues/WX-3`) and back, and the old addresses (`#view=`, `#file=`, `#list=`)
// to the new. A part in angle brackets stands for the same value in both; `file` and `path` take the rest, slashes too.
const PARAM = /<([a-z]+)>/g;
/** The parts that take the rest of an address, slashes and all (`roles/reviewers/x.md`). */
export const REST = new Set(["file", "path"]);

function pattern(path: string): RegExp {
  let out = "", at = 0;
  for (const m of path.matchAll(PARAM)) {
    out += path.slice(at, m.index).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + (REST.has(m[1]) ? `(?<${m[1]}>.+)` : `(?<${m[1]}>[^/]+)`);
    at = (m.index ?? 0) + m[0].length;
  }
  return new RegExp(`^${out}${path.slice(at).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`);
}

function ordered(paths: Record<string, string>): [string, string][] {
  const fixed = (p: string) => p.split("<")[0].length;
  return Object.entries(paths).sort(([, a], [, b]) => Number(a.includes("<")) - Number(b.includes("<")) || fixed(b) - fixed(a));
}

/** The view shown at an address, or null (cli/page.py `view_at`). */
export function viewAt(pathname: string, paths: Record<string, string>): string | null {
  for (const [view, path] of ordered(paths)) {
    const m = pattern(path).exec(pathname);
    if (m) return view.replace(PARAM, (_, k: string) => decodeURIComponent(m.groups?.[k] ?? ""));
  }
  return null;
}

/** A view's address, or null for a view with none (the editors of today's page, which have none since d65db2f9). */
export function pathOf(view: string, paths: Record<string, string>): string | null {
  if (paths[view]) return paths[view];
  for (const [v, path] of ordered(paths)) {
    if (!v.includes("<")) continue;
    const m = pattern(v).exec(view);
    if (m) return path.replace(PARAM, (_, k: string) => (REST.has(k) ? m.groups?.[k] ?? "" : encodeURIComponent(m.groups?.[k] ?? "")));
  }
  return null;
}

/** An old address's fragment (`#view=area%3Ainbox`, `#token=T&file=lifecycle.yml`, `#list=roles`) as the new path, or
 *  null when it names none. The local token is not a place: it stays in the fragment (`keepToken`). */
export function oldAddress(hash: string, paths: Record<string, string>): string | null {
  const p = new URLSearchParams(hash.replace(/^#/, ""));
  const list = p.get("list");
  if (list === "roles" || list === "agents") return pathOf(list === "roles" ? "area:roles" : "area:agents", paths);
  const file = p.get("file");
  if (file) return pathOf(`file:${file}`, paths);
  const view = p.get("view");
  return view ? pathOf(view, paths) : null;
}

/** The fragment the address keeps on every move: mand admin's own token, nothing else. */
export const tokenHash = (own: string) => (own ? `token=${own}` : "");
