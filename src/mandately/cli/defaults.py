# SPDX-License-Identifier: BUSL-1.1
"""`mand defaults`: the numbers your rules need, read from your own ledger (core.defaults, STK-3228): each appetite,
time limit, capacity, the ship cadence and standing work, with its evidence. Reads only; with `--propose`, one rules
pull request through the git connection, each file edited keeping its comments (`edits`, cli/yamledit), while no
earlier one is open. The schedule's monthly `defaults` job runs it with `--propose`. `cli/__init__.py` only registers
it."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import yaml

from mandately.cli.common import _err, _ledger, _out, _root, _rules, _state, _when
from mandately.cli.local import CliError
from mandately.core.yamlio import yaml_load


def options(verb, rules_opts) -> None:
    p = verb("defaults")
    p.add_argument("--since", metavar="DATE", help="read from this date, like 2026-08-01 (default: the last 90 days)")
    p.add_argument("--propose", action="store_true",
                   help="open the numbers that differ from your rules as one pull request on your rules' repository")
    rules_opts(p)


def texts(rules: Path) -> Callable[[str], str | None]:
    """A file of the rules by its path under .mandately/: the rules' own, else the default pack's; None for neither."""
    from mandately.core.policy import DEFAULT_PACK

    def text(path: str) -> str | None:
        for where in (Path(rules) / path, DEFAULT_PACK / path):
            if where.is_file():
                return where.read_text()
        return None
    return text


def edits(reading, text: Callable[[str], str | None]) -> dict[str, str]:
    """The files `reading` (core.defaults `Reading`) changes, {path under .mandately/: new text}, each edited from
    `text(path)` with its comments and every other line kept. A number whose key cannot be edited in its file is left
    out (`left_out` names it)."""
    from mandately.cli import yamledit
    out: dict[str, str] = {}

    def current(path: str) -> str | None:
        return out.get(path, text(path))

    standing = []
    for x in reading.changes:
        if x.kind == "standing work":
            standing.append(x)
            continue
        before = current(x.file)
        if before is None:
            continue
        try:
            if x.kind == "time limit":
                spec = (yaml_load(before) or {})[x.key[0]]["states"][x.key[2]]
                after = yamledit.set_value(before, x.key[:3], {**spec, "timeout_h": x.proposed})
            elif x.kind == "capacity":
                after = _role(x.file, before, x.proposed)
            elif x.kind == "ship cadence":
                after = _departure(before, x.proposed)
            else:
                after = yamledit.put(before, x.key, x.proposed)
        except (yamledit.EditError, KeyError, TypeError, ValueError, yaml.YAMLError):
            continue
        out[x.file] = after
    before = current("classes.yml") if standing else None
    if before is not None:
        try:
            have = (yaml_load(before) or {}).get("standing") or []
            out["classes.yml"] = yamledit.put(before, "standing", [*have, *((dict(x.proposed), x.note)
                                                                           for x in standing)], after="labels")
        except (yamledit.EditError, yaml.YAMLError, AttributeError, TypeError):
            pass
    return out


def left_out(reading, files: dict[str, str]) -> list:
    """The numbers that would change and whose file is not among `files`: their key could not be edited there."""
    return [x for x in reading.changes if x.file not in files]


def _role(file: str, text: str, capacity: int) -> str:
    """A role file with its front matter's `capacity` set, after its `zone`, `model` or `identity`; checked as the
    register reads it."""
    from mandately.cli import yamledit
    from mandately.core import roles
    m = roles.FRONT.match(text.replace("\r\n", "\n"))
    if not m:
        raise ValueError(f"{file}: no block between two `---` lines")
    head = yaml_load(m["head"]) or {}
    after = next((k for k in ("zone", "model", "identity") if k in head), None)
    new = yamledit.put(m["head"] + "\n", "capacity", capacity, after=after).rstrip("\n")
    out = f"---\n{new}\n---\n{m['body']}"
    roles.parse(file, out)
    return out


DEPARTURE = {"every": "day", "at": "18:30", "run": "mand departure"}    # the default pack's job, for rules without one


def _departure(text: str, every: str) -> str:
    """schedule.yml with the `departure` job at `every` (a weekly one on friday, a monthly one on day 1), or the job
    added as the default pack writes it."""
    from mandately.cli import yamledit
    from mandately.core import schedule
    jobs = (yaml_load(text) or {}).get("jobs") or {}
    job = jobs.get("departure")
    day = {"week": "friday", "month": 1}.get(every)
    if not isinstance(job, dict):
        out = yamledit.put(text, ("jobs", "departure"), {**DEPARTURE, "every": every, **({"day": day} if day else {})})
    else:
        out = yamledit.set_value(text, ("jobs", "departure", "every"), every)
        if day is None and "day" in job:
            out = yamledit.remove(out, ("jobs", "departure", "day"))
        elif day is not None and str(job.get("day", "")) != str(day):
            out = yamledit.put(out, ("jobs", "departure", "day"), day, after="every")
    schedule.parse(out)
    return out


def left_line(x) -> str:
    """A number `left_out` names, as `mand defaults` and `mand adopt --preview` print it."""
    return f"Left out: {x.name}. Its key could not be changed in {x.path}; change it by hand."


def closing(n: int) -> str:
    """The line after a reading that opens nothing, for `n` numbers that differ from the rules and can be edited."""
    return ("Your rules say what your ledger shows." if not n else
            f"{n} number{'' if n == 1 else 's'} differ{'s' if n == 1 else ''} from your rules. Run "
            "`mand defaults --propose` to open them as one pull request.")


def _say(reading) -> list[str]:
    from mandately.core import defaults as core
    out = [f"Your ledger from {core._when(reading.since)} to {core._when(reading.until)}, read for the numbers your "
           "rules need."]
    kind = None
    for x in reading.numbers:
        if x.kind != kind:
            kind = x.kind
            out.append(f"\n{kind[0].upper()}{kind[1:]}")
        out.append(f"  {core.line(x)}")
    if not any(x.kind == "standing work" for x in reading.numbers):
        out.append(f"\nStanding work\n  No issue that stays open got runs in {core.STANDING_WEEKS} or more weeks.")
    return out


def cmd_defaults(args) -> int:
    from mandately.cli import local
    from mandately.core import defaults as core
    root = _root(args)
    policy, rules = _rules(args, root)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, state = _ledger(args, root)
    now = datetime.now(timezone.utc)
    since = _when(args.since) if args.since else core.since_default(now)
    if since >= now:
        raise CliError(f"{args.since} is not in the past. Name a date before today.", 2)
    text = texts(rules)
    reading = core.read(policy, ledger, local.roles(root, args.unmerged), since, now, text("schedule.yml"))
    for line in _say(reading):
        _out(line)
    files = edits(reading, text)
    for x in left_out(reading, files):
        _err(left_line(x))
    if not args.propose:
        _out(f"\n{closing(len(reading.changes) - len(left_out(reading, files)))}")
        return 0
    conns = local.load_connections(rules)
    _, forge = local.connect(conns, local.git_access(root, state))
    repo = None if args.unmerged else local.github_repo(root)
    got = core.propose(reading, files, policy, ledger, forge, repo, now)
    if got.stands is not None:
        d = got.stands.data
        _out(f"\nYour defaults proposal {d.get('pull_request') or d.get('branch')} is still open, so no second one "
             "is opened. Merge or close it, and the next reading proposes again.")
    elif not files:
        _out("\nYour rules say what your ledger shows. No pull request is opened.")
    elif got.cannot is not None:
        raise CliError(f"Nothing was opened: {got.cannot}.")
    else:
        pr = got.opened or {}
        _out(f"\nProposed {pr.get('url') or pr.get('ref') or pr.get('branch')}: {core.title(reading)}. "
             + ("It merges on the owner's go." if policy.sensitive([f"{core.DIR}/{p}" for p in files])
                else "Your merge check decides the merge."))
    return 0


COMMANDS = {"defaults": cmd_defaults}
