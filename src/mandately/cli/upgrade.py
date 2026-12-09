# SPDX-License-Identifier: BUSL-1.1
"""`mand upgrade`: what moving to this version of Mandately changes in the ledger and the rules, and with --apply the
change itself (core.migrations for the ledger, core.policy `RULES_STEPS` for the rules). `cli/__init__.py` only
registers it.

It reads the ledger where `cli.local.open_ledger` keeps it (the state folder's SQLite file, or the Postgres ledger at
$MANDATELY_LEDGER_URL) and the rules files in the working tree's `.mandately/`. It never commits or pushes: rules
change by pull request. With --apply, a Postgres ledger at an older schema is migrated by `adapters.postgres.upgrade`,
and a SQLite file the Postgres ledger has not taken yet is copied into it, as the first `mand watch` does.

It also names each path the default pack's sensitive.yml always asks the owner's go for that the team's own lacks, such
as `skills/*` for an install made before it (STK-2732), and how to add it by pull request. It never adds one: which
paths need the owner's go is the owner's call, so `--apply` leaves sensitive.yml as it is.

A playbooks.yml that names the playbook `feature` gets `epic` (UI15, STK-3071): the playbook, a stage's
`feature.<phase>` and `zoom.rework.feature`. `core.playbooks.renamed` reads such a file as `epic` already, so the watch
does the same as before; `--apply` writes the new name, comments kept, and the kind of work `feature` stays as it is.
A playbooks.yml with the old `stages` mapping (each of the three stages to the optional phases it turns on) gets a
`projects` section (STK-3055): the same three stages as a path, each with the default pack's exit words and who says
them, turning on what the mapping named. `core.playbooks.renamed` reads it so already; `--apply` writes it in the
mapping's place, the comments above it kept.

A connections.yml whose board turns every write on with the one word, `writes: true`, gets the board's writes as their
own keys, each `true` (STK-2984): the watch does the same as before, and a team can turn one off by pull request.
`writes: false` stays as it is: it is the watch week, and `mand init` writes it.

A ship.yml whose `deploy.steps`, `smoke` or `preflight.runs` rows say `when` in one word, `when: rolled` or `when:
nothing`, gets each as the list of facts it reads as, `when: [rolled]` (STK-3627): a row's `when` is facts read by
core.selection `decide`, which can also name a repository or a deploy workflow. The rules already read the one word
so; `--apply` writes the list, comments kept.

A connections.yml whose `notify` rules are in their first form, `route` and `kind`, gets each as the row core.selection
`decide` reads (STK-3633): `route` as `then` and `kind: incident.*` as `when: [kind_incident.*]` (`kind: "*"` as `when:
[]`). core.notify `settings` reads the first form so already; `--apply` writes the rows, comments kept, once they
read as the same rules.

A lifecycle.yml that keeps a right's asks off the board with the old `asks.quiet` is named, with the rows it reads as
(core.asks `old_rows`) and how to write them under `asks.reach` by pull request (STK-3557). It is never rewritten: the
rules read the same either way.
"""
from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
from pathlib import Path

from mandately.cli.common import _out, _root, _state
from mandately.cli.local import CliError
from mandately.core.yamlio import yaml_load


def options(verb, _rules_opts) -> None:
    p = verb("upgrade")
    p.add_argument("--apply", action="store_true",
                   help="migrate the ledger and rewrite the rules files in .mandately/ (default: show only)")
    p.add_argument("--state", metavar="DIR", help="where the ledger and the baseline live (default: "
                                                  "~/.local/share/mandately/<repo>)")
    p.add_argument("--postgres", action="store_true",
                   help="with --apply: change the Postgres ledger even when its address came from your tokens file "
                        "(~/.config/mandately/env), not from this shell")
    p.set_defaults(unmerged=False)      # it reads the rules in .mandately/ always: they change by pull request


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def ledger_schema(path: Path) -> str:
    """The schema a SQLite ledger file is at, read without migrating it: "1" for one from before it was kept."""
    con = sqlite3.connect(str(path))      # not mode=ro: a WAL ledger with no -shm beside it would not open
    con.execute("PRAGMA query_only = ON")
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'meta'").fetchone():
            return "1"
        r = con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
        return r[0] if r else "1"
    finally:
        con.close()


