// Every call the app makes to its server (cli/admin.py), as admin.js `api` made them: the token on every call, JSON
// both ways, the server's own words when it refuses, and a 401 that says the session ended handed to the one place
// that shows the sign-in (session.ts), whichever call met it.
import { callToken, sessionStore } from "./session";

class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly data: Record<string, unknown> = {}) { super(message); }
}
/** The session ended under this call: the sign-in is showing; the caller draws nothing more. */
export class SignedOut extends ApiError {}

function lostWords(): string {
  const s = sessionStore.get().session;
  return s?.mode === "team" && !s.laptop ? "The page lost Mandately's stack. Reload it in a minute."
    : "The page lost mand admin. Start it again in your terminal, then open the address it prints.";
}

// Every call in flight, a screen's read, the header's or a word's, stopped at once by a sign-out (`stopCalls`, Who.tsx),
// so none reaches the stack with the token the sign-out ends.
let calls = new AbortController();
export function stopCalls(): void {
  calls.abort();
  calls = new AbortController();
}

// The calls not answered yet: Go to (reveal.ts) says a setting is not on the page only once none is out, as a part that
// draws nothing while its read is out (no skeleton) draws the setting after it.
export let out = 0;

// How long a call may take before the page says it lost the stack, as for a call that fails (STK-4453): a call on a
// connection that died with no close (a laptop asleep, a tunnel dropped) never answers. The setup check (POST
// /api/ready) runs a Claude turn of up to 2 minutes (cli/ready.py `TURN_WAIT`), so it has longer.
const LIMIT = 30_000, LONGER: Record<string, number> = { "/api/ready": 300_000 };

// One call: the token on it, JSON in, and its refusal in the stack's own words; a 401 that says the session ended
// hands over to the sign-in (session.ts) whichever call met it. Its answer is read by `read` (`api`, `apiFile`) within
// its limit, on the page's own timer (so a test's clock moves it). A call stopped (`signal`, or a sign-out) stops as
// stopped, never as a lost stack; one past its limit is a lost stack.
async function send<T>(path: string, body: unknown, signal: AbortSignal | undefined, read: (r: Response) => Promise<T>): Promise<T> {
  const timed = new AbortController(), timer = setTimeout(() => timed.abort(), LONGER[path] ?? LIMIT);
  out++;
  const all = [timed.signal, calls.signal, ...(signal ? [signal] : [])];
  const stop = typeof AbortSignal.any === "function" ? AbortSignal.any(all) : signal || timed.signal;
  const headers: Record<string, string> = { "X-Mand-Token": callToken() };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  try {
    const r = await fetch(path, { method: body === undefined ? "GET" : "POST", headers, credentials: "same-origin",
      body: JSON.stringify(body), signal: stop });       // undefined for none, as JSON.stringify gives it
    const data = r.ok ? await read(r) : await r.json().catch(() => ({})) as Record<string, unknown>;
    if (timed.signal.aborted) throw new Error();         // its answer cut at the limit (`api` reads that as {})
    if (r.ok) return data as T;
    const said = data as Record<string, unknown>;
    if (r.status === 401 && said.signed_in === false) throw new SignedOut(sessionStore.ended(said), 401, said);
    throw new ApiError(String(said.error || `Mandately answered ${r.status}.`), r.status, said);
  } catch (e) {
    if (e instanceof ApiError || (stop.aborted && !timed.signal.aborted)) throw e;
    throw new ApiError(lostWords(), 0);
  } finally {
    clearTimeout(timer);
    out--;
  }
}

export async function api<T = Record<string, unknown>>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  return send(path, body, signal, async (r) => await r.json().catch(() => ({})) as T);
}

/** `blob` saved as a file named `name`, as a download the browser saves (the signed record, an issue's trail). */
export function saveFile(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name, hidden: true });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

/** A call that answers a file (the signed record's zip, POST /api/record): its bytes and the name it gives them. */
export async function apiFile(path: string, body?: unknown): Promise<{ blob: Blob; name: string | null }> {
  return send(path, body, undefined, async (r) => ({ blob: await r.blob(),
    name: (/filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "") || [])[1] || null }));
}
