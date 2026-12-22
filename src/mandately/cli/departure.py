# SPDX-License-Identifier: BUSL-1.1
"""`mand departure`: the schedule's `departure` job (STK-3227). One ask about the control issue, on its own sub-issue
and assigned to one person who holds `ship`, naming the merged work that waits for one (core.shipper `depart`), so
nobody has to remember it; its reply, `ship all`, ships what waits when it is said (STK-3326). It names the work
whose class ships alone and whose merged code waits for a deploy too (core.shipper `alone`, STK-4180). It asks as the
watch's own ship asks do: with the board's `asks` and `shipping` writes on, a git connection that deploys, and outside
the watch week and the wait for `adopt` (core.writing `outside`); else it says why and posts nothing. A job of its
own, not the watch's pass, so the schedule gives it a time of day, which a `with: watch` job has not. `cli/__init__.py`
only registers it."""
from __future__ import annotations

from datetime import datetime, timezone

from mandately.cli.common import _err, _ledger, _out, _root, _rules, _state
from mandately.cli.local import CliError
from mandately.core.lines import and_list


def cmd_departure(args) -> int:
    from mandately.cli import local
    from mandately.core import control, shipper, watch, writing
    root = _root(args)
    policy, rules = _rules(args, root)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, state = _ledger(args, root, whole=True)  # read whole once, as the watch's pass (STK-6140)
    conns = local.load_connections(rules)
    writes = local.board_writes(conns)
    if not (writes.asks and writes.shipping):
        _out("The board's asks or shipping writes are off in connections.yml, so no departure ask is posted.")
        return 0
    board, forge = local.connect(conns, local.git_access(root, state), watch=True)  # its two writes, checked above
    watch._wire(board, forge, policy)       # the rules' signature and the forge's links, as the watch's pass has them
    if not shipper.may_ship(forge):
        _out("Your git connection starts no deploy, so a `ship` would do nothing. No departure ask is posted.")
        return 0
    issue = control.resolve((conns.get("board") or {}).get("control"), ledger, board)
    gate = writing.outside(policy, writes, control.levers(issue, ledger), ledger, local.board_adopt(conns), board)
    if issue is not None and not (gate.may("asks") and gate.may("shipping")):  # as the watch's own ship asks
        _out(f"No departure ask is posted on {issue}: {gate.verdict('asks')[1]}.")
        return 0
    if issue is None:
        if shipper.waiting(policy, ledger, forge):
            raise CliError("Merged work waits for a `ship`, and there is no control issue to ask on. Name it in "
                           "connections.yml as `board.control`.")
        _out("Nothing merged waits for a `ship`. No ask is posted.")
        return 0
    got = shipper.depart(issue, forge, policy, ledger, datetime.now(timezone.utc),
                         lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, policy, a,
                                                                          ledger), board=board)
    names = and_list(got.named)
    on = got.on or issue                    # a train's own issue (the train tables), else the control issue
    if got.moved:
        _out(f"The departure's earlier ask on {issue}, naming {and_list(got.moved)}, is closed: " +
                 ("its reply named their keys, and a new one's is `ship all`." if got.named else
                  "nothing waits for a `ship` any more."))
    if not got.named:
        _out("Nothing merged waits for a `ship`. No ask is posted.")
    elif got.waits:
        _out(f"Waiting for a `ship`: {names}. {got.waits} The watch posts the ask on "
             f"{next(iter(got.trains.values()), issue)} once they passed.")
    elif got.stands:
        _out(f"Waiting for a `ship`: {names}. The departure's ask on {on} is still open, and its `ship all` "
             "ships what waits when it is answered, so no second one is posted.")
    elif got.failed:
        for line in got.failed:
            _err(f"{line}. The watch's next pass posts it.")
    elif got.asked:
        _out(f"Asked for a `ship` on {on}: {names}.")
    if got.alone:                           # its class ships with no word, so it rides only a deploy a `ship` starts
        _out(f"Merged code that ships alone waits for a deploy: {and_list(got.alone)}. It rides the next deploy "
             "a `ship` starts.")
    return 0


COMMANDS = {"departure": cmd_departure}
