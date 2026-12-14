#!/usr/bin/env python3
"""The copy lint (copy/voice.md): no em-dash and no banned word (copy/banned.txt) in public copy.

Reads copy/*.md, the front door (README.md, CONTRIBUTING.md, SECURITY.md), site/**, docs/**, plugin/** (the plugin and
its directory listings), src/mandately/admin/** (text files; not vendor/ or the built app/, a library's words) and
ui/src/** (the app on the kit, .ts and .tsx), skipping copy/banned.txt itself and anything a line marks `copy-lint: allow`. Exit 1 with file:line for each hit.

In the app (src/mandately/admin/** and ui/src/**) it also refuses each word of the glossary's "Not" column that has no
condition in brackets, in the JS and TS string literals, JSX text and the html and md text (not in code: a JS
expression, an md code span or comment, html `<code>`): a word the app uses in another, decided sense carries its
condition there, as "PR (when counting)" does.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = {".md", ".html", ".txt", ".json", ".yml", ".yaml", ".svg", ".mdx", ".css", ".js", ".ts", ".tsx"}
BUILT = ("vendor", "app")       # src/mandately/admin/'s library and built app: their words are a library's, not ours


def banned():
    words = [w.strip() for w in (ROOT / "copy/banned.txt").read_text().splitlines()
             if w.strip() and not w.startswith("#")]
    return [(w, re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)) for w in words]


def glossary_not():
    """The glossary's unconditioned "Not" words: the third column split at commas outside brackets, an entry with a
    bracket (its condition) left out."""
    words = []
    for line in (ROOT / "copy/glossary.md").read_text().splitlines():
        cells = line.split("|")
        if len(cells) < 5 or cells[1].strip() in ("Term", "") or set(cells[1].strip()) <= {"-"}:
            continue
        entries, depth, cur = [], 0, ""
        for ch in cells[3]:
            depth += (ch == "(") - (ch == ")")
            if ch == "," and depth == 0:
                entries.append(cur)
                cur = ""
            else:
                cur += ch
        entries.append(cur)
        words += [e.strip().strip("`") for e in entries if e.strip() and "(" not in e]
    return [(w, re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)) for w in words]


REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^") | {""}


def js_strings(text):
    """(offset, words) of each string literal in JS `text`: comments and regex literals skipped, a template's text
    taken piece by piece with its `${...}` code scanned for further literals."""
    out = []

    def code(i, stop_at_brace):
        depth, last = 0, ""
        while i < len(text):
            c = text[i]
            if text.startswith("//", i):
                end = text.find("\n", i)
                i = len(text) if end < 0 else end
            elif text.startswith("/*", i):
                i = text.find("*/", i) + 2
            elif c in "'\"":
                j = i + 1
                while text[j] != c:
                    j += 2 if text[j] == "\\" else 1
                out.append((i + 1, text[i + 1:j]))
                i, last = j + 1, c
            elif c == "`":
                i, last = template(i + 1), c
            elif c == "/" and last in REGEX_AFTER:
                j, in_class = i + 1, False
                while text[j] != "/" or in_class:
                    in_class = (in_class or text[j] == "[") and text[j] != "]"
                    j += 2 if text[j] == "\\" else 1
                i, last = j + 1, "/"
            else:
                if c == "{":
                    depth += 1
                elif c == "}":
                    if stop_at_brace and depth == 0:
                        return i + 1
                    depth -= 1
                if not c.isspace():
                    last = c
                i += 1
        return i

    def template(i):
        start = i
        while text[i] != "`":
            if text[i] == "\\":
                i += 2
            elif text.startswith("${", i):
                out.append((start, text[start:i]))
                i = code(i + 2, True)
                start = i
            else:
                i += 1
        out.append((start, text[start:i]))
        return i + 1

    code(0, False)
    return out


HTML_TAG = re.compile(r"<[^>]*>")
HTML_WORDS = re.compile(r'\b(?:title|placeholder|aria-label|alt)="([^"]*)"')
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
HTML_CODE = re.compile(r"<code\b[^>]*>.*?</code>", re.S | re.I)
MD_CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")


def blank(rx, text):
    return rx.sub(lambda m: "\n" * m.group(0).count("\n"), text)


# JSX text: what a tag holds between its `>` and the next tag or `{...}`, on its line or on a line of its own under the
# tag, with no sign of code (after an arrow's `=>`, an assignment's `=`, a comparison's `&&` or `||`): blanked before the
# string literals are read, since its apostrophes ("Mandately's") are no quotes and its slashes no regular expression
# (the `/` key's `>/</kbd>`), and read as copy where it holds a letter. A comment's `>` ("Settings > Files") reaches no
# `<` on its line. A JSX text over several lines with an apostrophe is said as a file whose strings do not read.
# A run with an odd number of backticks opens or closes a template, so it is code, not JSX text: after a closing tag
# in an expression (`</Badge>, lead: d ? \`${d.done} open\``) or a type argument (`useRead<T>(\`/api/${k}\`)`),
# blanking it took the template's quote, and every quote after it read the other way round, as far as the next
# backtick: the code between read as copy (STK-5471's `type X =` lines, read as a string, STK-5666).
JSX_TEXT = re.compile(r"(?<=[^=\->]>)(\s*[^\s<>{}=][^<>{}=\n]*?)(?=\s*(?:<|\{))")


# A run of symbols between one JSX expression and the next, or a tag, on one line (`{done}/{n}`, `{a} · {b}`, `{k}: <b>`):
# JSX text with no letter in it, blanked like the rest of JSX text, or its slash reads as a regular expression's start
# and swallows the quotes after it ("its strings do not read").
BETWEEN = re.compile(r"(?<=\})([ \t]*[/·:,;|+×\-]+[ \t]*)(?=[{<])")


def jsx_texts(text):
    """(offset, words) of each JSX text with a letter in it, and the text with every JSX text blanked (its newlines
    kept). A `>` with a space on each side is a comparison (`(x || 0) > 1 ? "s" : ""`), never a tag's end: a tag's
    own `>` is followed by its text or a new line, never written ` > text`. A run with an odd number of backticks is
    a template's start or end, never JSX text (JSX_TEXT)."""
    runs = [(m.start(), m.group(1)) for m in JSX_TEXT.finditer(text)
            if "&&" not in m.group(1) and "||" not in m.group(1) and m.group(1).count("`") % 2 == 0
            and not (m.group(1).startswith(" ") and text[m.start() - 2:m.start()] == " >")]
    text = BETWEEN.sub(lambda m: " " * len(m.group(1)), text)
    out = list(text)
    for at, words in runs:
        for k, ch in enumerate(words):
            if ch != "\n":
                out[at + k] = " "
    return [(at, w) for at, w in runs if re.search(r"[A-Za-z]", w)], "".join(out)


