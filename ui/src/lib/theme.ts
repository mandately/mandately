// The page's theme: `data-theme` on <html>, which tokens.css reads (light, dark, or the system's when unset). On the
// stack it is the signed-in person's (/api/session `theme`, Settings > You); on a laptop `mand-own` in this browser.
export type Theme = "light" | "dark" | "system";

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "light" || theme === "dark") root.dataset.theme = theme;
  else delete root.dataset.theme;
}

const LOCAL_THEME = "mand-own";
/** mand admin with no stack has no person: its theme is kept in this browser (admin.js `localTheme`). */
export function localTheme(): Theme {
  try { return (JSON.parse(localStorage.getItem(LOCAL_THEME) || "{}") || {}).theme || "system"; } catch { return "system"; }
}

/** Keep mand admin's own theme in this browser (admin.js `keepLocalTheme`); blocked storage keeps it for this visit. */
export function keepLocalTheme(theme: Theme): void {
  try { localStorage.setItem(LOCAL_THEME, JSON.stringify({ theme })); } catch { /* storage blocked: this visit only */ }
}

/** A space role's size in pixels as tokens.css sets it (a popover's offset); 0 before the tokens load. */
export const space = (name: string) =>
  parseFloat(getComputedStyle(document.documentElement).getPropertyValue(`--role-space-${name}`)) || 0;
