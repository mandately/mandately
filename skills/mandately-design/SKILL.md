---
name: mandately-design
description: Load for any Mandately page, screen, mockup, image, asset or copy that a person sees (the website, the docs, a report, an ask, a slide). Says how Mandately looks and sounds, and points at the files that hold every value (the tokens, the mark and the copy rules), so you read the values there instead of from memory.
---

# Mandately design

Mandately is its own brand, separate from Stackable. Every value lives in a file in this repo. This skill names those
files and the few rules that are easy to get wrong. Read the values from the files each time: a colour, size or font
copied by hand drifts the day a token changes.

## The files

| what | file |
|---|---|
| Colours (light and dark), type, spacing and radius | `design/tokens.json` |
| How to use the tokens and the mark | `design/README.md` |
| The lockup, the mark beside the wordmark | `design/logo/mandately-lockup.svg`, `design/logo/mandately-lockup-dark.svg` |
| The mark alone | `design/logo/mandately-mark.svg`, `design/logo/mandately-mark-dark.svg` |
| The wordmark alone | `design/logo/mandately-wordmark.svg`, `design/logo/mandately-wordmark-dark.svg` |
| App icons and favicons | `design/icon/` |
| The voice, and the tone per surface | `copy/voice.md` |
| One word per meaning | `copy/glossary.md` |
| Words the copy lint refuses | `copy/banned.txt` |

For people, the readable brand book with live previews is the Design System page:
https://claude.ai/artifact/N4KdCj8RQn3XrwzSTYmqyQ. Send a person there; work from the files yourself.

## Tokens

`design/tokens.json` holds four groups: `color`, `type`, `spacing` and `radius`. Each token has a name, a value and a
usage line. Read the usage line before you use a token. Every colour has a light and a dark value: build both themes.

The names to get right:
- `surface` is the page ground and `ink` the main text. Never pure white or pure black.
- `pine` is the one accent. Use at most one primary per view.
- `signal-warn` and `signal-critical` colour text and icons only, never a fill.
- Type families: `serif` for the wordmark and headings, `sans` for reading text and numbers, `mono` for code only.
- Cards, asks and report tiles take `radius-md`; buttons are pills, `radius-pill`.

Use a token by its name. When no token fits, say so in your hand-off instead of inventing a colour or a size. A token
changes in `design/tokens.json` and on the Design System page together (`design/README.md`), so a token change is its
own task, never a side effect of a page.

## The mark

The mark is the m with its last leg left undrawn and a dot where it would land. Use the lockup wherever there is room,
the mark alone where there is not. On a dark ground, use the file whose name ends in dark. Never redraw, recolour or
retype the wordmark: `design/outline_wordmark.py` builds it from the font.

## Generated files

`site/tokens.css`, `docs/tokens.css` and the icons in `site/` and `docs/` come from `design/` through
`scripts/build_web.py`. Never edit them: change the source in `design/`, then run the script.

## Words

Every word a person reads follows `copy/voice.md`, `copy/glossary.md` and `copy/banned.txt`. Load the
`mandately-writing` skill before you write any. In short: sentence case, no em-dashes, British spelling, the
glossary's words. `scripts/copy_lint.py` checks the em-dashes and the banned words.

## Before you hand off

1. Every colour, size and font comes from a token, by name, in both themes.
2. The mark is a file from `design/logo/`, unchanged.
3. The words pass `scripts/copy_lint.py`.
4. A page is looked at in light and in dark, at desktop width and at a phone's width.
