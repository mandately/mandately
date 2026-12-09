# SPDX-License-Identifier: BUSL-1.1
"""`mand preflight`: the schedule's job, on the team's own machine, that runs the commands the Shipper asks for before a
deploy starts (ship.yml `preflight.runs`, core.shipper `_preflights`, STK-3458). The watch runs where it reaches
neither the team's stack nor its cloud credentials; a schedule job runs in the rules' checkout with that machine's,
so the Shipper asks by a ledger mark (`preflight:<row>:<unit>:<word>`), this job runs the row's command and writes the
answer on the mark, and the Shipper reads it on its next pass. The control plane ran its stale path smoke refresh in
its own process on the dev box (its tools/shipper.py:2896-2920 preflight).

It opens the rules and the ledger as every verb does (`common._rules`, `common._ledger`): the rules as merged on main,
read from the checkout it runs in, and the ledger at $MANDATELY_LEDGER_URL, which `mand up` writes into Mandately's
tokens file for the stack's own ledger, or the SQLite file in the state folder.

One pass: each mark with no `finished`, oldest first. Its row is found by name in the rules (a mark whose row is gone
is answered as a failure saying so, and nothing runs). `started` is written first, then the row's command runs with no
shell in the checkout, with this process's environment and MANDATELY_REPO, MANDATELY_SHA and MANDATELY_WORKFLOW, for
at most `limit_s` seconds (past it, the command and what it started are stopped, and the answer says so); then
`finished`, `exit` (none when it did not run to its end) and `said`, its last lines with anything shaped like a secret
taken out (core.queue `tail`). One paid run per ask: a mark with `started` and no `finished`, left by a pass that
stopped mid-run, is answered as a failure and never run again. It exits 0 when it ran nothing or each run ended, and
prints one line per run. `cli/__init__.py` only registers it."""
from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from mandately.cli.common import _ledger, _out, _root, _rules, _state
from mandately.cli.local import CliError


def options(verb, rules_opts) -> None:
    rules_opts(verb("preflight"))


def cmd_preflight(args) -> int:
    from mandately.cli import local
    root = _root(args)
    policy, _ = _rules(args, root)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, _ = _ledger(args, root)
    for line in run_asked(ledger, policy, root):
        _out(line)
    return 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _seconds(n: int) -> str:
    return f"{n} second{'' if n == 1 else 's'}"


def run(argv: list[str], cwd: Path, env: dict[str, str], limit: int) -> tuple[int | None, str, bool]:
    """The command `argv`, run with no shell in `cwd`: (its exit, or None when it could not start or ran past `limit`
    seconds; what it printed, both streams; whether it ran past the limit). Past it, the command and every process it
    started are stopped."""
    try:
        p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    except OSError as e:
        return None, f"The command could not start: {e}", False
    try:
        out, _ = p.communicate(timeout=limit)
        return p.returncode, out or "", False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)    # its own session: what it started goes with it
        except ProcessLookupError:
            pass
        out, _ = p.communicate()
        return None, out or "", True


def run_asked(ledger, policy, root: Path, clock: Callable[[], datetime] = _now, runner=run) -> list[str]:
    """One pass over the Shipper's requests: each run and its answer written on its mark, oldest first. One line per
    request answered."""
    from mandately.core import queue, shipper
    rows = {r["name"]: r for r in (policy.ship or {}).get("runs") or []}
    asked = []
    for ref, raw in ledger.marks(shipper.PREFLIGHT).items():
        try:
            m = json.loads(raw)
            asked.append((str(m.get("asked") or ""), ref, m))
        except ValueError:
            continue
    out = []
    for _, ref, m in sorted(asked):
        if m.get("finished"):
            continue
        what = f"{m.get('name')} for {m.get('unit')} at {str(m.get('sha') or '')[:7]}"
        row = rows.get(str(m.get("name")))
        if m.get("started"):
            said = ("Its run did not finish: the machine's mand preflight stopped while it ran. It is not run again, so "
                    "nothing is paid twice.")
            out.append(f"{what}: its earlier run did not finish, so it is not run again.")
        elif row is None:
            said = f"Your rules' ship.yml has no preflight run `{m.get('name')}` any more, so nothing ran."
            out.append(f"{what}: not run, as your rules' ship.yml has no preflight run of that name any more.")
        else:
            now_raw = ledger.marks(ref).get(ref)            # read again right before it starts: one run per ask
            if now_raw is None or json.loads(now_raw).get("started"):
                continue
            m["started"] = clock().isoformat()
            ledger.set_mark(ref, json.dumps(m))
            env = {**os.environ, "MANDATELY_REPO": str(m.get("repo") or ""), "MANDATELY_SHA": str(m.get("sha") or ""),
                   "MANDATELY_WORKFLOW": str(m.get("workflow") or "")}
            code, printed, late = runner(shlex.split(row["run"]), root, env, row["limit_s"])
            if late:
                printed += f"\nIt ran past its limit of {_seconds(row['limit_s'])}, so Mandately stopped it."
                out.append(f"{what}: stopped at its limit of {_seconds(row['limit_s'])}.")
            else:
                out.append(f"{what}: done." if code == 0 else f"{what}: failed, exit {code}." if code is not None
                           else f"{what}: failed, the command could not start.")
            m.update(exit=code)
            said = printed
        m.update(finished=clock().isoformat(), said=queue.tail(said))
        m.setdefault("exit", None)
        if ledger.marks(ref).get(ref) is not None:          # the Shipper may have stopped waiting meanwhile
            ledger.set_mark(ref, json.dumps(m))
    return out


COMMANDS = {"preflight": cmd_preflight}
