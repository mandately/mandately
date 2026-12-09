// Class names joined, a later class winning over an earlier one of the same kind. tailwind-merge is told the theme's
// role names (src/theme.css), or it reads `text-small` (a size) and `text-muted` (a colour) as one group and drops one.
import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

const color = ["page", "card", "border", "input", "input-border", "focus-ring", "disabled", "disabled-text", "read-only",
  "read-only-border", "text", "muted", "accent", "accent-hover", "on-accent", "warning", "danger", "transparent",
  "current", "scrim"];
const spacing = ["0", "px", "nudge", "inline", "gap", "stack", "control-x", "control-y", "card", "card-wide", "section", "control",
  "tap", "check", "icon", "switch-w", "switch-h", "knob", "number", "menu", "menu-line", "menu-head", "chart"];

// `table` is the Table box's test hook, not a display (src/theme.css): out of the display group, so `cn("table …",
// "grid")` keeps it.
const display = ["block", "inline-block", "inline", "flex", "inline-flex", "inline-table", "table-caption", "table-cell",
  "table-column", "table-column-group", "table-footer-group", "table-header-group", "table-row-group", "table-row",
  "flow-root", "grid", "inline-grid", "contents", "list-item", "hidden"];

const merge = extendTailwindMerge({
  override: {
    classGroups: { display },
    theme: {
      color,
      spacing,
      text: ["display", "heading", "subheading", "body", "small", "label", "number", "code"],
      font: ["heading", "text", "code"],
      radius: ["control", "card", "button", "full"],
      shadow: ["overlay"],
      container: ["dialog", "drawer", "reading", "panel", "tile", "tile-small"],
      breakpoint: ["wide", "roomy"],
    },
  },
});

export function cn(...inputs: ClassValue[]): string {
  return merge(clsx(inputs));
}