GO_PATH = re.compile(r'^\s*-\s*["\']?([^"\'#]+?)["\']?\s*(?:#\s*(.*?))?\s*$')


def missing_go_paths(folder: Path) -> list[tuple[str, str | None]]:
    """[(pattern, why)] for each of the default pack's `go_paths` that the sensitive.yml in `folder` lacks, with the
    pack's comment on it; [] when the folder has no sensitive.yml, or its `go_paths` is not a list."""
    import yaml

    from mandately.core import policy
    p = folder / "sensitive.yml"
    if not p.is_file():
        return []
    have = (yaml_load(p.read_text()) or {}).get("go_paths")
    if not isinstance(have, list):
        return []
    text = (policy.DEFAULT_PACK / "sensitive.yml").read_text()
    why = {m[1].strip(): m[2] for m in map(GO_PATH.match, text.split("go_paths:", 1)[1].splitlines()) if m}
    pack = yaml_load(text).get("go_paths") or []
    return [(g, why.get(g)) for g in pack if g not in {str(h) for h in have}]


def board_writes(folder: Path) -> tuple[str, str] | None:
    """(the text of connections.yml in `folder`, that text with the board's `writes: true` written as one key for each
    write, each `true`), comments kept; None when the file is absent or its board's `writes` is not the one word `true`.
    Raises CliError when the file cannot be rewritten."""
    import yaml

    from mandately.cli import local, yamledit
    from mandately.core import policy
    p = folder / local.CONNECTIONS
    if not p.is_file():
        return None
    text = p.read_text()
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise local.CliError(f"{local.CONNECTIONS} in {folder} is not valid YAML ({e}). Fix it by pull request, then "
                             "run this again.") from e
    board = doc.get("board") if isinstance(doc, dict) else None
    if not isinstance(board, dict) or board.get("writes") is not True:
        return None
    try:
        return text, yamledit.set_value(text, ("board", "writes"), {k: True for k in policy.WRITES}, block=True)
    except yamledit.EditError as e:
        raise local.CliError(f"Could not rewrite {local.CONNECTIONS} ({e}). Nothing was changed. Change it by hand, by "
                             "pull request.") from e


def quiet_rows(folder: Path) -> str | None:
    """What `mand upgrade` says of lifecycle.yml's old `asks.quiet` in `folder`: the rows it reads as (core.asks
    `old_rows`), to put first under `asks.reach`; None when the file is absent, unreadable, or keeps no right quiet.
    It never rewrites the file: the rows read the same either way (STK-3557)."""
    import yaml

    from mandately.cli import local
    from mandately.core import asks
    p = folder / "lifecycle.yml"
    try:
        block = (yaml_load(p.read_text()) or {}).get("asks") if p.is_file() else None
    except yaml.YAMLError:
        return None                             # the rules' own check names a file that does not read
    quiet = block.get("quiet") if isinstance(block, dict) else None
    if not isinstance(quiet, list) or not quiet:
        return None
    rights = [str(r) for r in quiet]
    lines = [f"    - {{when: [{', '.join(r['when'])}], then: {r['then']}, why: \"{r['why']}\"}}"
             for r in asks.old_rows(rights)]
    return (f"Rules: lifecycle.yml keeps the asks for {_names([f'`{r}`' for r in rights])} off the board with "
            "`asks.quiet`, the old form of `asks.reach`. Your rules read it as these rows, before your `reach` rows:\n"
            + "\n".join(lines) + "\nTo write them yourself, open a pull request that puts them first under "
            f"`asks.reach` in {local.DIR}/lifecycle.yml and removes `quiet`. Applying leaves lifecycle.yml as it is.")