def app_texts(path, text):
    """(line, text) of what a person reads in an app file: a JS string literal's words (a template's `${...}` left
    out), an html line without its tags or `<code>` text (but with its title, placeholder, aria-label and alt), an md
    line without its code spans and comments: code is not copy."""
    if path.suffix in (".js", ".ts", ".tsx"):
        if path.suffix == ".tsx":
            found, text = jsx_texts(text)
            for at, words in found:
                yield text.count("\n", 0, at) + 1, words
            text = text.replace("</", "< ").replace("/>", " >")      # a tag's slash is no regex literal's
        for at, lit in js_strings(text):
            yield text.count("\n", 0, at) + 1, lit
    elif path.suffix in (".html", ".md"):
        text = blank(HTML_COMMENT, text)
        if path.suffix == ".html":
            text = blank(HTML_CODE, text)
        for n, line in enumerate(text.splitlines(), 1):
            if path.suffix == ".html":
                yield n, " ".join(HTML_WORDS.findall(line)) + " " + HTML_TAG.sub(" ", line)
            else:
                yield n, MD_CODE_SPAN.sub(" ", line)


def files():
    yield from sorted((ROOT / "copy").glob("*.md"))
    for name in ("README.md", "CONTRIBUTING.md", "SECURITY.md"):
        if (ROOT / name).exists():
            yield ROOT / name
    for top in ("site", "docs", "plugin", "src/mandately/admin", "ui/src"):
        base = ROOT / top
        if base.is_dir():
            yield from sorted(p for p in base.rglob("*") if p.is_file() and p.suffix in TEXT
                              and not set(BUILT) & set(p.relative_to(base).parts[:1]))


def main():
    rules, hits = banned(), []
    apps, app_rules = (ROOT / "src/mandately/admin", ROOT / "ui/src"), glossary_not()
    for path in files():
        in_glossary_not = path.name == "glossary.md"
        avoid_table = False        # in a table whose first column is "Instead of": that column names words to avoid
        for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if not line.startswith("|"):
                avoid_table = False
            elif line.replace(" ", "").lower().startswith("|insteadof|"):
                avoid_table = True
            if "copy-lint: allow" in line:
                continue
            if "\u2014" in line:
                hits.append(f"{path.relative_to(ROOT)}:{n}: em-dash")
            # the glossary's "Not" column names words to avoid on purpose: check only its first two columns
            text = "|".join(line.split("|")[:3]) if in_glossary_not and line.startswith("|") else line
            if avoid_table and line.startswith("|"):
                text = "|".join(line.split("|")[2:])
            for word, rx in rules:
                if rx.search(text):
                    hits.append(f"{path.relative_to(ROOT)}:{n}: banned word '{word}'")
        if any(app in path.parents for app in apps):
            source = path.read_text(errors="replace")
            lines = source.splitlines()
            try:
                texts = list(app_texts(path, source))
            except IndexError:                  # a quote that never closes: say so, as a finding, and read on
                hits.append(f"{path.relative_to(ROOT)}: its strings do not read (a quote that never closes)")
                texts = []
            for n, text in texts:
                for k, part in enumerate(text.split("\n")):
                    at = n + k
                    if at > len(lines) or "copy-lint: allow" in lines[at - 1]:
                        continue
                    for word, rx in app_rules:
                        if rx.search(part):
                            hits.append(f"{path.relative_to(ROOT)}:{at}: glossary 'Not' word '{word}'")
    for h in hits:
        print(h)
    print(f"copy lint: {len(hits)} finding(s)" if hits else "copy lint: clean")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
