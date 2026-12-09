# SPDX-License-Identifier: BUSL-1.1
"""`mand retention`, `mand export` and `mand verify`: how long the ledger keeps a closed row, and the signed copy of it
an auditor checks (core.retention, evidence.export). `mand leaks`: the leak check over your agents' transcripts and run
output (evidence.leaks), each scan kept as a mark the stack's page reads (evidence.leaks `SCAN`). `mand training`: one
person's training record, a `literacy` row (core.metrics.literacy); a renewal closes the record it replaces, so
retention can remove it (STK-3012); Record's Add a record writes the same rows through `train` (STK-4500).
`cli/__init__.py` only registers them."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from mandately.cli.common import _day, _ledger, _out, _root, _rules, _state, _unit, _when
from mandately.cli.local import CliError


def options(verb, rules_opts) -> None:
    p = verb("retention")
    p.add_argument("--apply", action="store_true",
                   help="remove the rows listed, and record each removal on the ledger (default: list only)")
    rules_opts(p)

    p = verb("export")
    p.add_argument("folder", help="a new folder for the export")
    p.add_argument("--key", required=True, metavar="PATH",
                   help="your team's signing key, as ssh-keygen reads it; it is only passed to ssh-keygen")
    p.add_argument("--signer", required=True, metavar="NAME",
                   help="who signs, as named in the allowed signers file your auditor holds")
    rules_opts(p)

    p = verb("verify")
    p.add_argument("folder", help="the export's folder")
    p.add_argument("--allowed-signers", required=True, metavar="FILE",
                   help="the allowed signers file with your team's published key (ssh-keygen's format)")

    p = verb("leaks")
    p.add_argument("paths", nargs="*", metavar="PATH",
                   help="the files and folders to read (default: `scan` in your keys.yml)")
    p.add_argument("--again", action="store_true",
                   help="read every file from its start, not from where the last check stopped")
    rules_opts(p)

    p = verb("training")
    p.add_argument("person", help="who was trained, as your people.yml names them")
    p.add_argument("topic", help="what the training covered, in quotes when it has spaces")
    p.add_argument("--evidence", required=True, metavar="REF",
                   help="where the proof is: a certificate's number, a document's path")
    p.add_argument("--on", metavar="DATE", help="the day it was done, like 2026-11-16 (default: today)")
    p.add_argument("--valid-until", metavar="DATE",
                   help="the day it lapses, as your team sets it (default: it stays current)")
    rules_opts(p)


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def cmd_retention(args) -> int:
    from mandately.cli import local
    from mandately.core import retention
    root = _root(args)
    policy, _ = _rules(args, root)
    if not policy.retention:
        _out("Your rules keep every row: lifecycle.yml sets no retention period.")
        return 0
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, _ = _ledger(args, root)
    due = retention.due(policy, ledger)
    if not due:
        _out("No closed row is past its retention period. Nothing to remove.")
        return 0
    if args.apply:
        try:
            due = retention.apply(policy, ledger)
        except ValueError as e:
            raise CliError(f"The ledger's chain does not hold ({e}). Nothing was removed: removing entries now "
                           "could hide where it broke.") from e
    for r in due:
        _out(f"  {_unit(r.row_id)} ({r.kind}), closed {_day(r.closed)}: past {r.days} days")
    if not args.apply:
        _out(f"{_n(len(due), 'row is', 'rows are')} past the retention period. To remove them, run "
             "mand retention --apply. Each removal is recorded on the ledger.")
        return 0
    from mandately.core import migrations
    from mandately.evidence import chain
    gone = sum(len(r.seqs) for r in due)
    _out(f"Removed {_n(len(due), 'row', 'rows')} and {_n(gone, 'transition', 'transitions')}. Each removal is "
         "recorded on the ledger.")
    problems = chain.verify(ledger.chain(), refill=migrations.fill)
    if problems:
        raise CliError(f"The ledger's chain does not hold after the removal ({problems[0]}).")
    _out("The chain still holds.")
    return 0


def cmd_export(args) -> int:
    from mandately.cli import local
    from mandately.evidence import export
    root = _root(args)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, _ = _ledger(args, root)
    folder = Path(args.folder).expanduser()
    try:
        m = export.write(ledger, folder, args.signer, key=Path(args.key).expanduser())
    except export.ExportError as e:
        raise CliError(str(e)) from e
    local.private(folder)
    _out(f"Exported {_n(m['rows'], 'row', 'rows')} and {_n(m['transitions'], 'transition', 'transitions')} to "
         f"{folder}, signed by {m['signer']}.")
    _out(f"To check it: mand verify {folder} --allowed-signers <file with your published key>")
    return 0


def cmd_verify(args) -> int:
    import json

    from mandately.evidence import export
    folder = Path(args.folder).expanduser()
    try:
        problems = export.verify(folder, Path(args.allowed_signers).expanduser())
    except export.ExportError as e:
        raise CliError(str(e)) from e
    if problems:
        _out(f"The export does not verify: {problems[0]}.")
        return 1
    m = json.loads((folder / export.MANIFEST).read_text())
    when = _day(datetime.fromisoformat(m["exported_at"]))
    _out(f"The export verifies: signed by {m['signer']}, {_n(m['rows'], 'row', 'rows')} and "
         f"{_n(m['transitions'], 'transition', 'transitions')}, exported {when}.")
    return 0


def cmd_leaks(args) -> int:
    import json

    from mandately.cli import local
    from mandately.evidence import leaks
    root = _root(args)
    paths = args.paths
    if not paths:
        policy, rules = _rules(args, root)
        paths = list(local.load_keys(rules, policy).scan)
    if not paths:
        _out("Your keys.yml names nothing to read (`scan`), so nothing was read.")
        return 0
    ledger, _ = _ledger(args, root)
    seen = {} if args.again else {k.removeprefix(leaks.MARK): json.loads(v)
                                  for k, v in ledger.marks(leaks.MARK).items()}
    found, read = leaks.scan(paths, seen)
    for f, at in read.items():
        if seen.get(f) != at:
            ledger.set_mark(leaks.MARK + f, json.dumps(at, sort_keys=True))
    ledger.set_mark(leaks.SCAN, json.dumps(leaks.kept(found, read, datetime.now(timezone.utc), args.again),
                                           sort_keys=True))     # what the page reads of it (core.reads `readings`)
    for x in found:
        _out(f"  {x.kind} in {x.where}")
    files = _n(len(read), "file", "files")
    if not found:
        _out(f"No credential found in what was added to {files}.")
        return 0
    _out(f"Found {_n(len(found), 'credential', 'credentials')} in {files}. Rotate each one, then remove it "
         "from the file. The next check names only what is new.")
    return 1


def cmd_training(args) -> int:
    root = _root(args)
    policy, _ = _rules(args, root)
    person, topic = policy.person(args.person.strip()), " ".join(args.topic.split())
    if not person or not topic:
        raise CliError("Name the person and the topic.", 2)
    at = _when(args.on) if args.on else datetime.now(timezone.utc).replace(hour=0, minute=0, second=0,
                                                                                 microsecond=0)
    until = _when(args.valid_until) if args.valid_until else None
    if until is not None and until <= at:
        raise CliError("--valid-until is on or before the day the training was done. Give a later day.", 2)
    ledger, _ = _ledger(args, root)
    for line in train(policy, ledger, person, topic, args.evidence, at, until):
        _out(line)
    return 0


def train(policy, ledger, person: str, topic: str, evidence: str, at: datetime, until: datetime | None,
          actor: str = "mandately", actor_type: str = "bot") -> list[str]:
    """Record `person`'s training on `topic` done on `at`, valid until `until` (None: it stays current), as `actor`:
    a `literacy` row, and each record of the same person and topic before the latest closed on the day the latest was
    done (`literacy.replaced`). `mand training` records it as Mandately; Record's Add a record as the person who adds
    it (cli/record.py `api_training`), the same rows. Returns what it did, in the command's words."""
    from mandately.core.ledger import Row, Transition
    from mandately.core.metrics import _date
    data = {"person": person, "topic": topic, "date": at.isoformat(), "evidence": evidence,
            "valid_until": until.date().isoformat() if until else None}
    rid = f"literacy:{person}:{topic}:{at.date().isoformat()}"
    ledger.put(Row(id=rid, kind="literacy", state="recorded", opened=at, updated=at, data=data))
    ledger.record(Transition(rid, at, "recorded", actor, actor_type, event=rid, rule="literacy.recorded",
                             reason=f"{person}'s training on {topic}, evidence {evidence}"))
    # Per person and topic the latest record counts (core.metrics.literacy); each one before it closes on the day the
    # latest was done, so retention removes it once its period has passed.
    same = [r for r in ledger.rows(kind="literacy")
            if policy.person(str((r.data or {}).get("person") or "")) == person
            and str((r.data or {}).get("topic") or "") == topic and _date((r.data or {}).get("date")) is not None]
    latest = max(same, key=lambda r: _date(r.data["date"]))
    replaced = []
    for r in same:
        if r.id != latest.id and r.closed is None:
            when = _date(latest.data["date"])
            frm, r.state, r.closed, r.updated, r.outcome = r.state, "replaced", when, when, "replaced"
            ledger.put(r)
            ledger.record(Transition(r.id, when, "replaced", actor, actor_type, from_state=frm,
                                     event=f"{latest.id}#replaces", rule="literacy.replaced",
                                     reason=f"replaced by the record of {_day(when)}"))
            replaced.append(_date(r.data["date"]))
    valid = f"valid until {_day(until)}" if until else "with no end date"
    said = [f"Recorded {person}'s training on {topic}, done {_day(at)}, {valid}."]
    if latest.id != rid:
        said.append(f"A later record, of {_day(_date(latest.data['date']))}, counts for {person} on {topic}.")
    said += [f"It replaces the record of {_day(d)}." for d in sorted(replaced)]
    return said


COMMANDS = {"retention": cmd_retention, "export": cmd_export, "verify": cmd_verify, "leaks": cmd_leaks,
            "training": cmd_training}