SHIP = "ship.yml"
ONE_WORD = re.compile(r"(?<![\w-])(when\s*:\s*)(rolled|nothing)(?=\s*(?:[,}]|$))")


def ship_when(folder: Path) -> tuple[str, str, int] | None:
    """(the text of ship.yml in `folder`, that text with each row's one-word `when` written as the list it reads as,
    `when: [rolled]`, how many rows), each line changed outside its comment; None when the file is absent or has none.
    The rewritten file is loaded before anything changes (`_loads_renamed`)."""
    p = folder / SHIP
    if not p.is_file():
        return None
    text, out, n = p.read_text(), [], 0
    for line in text.splitlines(keepends=True):
        code, sep, rest = ("", "", line) if line.lstrip().startswith("#") else line.partition(" #")
        code, k = ONE_WORD.subn(r"\1[\2]", code)
        out.append(code + sep + rest)
        n += k
    return (text, "".join(out), n) if n else None


_ROUTE_KIND = r"route\s*:\s*(\w+)\s*,\s*kind\s*:\s*"
_VALUE = r"""('[^']*'|"[^"]*"|[^\s,}{\[\]#'"][^,}{\[\]#]*?)(?=\s*(?:[,}]|$))"""


def _when_of(value: str) -> str:
    """A first-form `kind` value as the `when` it reads as: `[kind_<kind>]`, quoted where YAML needs it; `[]` for
    every kind."""
    kind = value.strip().strip("'\"")
    if kind == "*":
        return "[]"
    term = f"kind_{kind}"
    return f"[{term}]" if re.fullmatch(r"[\w.*?-]+", term) else "['" + term.replace("'", "''") + "']"


def _notify_rules_text(text: str) -> tuple[str, int]:
    """connections.yml's text with each `notify` rule's `route` written as `then` and its `kind` as `when` (a row's
    `route: push, kind: k` as `when: [kind_k], then: push`), and how many lines changed; only the lines of
    `notify.rules`, each outside its comment."""
    lines, out, n = text.splitlines(keepends=True), [], 0
    section, rules_at = False, None
    for line in lines:
        bare = line.strip()
        indent = len(line) - len(line.lstrip())
        if bare and not bare.startswith("#") and indent == 0:
            section, rules_at = line.startswith("notify:"), None
        elif section and bare and not bare.startswith("#") and rules_at is not None and indent <= rules_at \
                and not bare.startswith("-"):
            rules_at = None
        if section and rules_at is None and re.match(r"^\s+rules\s*:", line):
            rules_at = indent
            out.append(line)
            continue
        if rules_at is None or bare.startswith("#"):
            out.append(line)
            continue
        code, sep, rest = line.partition(" #")
        new = re.sub(_ROUTE_KIND + _VALUE, lambda m: f"when: {_when_of(m[2])}, then: {m[1]}", code)
        new = re.sub(r"(?<![\w-])route(\s*:)", r"then\1", new)
        new = re.sub(r"(?<![\w-])kind\s*:\s*" + _VALUE, lambda m: f"when: {_when_of(m[1])}", new)
        n += new != code
        out.append(new + sep + rest)
    return "".join(out), n


