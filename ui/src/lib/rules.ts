// The rules files as a screen reads them (today's studio.js `need`, `M`, `people`, `holders`, `RIGHTS`, `roleRows`):
// a file's parsed doc from GET /api/file (the folder's, else the default pack's), who holds a right as people.yml
// writes it, and the roles the register holds. On the stack /api/session's `rights` names the people as a sign-in
// gave them; these are for a laptop with no stack, and for what the file itself says.
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { isObj, type Obj } from "./obj";

export type RulesFile = { path: string; hash: string | null; in_folder: boolean; title?: string;
  summary?: { doc?: unknown; front?: unknown; body?: string }; pack_doc?: unknown };
export type StateFile = { path: string; title?: string; capability?: string | null; in_folder?: boolean; front?: Record<string, unknown> | null };

/** One rules file as /api/file gives it; a file in neither the folder nor the pack is null. */
export function useRulesFile(path: string, enabled = true) {
  return useQuery<RulesFile | null, Error>({
    queryKey: ["/api/file", { path }],
    queryFn: () => api<RulesFile>(`/api/file?path=${encodeURIComponent(path)}`).catch(() => null),
    enabled,
  });
}

/** A file's parsed doc (a markdown file's front matter), or null while unread or where there is none. */
export function docOf(f: RulesFile | null | undefined): Obj | null {
  if (!f) return null;
  const d = f.path.endsWith(".md") ? f.summary?.front : f.summary?.doc;
  return isObj(d) ? d : {};
}

/** The rights every team has and each of people.yml's roles, in order. */
export const rightsIn = (people: Obj | null): string[] =>
  [...new Set(["release", "go", "ship", ...Object.keys(isObj(people?.roles) ? (people!.roles as Obj) : {})])];

/** Who holds a right as people.yml writes it: the owner every right of release, go and ship, and each role's people. */
export function holdersIn(people: Obj | null, right: string): string[] {
  const owner = (Array.isArray(people?.owner) ? people!.owner : []) as string[];
  if (right === "owner") return [...owner];
  const roles = isObj(people?.roles) ? (people!.roles as Obj) : {};
  return [...new Set([...(["release", "go", "ship"].includes(right) ? owner : []), ...((roles[right] as string[]) || [])])];
}

/** The page's state (/api/state, read by the shell): its rules files with their capability and title. */
export function useStateFiles() {
  return useQuery<{ files: StateFile[] }, Error>({ queryKey: ["/api/state"], queryFn: () => api<{ files: StateFile[] }>("/api/state") });
}

/** The roles the register holds, by their titles (today's `roleNames`). */
export const roleNamesIn = (files: StateFile[] | undefined): string[] =>
  (files || []).filter((f) => f.capability === "roles").map((f) => f.title || f.path);

/** A role of the register as /api/state lists it (studio.js `roleRows("roles")`): its file, its title and its front
 *  matter (what it does, what it may, its identity, model, capacity and zone). */
export type RoleRow = { path: string; title: string; front: Record<string, unknown> };
export const rolesIn = (files: (StateFile & { front?: Record<string, unknown> | null })[] | undefined): RoleRow[] =>
  (files || []).filter((f) => f.capability === "roles").map((f) => ({ path: f.path, title: f.title || f.path, front: f.front || {} }));
/** The roles whose `may` holds a verb (studio.js `mayRoles`). */
export const mayRoles = (roles: RoleRow[], verb: string) =>
  roles.filter((r) => (Array.isArray(r.front.may) ? (r.front.may as string[]) : []).includes(verb));
