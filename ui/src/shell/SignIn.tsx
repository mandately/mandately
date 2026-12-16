// The stack's sign-in: one panel in the middle of the page (admin.js `signInPage`, STK-3177), its words and hooks kept.
// Each scenario the stack answers says its own line (a refused sign-in's `SignInRefused.scenario`, or signed out);
// down, signed out and too many are no mistake of the person's, so they read as a warning, the rest as an error. The
// address stays: the screen asked for opens after.
import * as React from "react";
import { Button } from "@/kit/controls";
import { FIELD } from "@/kit/controls";
import { OutLink } from "@/kit/link";
import { cn } from "@/lib/cn";
import { sessionStore, type Session } from "@/lib/session";

const CALM = ["down", "signed_out", "too_many"];

export function SignIn({ session, error, scenario }: { session: Session; error?: string; scenario?: string }) {
  const [said, setSaid] = React.useState<{ text: string; kind: string }>({ text: error || "", kind: scenario || "" });
  const [busy, setBusy] = React.useState(false);
  const input = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => { input.current?.focus(); }, []);
  const where = session.multica ? `your team's Multica at ${session.multica}` : "your team's Multica";
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setSaid({ text: "Asking Multica who you are…", kind: "asking" });
    let r: Response | null = null, data: Record<string, unknown>;
    try {
      r = await fetch("/api/sign-in", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Mand-Token": sessionStore.get().own },
        body: JSON.stringify({ token: input.current?.value || "" }) });
      data = await r.json().catch(() => ({}));
    } catch {
      data = { error: "The page lost Mandately's stack. Reload it in a minute.", scenario: "down" };
    }
    setBusy(false);
    if (!r || !r.ok) {
      setSaid({ text: String(data.error || "Multica did not accept that token."), kind: String(data.scenario || "wrong_token") });
      input.current?.focus();
      return;
    }
    if (input.current) input.current.value = "";
    sessionStore.signedIn(data as Session);
  };
  const tone = !said.text || said.kind === "asking" ? "" : CALM.includes(said.kind) ? "warn" : "bad";
  return (
    <form className="signin mx-auto mt-card-wide grid w-full max-w-panel gap-card rounded-card border border-solid border-border bg-card p-card-wide"
      data-sign-in="" onSubmit={submit}>
      <div className="head grid gap-gap">
        <h1 className="m-0 text-heading" tabIndex={-1} data-page-heading="">Sign in to Mandately</h1>
        <p className="note m-0 text-muted">Your team's rules, asks and record, for the workspace {session.workspace}. Multica says who you are; people.yml gives your rights.</p>
      </div>
      <label className="field grid gap-inline" htmlFor="mand-token">
        <span className="text-small font-medium">Your Multica token</span>
        <input ref={input} type="password" id="mand-token" autoComplete="off" spellCheck={false} required
          aria-describedby="mand-token-help" className={cn(FIELD, "font-code")} />
      </label>
      <div className="hint grid gap-inline text-small text-muted" id="mand-token-help">
        <p className="m-0">A personal access token, made in your Multica settings under API Tokens. It starts with mul_.</p>
        {session.tokens_link ? <p className="m-0"><OutLink href={session.tokens_link} data-tokens-link="">Open your Multica settings</OutLink></p> : null}
        <p className="m-0" data-token-goes="">{session.keeps === "memory"
          ? `Mandately sends it to ${where} only, keeps it in memory while you are signed in, and never writes it down.`
          : `Mandately sends it to ${where} only. While you are signed in, your stack keeps it sealed with its session key, never in the clear.`}</p>
      </div>
      <div className="row flex gap-gap"><Button tone="primary" type="submit" busy={busy}>Sign in with Multica</Button></div>
      <p role="alert" data-sign-in-status="" data-sign-in-scenario={said.text && said.kind !== "asking" ? said.kind : ""}
        className={cn("status m-0 min-h-stack", tone, tone === "warn" && "text-warning", tone === "bad" && "text-danger")}>{said.text}</p>
    </form>
  );
}
