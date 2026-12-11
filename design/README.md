# design

Mandately's visual identity, one source for every surface (site, docs, inbox, reports). The readable brand book with
live component previews is the Design System artifact: https://claude.ai/artifact/N4KdCj8RQn3XrwzSTYmqyQ (STK-2612).
Its record of choices is the directions page: https://claude.ai/artifact/Ff6T3g8DMXrCo3aaeYjUCH.

| file | what |
|---|---|
| `tokens.json` | colours (light and dark), type, spacing, radius: the same file as the artifact's `project/tokens.json`; its `roles` block is this repo's only (the app reads it; the artifact holds the palette, type, spacing and radius) |
| `logo/mandately-lockup.svg`, `-dark` | the mark beside the outlined wordmark: use it wherever there is room |
| `logo/mandately-mark.svg`, `-dark` | the mark alone: ink `#1F2622` and dot `#1F5243` on light, `#E7ECE8` and `#4FA385` on dark |
| `logo/mandately-wordmark.svg`, `-dark` | "Mandately" in Source Serif 4 at 500, optical size 32, kerned, tracking -1.5%, as paths |
| `icon/app-icon.svg`, `-dark`, `-square` | 1024 masters: the mark on a warm-stone (or pine-black) tile; `-square` is full-bleed for iOS |
| `icon/icon-1024.png`, `icon-512.png`, `icon-192.png`, `apple-touch-icon.png` | app, store, web manifest and iOS cuts |
| `icon/favicon.svg` | the mark alone, switching colours with the browser's light or dark theme |
| `icon/favicon-tile.svg`, `favicon-32.png`, `favicon-16.png` | the tab fallback: a tighter tile so the m reads at 16px |
| `outline_wordmark.py` | rebuilds the wordmark and lockups from the variable font (fonttools, uharfbuzz) |
| `kit/index.html`, `kit/kit.css` | the design canvas of the app kit's new parts, each in its states, drawn before they are built: a section with its own address and read, section links, an item page filled from its row, shaped skeletons, a fold that loads on open, a paged list, the word part, the drawer as a panel. A static page: open it from the repository (it reads `src/mandately/admin/tokens.css` and `site/fonts/`), `?theme=light` or `?theme=dark` to choose a theme. Not the app: the built parts live in `ui/src/kit/` |

In short: warm stone (`surface`) and soft ink, one accent (`pine`) used at most once per view as a primary; Source
Serif 4 at 500 for the wordmark and headings, Hanken Grotesk for reading and numbers, IBM Plex Mono only for code; flat
cards at 10px radius, pill buttons. The mark is the m with its last leg left undrawn and a dot where it would land:
one stroke is always left for a person.

Rules for consumers: read the values from `tokens.json` (never copy a hex into a stylesheet by hand); change a token
here and in the artifact in the same change; a surface's generated CSS is never edited. Copy follows the voice section
of the brand book (sentence case, no em-dashes, the board's own words).

Not yet: a trademark search on the mark before the Benelux filing.
