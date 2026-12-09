// You, on the bar's right (admin.js `renderWho`): your name over your rights, which opens your menu, and Sign out in it.
// The owner and a person with no right read "owner · signed in with Multica"; anyone else their rights short. The menu
// closes on Esc (the focus back on you), on a click outside it and when the focus leaves it.
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Hint } from "@/kit/parts";
import { Button } from "@/kit/controls";
import { stopCalls } from "@/lib/api";
import { sessionStore, type Person } from "@/lib/session";

export function initials(name: string): string {
  const parts = name.replace(/@.*/, "").split(/[\s._-]+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2)).toUpperCase();
}

export function Who({ me }: { me: Person }) {
  const [open, setOpen] = React.useState(false);
  const client = useQueryClient();
  const box = React.useRef<HTMLSpanElement>(null), opener = React.useRef<HTMLButtonElement>(null);
  const name = me.called || me.name;
  const all = `${me.said} · signed in with Multica`;
  const line = me.owner || me.read_only ? all : me.summary || me.said;
  React.useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("click", away);
    document.addEventListener("focusin", away);
    return () => { document.removeEventListener("click", away); document.removeEventListener("focusin", away); };
  }, [open]);
  // The page lets go first, then tells the stack: every call in flight stops, the reads with it, and the session ends
  // here (the screens and the push stop with it), so nothing reaches the stack with a token the sign-out ends; the
  // call keeps the token it needs. A sign-out the stack does not hear still signs the person out of this page, which
  // is what they asked for.
  const signOut = async () => {
    const own = sessionStore.get().own;
    stopCalls();
    await client.cancelQueries();
    sessionStore.ended();
    await fetch("/api/sign-out", { method: "POST", credentials: "same-origin", headers: { "X-Mand-Token": own } })
      .catch(() => null);
  };
  return (
    <span ref={box} className="who-bar roomy:relative" data-who=""
      onKeyDown={(e) => { if (e.key === "Escape" && open) { setOpen(false); opener.current?.focus(); } }}>
      {/* its name is its own words (axe: label-content-name-mismatch), kept for a screen reader where they are hidden
          (a laptop's width or less); the rights the line cuts are its description */}
      <button ref={opener} type="button" className="who-open flex cursor-pointer items-center gap-gap rounded-button border-0 bg-transparent p-inline text-left text-text hovered:bg-page"
        aria-expanded={open} aria-controls="who-menu" aria-describedby={line !== all ? "who-all" : undefined}
        data-who-open="" onClick={() => setOpen(!open)}>
        <span aria-hidden="true" className="grid size-control shrink-0 place-content-center rounded-full bg-accent text-label font-semibold text-on-accent">{initials(name)}</span>
        <span className="who-t sr-only min-w-0 roomy:not-sr-only roomy:grid" data-person="">
          <span className="who-n truncate text-small font-medium">{name}</span>{" "}
          <Hint as="span" className="truncate text-label">{line}</Hint>
        </span>
        {line !== all ? <span id="who-all" className="sr-only">{all}</span> : null}
      </button>
      {/* below a roomy width it hangs from the header's row (Shell's `.bar`), at its right gutter and no wider than the
          page, so a long list of rights stays on the page (today's admin.css `.who-menu`) */}
      <div id="who-menu" className="who-menu absolute right-0 z-30 mt-inline grid w-max max-w-panel gap-gap max-roomy:top-full max-roomy:right-card max-roomy:max-w-[min(var(--container-panel),calc(100%-2*var(--spacing-card)))] rounded-card border border-solid border-border bg-card p-card shadow-overlay"
        data-who-menu="" hidden={!open}>
        <p className="who-says m-0 grid" data-who-says="" data-cut={line !== all}>
          <span className="who-n font-medium">{name}</span><Hint as="span">{all}</Hint>
        </p>
        <Button tone="ghost" data-sign-out="" onClick={signOut}>Sign out</Button>
      </div>
    </span>
  );
}