def notify_rows(folder: Path) -> tuple[str, str, int] | None:
    """(the text of connections.yml in `folder`, that text with its `notify` rules written as rows, how many rules); None
    when the file is absent or no rule is in the first form. Raises CliError when the rows do not read as the same rules
    (core.notify `settings`), so nothing is changed."""
    import yaml

    from mandately.cli import local
    from mandately.core import notify
    p = folder / local.CONNECTIONS
    if not p.is_file():
        return None
    text = p.read_text()
    try:
        rules = ((yaml_load(text) or {}).get("notify") or {}).get("rules") or []
    except (yaml.YAMLError, AttributeError):
        return None                     # load_connections names what is wrong with it
    first = [r for r in rules if isinstance(r, dict) and set(r) & set(notify.FIRST_FORM)]
    if not first:
        return None
    new, _ = _notify_rules_text(text)
    try:
        was = notify.settings({"rules": rules}).rules
        got = notify.settings({"rules": ((yaml_load(new) or {}).get("notify") or {}).get("rules") or []})
        same = got.rules == was and not any(set(r) & set(notify.FIRST_FORM)
                                            for r in yaml_load(new)["notify"]["rules"] if isinstance(r, dict))
    except (ValueError, yaml.YAMLError, KeyError, TypeError) as e:
        raise CliError(f"The {local.CONNECTIONS} with its notice rules as rows does not load ({e}). Nothing was "
                       "changed. Write each rule's `route` as `then` and its `kind` as `when` by hand, by pull "
                       "request.") from e
    if not same:
        raise CliError(f"Could not write the notice rules in {local.CONNECTIONS} as rows that read the same. Nothing "
                       "was changed. Write each rule's `route` as `then` and its `kind` as `when` by hand, by pull "
                       "request.")
    return text, new, len(first)


def _rename_text(text: str) -> str:
    """playbooks.yml's text with `feature` renamed `epic` in the three places a playbook is named, nothing else changed:
    the playbook's own key, a stage's `feature.<phase>` and the rework line. Each line is changed outside its comment."""
    out, block, child = [], None, None
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("#") or not line.strip():
            out.append(line)
            continue
        if not line[0].isspace():
            m = re.match(r"([A-Za-z_]\w*)\s*:", line)
            block, child = (m.group(1) if m else None), None
        elif child is None:
            child = len(line) - len(line.lstrip())
        code, sep, rest = line.partition(" #")
        if block == "playbooks" and line[0].isspace() and len(line) - len(line.lstrip()) == child:
            code = re.sub(r"^(\s+)feature(\s*:)", r"\1epic\2", code)
        elif block in ("stages", "projects"):
            code = re.sub(r"(?<![\w.])feature\.(?=\w)", "epic.", code)
        elif block == "zoom":
            code = re.sub(r"(?<![\w.-])feature(\s*:)", r"epic\1", code)
        out.append(code + sep + rest)
    return "".join(out)


def _stages_text(text: str) -> str:
    """playbooks.yml's text with its top-level `stages` mapping written as the `projects` section it loads as
    (core.playbooks `old_stages`): the lines above it and below it as they were."""
    import yaml

    from mandately.core import playbooks
    lines = text.splitlines(keepends=True)
    i = next(n for n, ln in enumerate(lines) if re.match(r"stages\s*:", ln))
    last, j = i, i + 1
    while j < len(lines):
        ln = lines[j]
        if ln.strip() and not ln[0].isspace() and not ln.lstrip().startswith("#"):
            break                               # the next top-level key
        if ln.strip() and ln[0].isspace():
            last = j
        j += 1
    path = playbooks.old_stages(yaml_load("".join(lines[i:last + 1]))["stages"])
    out = ["projects:                 # a project's stages as a path (STK-3055), with the default pack's exit words\n",
           "  stages:\n"]
    for st in path["stages"]:
        out.append(f"    - name: {st['name']}\n")
        if st.get("exit"):
            out += [f"      exit: [{', '.join(st['exit'])}]\n",
                    "      who: {" + ", ".join(f'"{k}": {v}' for k, v in st["who"].items()) + "}\n"]
        out.append(f"      turns_on: [{', '.join(st['turns_on'])}]\n")
    return "".join(lines[:i] + out + lines[last + 1:])


