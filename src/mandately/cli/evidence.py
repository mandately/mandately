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
    from mandately.core import training
    for line in training.train(policy, ledger, person, topic, args.evidence, at, until):
        _out(line)
    return 0


COMMANDS = {"retention": cmd_retention, "export": cmd_export, "verify": cmd_verify, "leaks": cmd_leaks,
            "training": cmd_training}
