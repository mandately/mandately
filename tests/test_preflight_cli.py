"""`mand preflight` (STK-3458): the schedule's job on the team's own machine that runs the preflight commands the
Shipper asks for before a deploy (ship.yml `preflight.runs`). Each request is a ledger mark the Shipper wrote; the verb
runs the row's command, with no shell, in the rules' checkout, for at most the row's `limit_s`, and writes when it
started and finished, its exit and its last lines on the mark, which the Shipper reads on its next pass. One paid run
per ask: a mark that was started and never finished is answered as a failure, never run again. No test touches the
network."""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from datetime import timedelta
from pathlib import Path

from mandately.cli import preflight
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from fake_http import T0

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
REF = "preflight:path-smoke:wx/api:b:6"


def rules(tmp_path: Path, run: str = "sh say.sh", limit_s: int = 60) -> tuple[Path, policy.PolicySet]:
    """A rules checkout (`root`) with one preflight run, `path-smoke`, whose command is `run`."""
    root = tmp_path / "repo"
    d = root / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  ship: [ann]\n")
    (d / "ship.yml").write_text(f"preflight:\n  runs:\n    - {{name: path-smoke, run: '{run}', limit_s: {limit_s}, "
                                "wait_min: 40, usd: 0.25}\n")
    return root, policy.load(d)


def asked(led, name: str = "path-smoke", **more) -> None:
    led.set_mark(f"preflight:{name}:wx/api:b:6", json.dumps({
        "name": name, "repo": "wx/api", "unit": "wx/api", "sha": "1" * 40, "workflow": "deploy.yml",
        "asked": T0.isoformat(), "word": "b:6", **more}))


def mark(led, ref: str = REF) -> dict:
    return json.loads(led.marks(ref)[ref])


def clock():
    times = iter(T0 + timedelta(minutes=n) for n in range(100))
    return lambda: next(times)


def test_it_runs_the_asked_command_in_the_checkout_and_writes_its_exit_and_last_lines(tmp_path):
    root, pol = rules(tmp_path)
    (root / "say.sh").write_text('echo "first"\necho "$MANDATELY_REPO $MANDATELY_SHA $MANDATELY_WORKFLOW"\n'
                                 'echo "token ghp_abcdefghijklmnopqrstuvwxyz0123456789"\necho "the smoke is red" >&2\n'
                                 'exit 3\n')
    led = SQLiteLedger()
    asked(led)
    assert preflight.run_asked(led, pol, root, clock()) == [f"path-smoke for wx/api at 1111111: failed, exit 3."]
    m = mark(led)
    assert (m["started"], m["finished"], m["exit"]) == (T0.isoformat(), (T0 + timedelta(minutes=1)).isoformat(), 3)
    assert m["said"].splitlines()[1] == f"wx/api {'1' * 40} deploy.yml" and m["said"].endswith("the smoke is red")
    assert "ghp_abcdefghijklmnopqrstuvwxyz0123456789" not in m["said"]       # the tail takes secrets out
    assert m["name"] == "path-smoke" and m["asked"] == T0.isoformat()        # the request as the Shipper wrote it
    assert preflight.run_asked(led, pol, root, clock()) == []                # answered: never run again

    (root / "say.sh").write_text('echo "path smoke fresh: green=true"\n')
    led = SQLiteLedger()
    asked(led)
    assert preflight.run_asked(led, pol, root, clock()) == ["path-smoke for wx/api at 1111111: done."]
    assert (mark(led)["exit"], mark(led)["said"]) == (0, "path smoke fresh: green=true")


def test_a_command_that_runs_past_its_limit_is_stopped_and_answered_as_a_failure(tmp_path):
    root, pol = rules(tmp_path, run="sh slow.sh", limit_s=1)
    (root / "slow.sh").write_text('echo "refreshing"\nsleep 30\necho "never"\n')
    led = SQLiteLedger()
    asked(led)
    began = time.monotonic()
    assert preflight.run_asked(led, pol, root, clock()) == [
        "path-smoke for wx/api at 1111111: stopped at its limit of 1 second."]
    assert time.monotonic() - began < 10
    m = mark(led)
    assert m["exit"] is None and m["said"] == "refreshing\nIt ran past its limit of 1 second, so Mandately stopped it."


def test_a_request_whose_row_is_gone_from_the_rules_is_answered_as_a_failure_and_runs_nothing(tmp_path):
    root, pol = rules(tmp_path, run="touch ran")
    led = SQLiteLedger()
    asked(led, "renamed")
    ref = "preflight:renamed:wx/api:b:6"
    assert preflight.run_asked(led, pol, root, clock()) == [
        "renamed for wx/api at 1111111: not run, as your rules' ship.yml has no preflight run of that name any more."]
    m = mark(led, ref)
    assert m["exit"] is None and m["finished"] and not (root / "ran").exists()
    assert m["said"] == "Your rules' ship.yml has no preflight run `renamed` any more, so nothing ran."


def test_a_request_that_was_started_and_never_finished_is_never_run_again(tmp_path):
    """One paid run per ask: a pass that stopped mid-run (the machine restarted) leaves `started` and no `finished`."""
    root, pol = rules(tmp_path, run="touch ran")
    led = SQLiteLedger()
    asked(led, started=T0.isoformat())
    assert preflight.run_asked(led, pol, root, clock()) == [
        "path-smoke for wx/api at 1111111: its earlier run did not finish, so it is not run again."]
    m = mark(led)
    assert m["exit"] is None and m["finished"] and not (root / "ran").exists()
    assert m["said"] == ("Its run did not finish: the machine's mand preflight stopped while it ran. It is not run "
                         "again, so nothing is paid twice.")


def test_it_runs_nothing_without_a_request_and_leaves_an_answered_one_alone(tmp_path):
    root, pol = rules(tmp_path, run="touch ran")
    led = SQLiteLedger()
    assert preflight.run_asked(led, pol, root, clock()) == []
    asked(led, started=T0.isoformat(), finished=T0.isoformat(), exit=0, said="done")
    assert preflight.run_asked(led, pol, root, clock()) == [] and not (root / "ran").exists()
    assert mark(led)["said"] == "done"


def test_mand_preflight_opens_the_rules_and_the_ledger_and_prints_one_line_a_run(tmp_path, monkeypatch, capsys):
    from mandately import cli
    from mandately.cli import local
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    root, _ = rules(tmp_path)
    (root / "say.sh").write_text('echo "path smoke fresh: green=true"\n')
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    led = SQLiteLedger(local.private(local.state_dir(root) / "rehearsal") / "ledger.db")
    asked(led)
    led.db.close()
    assert cli.main(["-C", str(root), "preflight", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == "path-smoke for wx/api at 1111111: done."
    led = SQLiteLedger(local.state_dir(root) / "rehearsal" / "ledger.db")
    assert mark(led)["exit"] == 0
    assert cli.main(["-C", str(root), "preflight", "--unmerged"]) == 0
    assert capsys.readouterr().out == ""                                    # nothing asked: a quiet minute