def playbook_rename(folder: Path) -> tuple[str, str, tuple[str, ...]] | None:
    """(the text of playbooks.yml in `folder`, that text with the playbook `feature` named `epic` and an old `stages`
    mapping written as `projects`, what changed: `epic`, `projects` or both), comments kept; None when the file is
    absent or needs neither. Raises CliError when the file cannot be rewritten."""
    import yaml

    from mandately.cli.local import CliError
    from mandately.core import playbooks, policy
    p = folder / playbooks.FILE
    if not p.is_file():
        return None
    text = p.read_text()
    try:
        doc = yaml_load(text) or {}
        want = playbooks.renamed(doc) if isinstance(doc, dict) else doc
    except yaml.YAMLError as e:
        raise CliError(f"{playbooks.FILE} in {folder} is not valid YAML ({e}). Fix it by pull request, then run this "
                       "again.") from e
    except policy.PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e
    if want == doc:
        return None
    staged = _stages_text(text) if isinstance(doc, dict) and "stages" in doc else text
    new = _rename_text(staged)
    what = tuple(w for w, on in (("epic", _rename_text(text) != text), ("projects", staged != text)) if on)
    if yaml_load(new) != want:
        raise CliError(f"Could not rewrite {playbooks.FILE}: the playbook `feature` or the `stages` mapping is not "
                       "where this command looks for it. Nothing was changed. Rename `feature` to `epic`, or write "
                       "`stages` as `projects`, by hand, by pull request.")
    return text, new, what


def _loads_renamed(rules: Path, text: str, name: str | None = None, done: str = "renamed") -> None:
    from mandately.core import playbooks, policy
    name = name or playbooks.FILE
    with tempfile.TemporaryDirectory() as tmp:      # the renamed file must load before anything changes
        shutil.copytree(rules, tmp, dirs_exist_ok=True)
        (Path(tmp) / name).write_text(text)
        try:
            policy.load(tmp)
        except policy.PolicyError as e:
            raise CliError(f"The {done} {name} does not load ({e}). Nothing was changed. Change it by hand, by pull "
                           "request.") from e


def rules_formats(folder: Path) -> dict[str, int]:
    """Each rules file in `folder` that carries a format, by name, with the format it is written in."""
    import yaml

    from mandately.cli.local import CliError
    from mandately.core import policy
    out = {}
    for name in policy.FORMATTED:
        p = folder / name
        if not p.is_file():
            continue
        try:
            doc = yaml_load(p.read_text()) or {}
        except yaml.YAMLError as e:
            raise CliError(f"{name} in {folder} is not valid YAML ({e}). Fix it by pull request, then run this "
                           "again.") from e
        if not isinstance(doc, dict):
            raise CliError(f"{name} in {folder} must be a mapping at the top. Fix it by pull request, then run this "
                           "again.")
        try:
            out[name] = policy.format_of(name, doc)
        except policy.NewerRules as e:
            raise CliError(f"Your rules are newer than this Mandately: {e}. Nothing was changed.") from e
        except policy.PolicyError as e:
            raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e
    return out


def cmd_upgrade(args) -> int:
    from mandately import __version__
    from mandately.cli import local, yamledit
    from mandately.core import ledger as core_ledger
    from mandately.core import migrations, policy, playbooks

    root = _root(args)
    state = _state(args, root)
    db = local.ledger_file(state)
    rules = root / local.DIR
    target, fmt = core_ledger.SCHEMA_VERSION, policy.RULES_FORMAT
    _out(f"Mandately {__version__} writes ledger schema {target} and reads rules format {fmt}.")

    # Everything is read and checked before anything changes, so a refusal leaves both as they were.
    schema = ledger_schema(db) if db.is_file() else None
    n = migrations.version_of(schema) if schema is not None else None
    if schema is not None and (n is None or n > int(target)):
        raise CliError(core_ledger.newer_message("SQLite", schema))
    pg = _postgres(state) if local.ledger_url() else None
    formats = rules_formats(rules)
    older = [name for name, f in formats.items() if f < fmt]
    writes = board_writes(rules)
    epic = playbook_rename(rules)
    if epic:
        _loads_renamed(rules, epic[1])
    whens = ship_when(rules)
    if whens:
        _loads_renamed(rules, whens[1], SHIP, "rewritten")
    rows = notify_rows(rules)
    each = ", ".join(policy.WRITES[:-1]) + " and " + policy.WRITES[-1]
    if writes:
        with tempfile.TemporaryDirectory() as tmp:      # the rewritten file must load before anything changes
            (Path(tmp) / local.CONNECTIONS).write_text(writes[1])
            try:
                local.load_connections(Path(tmp))
            except local.CliError as e:
                raise CliError(f"The rewritten {local.CONNECTIONS} does not load ({e}). Nothing was changed. "
                               "Change it by hand, by pull request.") from e

    if pg is not None:
        steps = int(target) - pg["n"] if pg["n"] is not None else 0
        where = f"the Postgres ledger at {local.ledger_name(state)}"
        if pg["schema"] is None and not pg["copy"]:
            _out(f"Ledger: none yet in the Postgres database at {local.ledger_name(state)}. Nothing to migrate.")
        elif pg["schema"] not in (None, target):
            if not args.apply:
                _out(f"Ledger: {where}, schema {pg['schema']}. Applying migrates it to schema {target}, in "
                     f"{steps} {'step' if steps == 1 else 'steps'}. A step that changes any entry is undone.")
        elif not pg["copy"]:
            _out(f"Ledger: {where}, schema {pg['schema']}. Nothing to migrate.")
        if pg["copy"] and not args.apply:
            _out(f"Ledger: the file {db} (schema {schema}) is not in Postgres yet. Applying copies it into {where} "
                 "and keeps the file.")
    elif schema is None:
        _out(f"Ledger: none yet in {db.parent}. Nothing to migrate.")
    elif schema == target:
        _out(f"Ledger: schema {schema}. Nothing to migrate.")
    elif not args.apply:
        _out(f"Ledger: schema {schema}. Applying migrates it to schema {target}, in {int(target) - n} "
             f"{'step' if int(target) - n == 1 else 'steps'}. A step that changes any entry is undone.")
    if not formats:
        _out(f"Rules: none in {rules}. Nothing to rewrite.")
    elif not older:
        _out(f"Rules: {_names(list(formats))} in {local.DIR}/, all in format {fmt}. Nothing to rewrite.")
    elif not args.apply:
        _out(f"Rules: {_names(older)} in {local.DIR}/ {'is' if len(older) == 1 else 'are'} in an older format. "
             f"Applying rewrites {'it' if len(older) == 1 else 'them'} in format {fmt}, comments kept.")
    if writes and not args.apply:
        _out(f"Rules: {local.CONNECTIONS} turns every write of the board on with `writes: true`. This version "
             f"turns them on one at a time: {each}. Applying writes each as its own key, set to true, so the watch "
             "does the same as now. Then you can turn one off by pull request.")
    if epic and "epic" in epic[2] and not args.apply:
        _out(f"Rules: {local.DIR}/{playbooks.FILE} names the playbook `feature`. It is called `epic` now, and your "
             "rules already read it so. Applying renames it in the playbook, its stages and its rework line, "
             "comments kept. The kind of work `feature` keeps its name.")
    if epic and "projects" in epic[2] and not args.apply:
        _out(f"Rules: {local.DIR}/{playbooks.FILE} names the phases each stage turns on in `stages`. A project's "
             "stages are a path now, in `projects`, each with the word that moves a project on, and your rules "
             "already read it so: live ends new development and retire ends business as usual, both the owner's "
             "word. Applying writes `stages` as `projects`, the comments above it kept.")
    if whens and not args.apply:
        _out(f"Rules: {local.DIR}/{SHIP} says `when` in one word on {whens[2]} "
             f"{'row' if whens[2] == 1 else 'rows'}, such as `when: rolled`. A row's `when` is a list of facts now, "
             "which can also name a repository or a deploy workflow, and your rules already read the one word so. "
             "Applying writes each as its list, such as `when: [rolled]`, comments kept.")
    quiet = quiet_rows(rules) if formats else None
    if quiet:
        _out(quiet)
    for pat, why in missing_go_paths(rules) if formats else ():
        _out(f"Rules: the default pack always asks the owner's go for `{pat}`, and your sensitive.yml lacks it."
             + (f" In the pack's words: {why.rstrip('.')}." if why else "") + f" To add it, open a pull request "
             f"that puts \"{pat}\" under `go_paths` in {local.DIR}/sensitive.yml. Applying leaves sensitive.yml "
             "as it is: if you left the path out on purpose, nothing needs to change.")
    if rows and not args.apply:
        _out(f"Rules: {local.CONNECTIONS} gives {rows[2]} notice {'rule' if rows[2] == 1 else 'rules'} in the first "
             "form, `route` and `kind`. A rule is a row now, `when` and `then`, such as `when: [kind_incident.*], "
             "then: push`, and your rules already read the first form so. Applying writes each as its row, comments "
             "kept.")
    pending = schema not in (None, target) and pg is None
    pg_pending = pg is not None and (pg["schema"] not in (None, target) or pg["copy"])
    # An address taken from the tokens file is the one every `mand` on this machine reads, the stack's ledger among
    # them: a migration or a copy into it is said on purpose, never by a run that meant another ledger (STK-3335).
    shared = pg_pending and "MANDATELY_LEDGER_URL" in local.FROM_FILE and not args.postgres
    if not args.apply:
        if pending or older or pg_pending or writes or epic or whens or rows:
            _out("To make these changes, back up your state folder" + (" and the database" if pg_pending else "")
                 + ", stop mand watch, then run mand upgrade --apply" + (" --postgres" if shared else "") + ".")
        return 0
    if shared:
        raise CliError(f"The Postgres ledger's address came from {local.env_file()}, not from this shell, so it is the "
                       f"ledger every mand on this machine reads. To migrate it or copy into it, run mand upgrade "
                       f"--apply --postgres. Nothing was changed.")

    if pg is not None and pg["schema"] not in (None, target):
        from mandately.adapters import postgres
        with local._PostgresErrors():
            try:
                postgres.upgrade(local.ledger_url())
            except migrations.MigrationError as e:
                raise CliError(str(e)) from e
        _out(f"Ledger: migrated the Postgres ledger at {local.ledger_name(state)} from schema {pg['schema']} to "
             f"schema {target}.")
        from mandately.evidence import chain
        with local._PostgresErrors():                   # read back: what it holds, and its chain with the fill
            led = postgres.PostgresLedger(local.ledger_url())
            try:
                kept = list(led.chain())
                problems = chain.verify(kept, refill=migrations.fill)
            finally:
                led.close()
        filled = sum(1 for _, t in kept if chain.FILLED in (getattr(t, "data", None) or {}))
        _out(f"It holds {len(kept)} entries, {filled} with data read from their event ids. " +
             (f"The chain does not hold ({problems[0]})." if problems else "The chain still holds."))
    if pg is not None and db.is_file():          # copies the file only into an empty ledger, and says so
        local.open_ledger(state, copy=_out).close()
    if pending:
        try:
            led = core_ledger.SQLiteLedger(db)          # opening a SQLite ledger migrates it, one step at a time
        except (core_ledger.SchemaMismatch, migrations.MigrationError) as e:
            raise CliError(str(e)) from e
        kept = migrations.snapshot(led.db.execute)
        led.db.close()
        c = kept["counts"]
        _out(f"Ledger: migrated from schema {schema} to schema {target}. It holds {c['rows']} rows, "
             f"{c['transitions']} transitions and {c['erased']} erased entries, as before.")
        _out(f"The chain does not hold ({kept['chain'][0]}), as before the migration." if kept["chain"]
             else "The chain still holds.")
    if older:
        new = {}
        for name in older:
            try:
                new[name] = policy.upgrade_text(name, (rules / name).read_text(), yamledit.put,
                                                  yamledit.remove)
            except (yamledit.EditError, policy.PolicyError) as e:
                raise CliError(f"Could not rewrite {name} ({e}). Nothing was changed. Change it by hand, by "
                               "pull request.") from e
        with tempfile.TemporaryDirectory() as tmp:      # the rewritten rules must load before any file changes
            shutil.copytree(rules, tmp, dirs_exist_ok=True)
            for name, text in new.items():
                (Path(tmp) / name).write_text(text)
            try:
                policy.load(tmp)
            except policy.PolicyError as e:
                raise CliError(f"The rewritten rules do not load ({e}). Nothing was changed. Change the files "
                               "by hand, by pull request.") from e
        for name, text in new.items():
            (rules / name).write_text(text)
        _out(f"Rules: rewrote {_names(older)} in {local.DIR}/ in format {fmt}. Nothing was committed. Open a "
             "pull request with the change: Mandately reads your rules from main, and reads the older format "
             "until it merges.")
    epic = playbook_rename(rules) if epic else None      # after the format rewrite: it may have changed the file
    if epic:
        _loads_renamed(rules, epic[1])
        (rules / playbooks.FILE).write_text(epic[1])
        if "epic" in epic[2]:
            _out(f"Rules: renamed the playbook `feature` to `epic` in {local.DIR}/{playbooks.FILE}: the playbook, "
                 "its stages and its rework line, comments kept. The kind of work `feature` keeps its name. "
                 "Nothing was committed. Open a pull request with the change.")
        if "projects" in epic[2]:
            _out(f"Rules: wrote `stages` as `projects` in {local.DIR}/{playbooks.FILE}: the same 3 stages as a "
                 "path, each turning on what it did. Nothing was committed. Open a pull request with the change, "
                 "and change any stage's exit words or who says them in the same one.")
    whens = ship_when(rules) if whens else None      # after the format rewrite: it may have changed the file
    if whens:
        _loads_renamed(rules, whens[1], SHIP, "rewritten")
        (rules / SHIP).write_text(whens[1])
        _out(f"Rules: wrote the `when` of {whens[2]} {'row' if whens[2] == 1 else 'rows'} in {local.DIR}/{SHIP} as "
             "a list, comments kept. The Shipper reads the same rows as before. Nothing was committed. Open a pull "
             "request with the change.")
    if writes:
        (rules / local.CONNECTIONS).write_text(writes[1])
        _out(f"Rules: wrote the board's `writes` in {local.CONNECTIONS} as {each}, each set to true. The watch "
             "does the same as before. Nothing was committed. Open a pull request with the change, and turn off "
             "any you want off in the same one.")
    rows = notify_rows(rules) if rows else None      # after the board's writes: the same file
    if rows:
        (rules / local.CONNECTIONS).write_text(rows[1])
        _out(f"Rules: wrote {rows[2]} notice {'rule' if rows[2] == 1 else 'rules'} in {local.CONNECTIONS} as rows, "
             "`when` and `then`, comments kept. They push and hold as before. Nothing was committed. Open a pull "
             "request with the change.")
    return 0


def _postgres(state: Path) -> dict:
    """The Postgres ledger at $MANDATELY_LEDGER_URL, read without creating or migrating it: its schema (None for no
    ledger yet), that schema as a number, and whether the state folder's SQLite file waits to be copied into it."""
    from mandately.adapters import postgres
    from mandately.cli import local
    from mandately.core import ledger as core_ledger
    from mandately.core import migrations
    url = local.ledger_url()
    with local._PostgresErrors():
        schema = postgres.schema_of(url)
        n = migrations.version_of(schema) if schema is not None else None
        if schema is not None and (n is None or n > int(core_ledger.SCHEMA_VERSION)):
            raise local.CliError(core_ledger.newer_message("Postgres", schema))
        # an older ledger is known to be empty only once it is migrated: --apply copies after the migration if it is
        copy = local.ledger_file(state).is_file() and schema in (None, core_ledger.SCHEMA_VERSION)
        if copy and schema is not None:         # a current ledger opens without a write
            led = postgres.PostgresLedger(url)
            try:
                copy = not led.marks(local.COPIED) and postgres.empty(led)
            finally:
                led.close()
    return {"schema": schema, "n": n, "copy": copy}


COMMANDS = {"upgrade": cmd_upgrade}
