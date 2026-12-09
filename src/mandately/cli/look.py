# SPDX-License-Identifier: BUSL-1.1
"""A look on the stack's page, and `mand look` (STK-4844): one look's kit (core.look_kit), opened from its ask in the
Inbox at `/looks/<key>`, `<key>` the issue the look is on. The kit is the same for anyone: a person answering the look,
and a person's deputy, which reads it through `mand look` and answers `ok` or `changes: ...` on the board as its person
would (core.deputies).

Its calls (cli/page.py): `/api/look?key=WX-7` is the latest look on WX-7 or a sub-issue of it, an open one first, or the
one `ask=` names: its kit (core.look_kit `kit`), its replies as the Inbox gives them (each a word kept as the person,
through `/api/word`), and the other looks on the issue. `/api/look-frame?key=&ask=&name=` is one frame or frame before,
as a data address the page's image shows; `/api/look-compare?key=&ask=&name=` compares one frame with its frame before
pixel by pixel (core.pixels), and without `name=` every frame of it, with the look's result in one line: N frames
the same, K changed, M not compared and why (core.look_kit `result`). Each reads the board with the signed-in person's
own token (cli/signin.py `board_reader`), so they see the frames their board shows them, and keeps what it read for
that person's next call (core.look_kit `Frames`, one for each session, at most SESSIONS). Nothing here writes.

`mand look <key>` prints the same kit as text (core.look_kit `text`), from the stack's ledger (MANDATELY_LEDGER_URL) and
the board connection's token; `--frames <folder>` writes each frame and frame before there, and `--compare` compares
each frame with its frame before, as a look that says nothing should change always does, and ends with the look's
result in one line. `--json` prints the kit as the page reads it.

For a change here: it is held on tests/screens/test_look.py (the page, its frames and comparison, and the reply) and
tests/test_look_kit.py (the kit itself).
"""
from __future__ import annotations

import base64
import json
import re
import sys
from http import HTTPStatus
from pathlib import Path

from mandately.adapters.base import offers
from mandately.cli import page
from mandately.core import asks, commands, look_kit

SESSIONS = 16                   # the sessions whose frames the page keeps, the oldest dropped first


def _key(call) -> str:
    key = str(call.query.get("key", "")).strip().upper()
    if not re.fullmatch(commands.KEY, key):
        raise page.Refused(f"{key or 'That'} is no issue key. Name the issue as your board does, such as WX-7.")
    return key


def pick(key: str, ledger, ask: str | None = None):
    """The look on `key` that `ask` names, else its latest, an open one first; None when none was asked there."""
    found = look_kit.looks(key, ledger)
    return next((a for a in found if a.id == ask), None) if ask else (found[0] if found else None)


def _frames(call) -> look_kit.Frames | None:
    """The signed-in person's frames, read with their own token and kept for their next call."""
    pg, team = call.page, call.page.team
    if team.reader is None or call.session is None:
        return None
    kept = pg.kept.setdefault("look:frames", {})
    if call.sid not in kept:
        kept[call.sid] = look_kit.Frames(team.reader(call.session.token))
        while len(kept) > SESSIONS:
            kept.pop(next(iter(kept)))
    return kept[call.sid]


NONE = "No look was asked on {key}. A look is an agent's `test` ask, and its kit opens here from its row in the Inbox."


class NoLook(page.Refused):
    """No look was asked on the issue: the page draws it as its empty state."""


def _read(call, then=None):
    """(the look's kit, the issue's looks, what `then(ledger, look, kit, frames)` gave, read while the ledger is open)
    for a call; refused off the stack, NoLook without a look."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("A look is read from your ledger and your board, on your stack's page, where you sign in "
                           "with Multica. Here, mand admin shows your rules only.", HTTPStatus.NOT_FOUND)
    key, policy = _key(call), pg.team.rules()
    frames = _frames(call)
    with pg.opened() as led:
        ask = pick(key, led, call.query.get("ask") or None)
        if ask is None:
            raise NoLook(NONE.format(key=key), HTTPStatus.NOT_FOUND)
        try:
            kit = look_kit.kit(ask, policy, led, frames)
        except Exception as e:  # noqa: BLE001 - the board did not answer: the page says so and reads again later
            raise page.Refused(f"Your board did not give the look's frames ({type(e).__name__}). Read again in a "
                               "minute.", HTTPStatus.BAD_GATEWAY) from e
        others = [{"id": a.id, "since": a.opened.isoformat(), "open": a.closed is None, "word": a.data.get("word")}
                  for a in look_kit.looks(key, led)]
        got = then(led, ask, kit, frames) if then is not None else None
    return kit, others, got


def words(kit: dict) -> list[dict]:
    """The look's replies as the Inbox gives an agent's ask's (cli/inbox.py `_agent_ask`), the recommended first, then
    `hold`; a reply that ends in what the person fills in (`changes: <what to fix>`) names its blank (`fill`)."""
    a = kit["ask"]
    if not a["open"]:
        return []
    issue = a["issue"]
    out = []
    for r in sorted(a["replies"], key=lambda r: r != a["recommended"]):
        blank = asks.PLACEHOLDER.fullmatch(r)
        head = blank["head"].rstrip() if blank else r
        word = head.rstrip(":").rstrip()
        out.append({"word": word, "label": word[:1].upper() + word[1:], "issue": issue,
                    "text": head, "fill": r[len(blank["head"]):].strip() if blank else None,
                    "does": f"Your answer to {issue}'s look: {r}.", "primary": r == a["recommended"]})
    return out + [{"word": "hold", "label": "Hold", "issue": issue, "text": "hold", "fill": None,
                   "does": f"Nothing more moves on {issue} until a later word.", "primary": False}]


def api_look(call) -> dict:
    """GET /api/look?key=WX-7[&ask=<id>]: the look's kit (module docstring); with no look on the issue, `ask` None and
    `none` saying so, the page's empty state."""
    try:
        kit, others, _ = _read(call)
    except NoLook as e:
        return {"ask": None, "none": str(e), "as_of": call.page.keeper.clock().isoformat()}
    return {**kit, "words": words(kit), "right": asks.ANSWERS["test"], "looks": others,
            "rules": {"look": {"file": "lifecycle.yml", "key": "asks"}, "same": {"file": "core/asks.py", "key": "SAME_LINE"},
                      "before": {"file": "connections.yml", "key": "cloud.before"},
                      "measures": {"file": "connections.yml", "key": "cloud.grid"}},
            "as_of": call.page.keeper.clock().isoformat()}


def _pair(call) -> tuple[dict, bytes | None, bytes | None]:
    """(the frame `name=` names, its bytes, its frame before's bytes)."""
    name = str(call.query.get("name") or "")

    def pair(led, ask, kit, frames):
        f = next((f for f in kit["frames"] if f["name"] == name), None)
        if frames is None or f is None:
            raise page.Refused(f"The look holds no frame {name or 'of that name'}. Read the look again.",
                               HTTPStatus.NOT_FOUND)
        return (f, *look_kit.pair_bytes(kit, name, frames, ask, led))
    return _read(call, pair)[2]


def api_frame(call) -> dict:
    """GET /api/look-frame?key=&ask=&name=[&before=1]: one frame, or its frame before, as a data address."""
    f, now, before = _pair(call)
    got = before if call.query.get("before") else now
    if got is None:
        raise page.Refused("Your board did not give this frame.", HTTPStatus.NOT_FOUND)
    return {"name": f["before"] if call.query.get("before") else f["name"], "bytes": len(got),
            "src": "data:image/png;base64," + base64.b64encode(got).decode()}


def api_compare(call) -> dict:
    """GET /api/look-compare?key=&ask=&name=: the frame against its frame before, pixel by pixel (core.pixels). Without
    `name`, every frame of the look: {frames: {name: its comparison}, result} (core.look_kit `compare_all`, `result`),
    what the page reads at once where the look says nothing should change."""
    if not call.query.get("name"):
        def every(led, ask, kit, frames):
            if frames is None or kit.get("unread"):
                raise page.Refused(kit.get("unread") or "The look holds no frames to compare.", HTTPStatus.NOT_FOUND)
            return look_kit.pairs(kit, frames, ask, led)
        kit, _, paired = _read(call, every)
        got = look_kit.compare_all(paired)          # after the ledger closed: no connection waits on the comparison
        return {"frames": got, "result": look_kit.result(kit, got)}
    f, now, before = _pair(call)
    return {"name": f["name"], **look_kit.compared(now, before)}


# --- mand look --------------------------------------------------------------------------------------------------------
def cmd_look(args) -> int:
    from mandately.cli import local
    from mandately.cli.common import _err, _ledger, _root, _rules, _state
    from mandately.cli.local import CliError
    root = _root(args)
    policy, rules = _rules(args, root)
    if not local.has_ledger(_state(args, root)):
        raise CliError("A look is read from your stack's ledger, and this machine has none. Point MANDATELY_LEDGER_URL "
                       "at your stack's ledger.", 2)
    board, _ = local.connect({k: v for k, v in local.load_connections(rules).items() if k == "board"})
    ledger, _ = _ledger(args, root)
    try:
        key = args.issue.strip().upper()
        ask = pick(key, ledger, args.ask)
        if ask is None:
            raise CliError(f"No look was asked on {key}{' with that id' if args.ask else ''}.", 1)
        frames = look_kit.Frames(board) if offers(board, "issues") else None
        kit = look_kit.kit(ask, policy, ledger, frames)
        compare, saved = {}, {}
        if frames is not None and kit["frames"] and (args.compare or kit["ask"]["same"]):
            compare = look_kit.compare_all(look_kit.pairs(kit, frames, ask, ledger))
        for f in kit["frames"] if frames is not None and args.frames else []:
            now, before = look_kit.pair_bytes(kit, f["name"], frames, ask, ledger)
            if args.frames:
                out = Path(args.frames)
                out.mkdir(parents=True, exist_ok=True)
                for name, data in ((f["name"], now), (f["before"], before)):
                    if name and data is not None:
                        (out / name).write_bytes(data)
                        saved[name] = str(out / name)
    finally:
        ledger.db.close()
    if args.json:
        print(json.dumps({**kit, "compared": compare, "result": look_kit.result(kit, compare) if compare else None,
                          "saved": saved}, indent=1))
    else:
        sys.stdout.write(look_kit.text(kit, compare, saved))
    if kit.get("unread"):
        _err(kit["unread"])
    return 0


def options(verb, rules_opts) -> None:
    p = verb("look")
    p.add_argument("issue", help="the issue the look is on, such as WX-7")
    p.add_argument("--ask", help="the look's id, when the issue has had several (the latest, an open one first)")
    p.add_argument("--frames", metavar="DIR", help="write each frame and its frame before to this folder")
    p.add_argument("--compare", action="store_true",
                   help="compare each frame with its frame before, as a look that says nothing should change does")
    p.add_argument("--json", action="store_true", help="print the kit as the stack's page reads it")
    rules_opts(p)


COMMANDS = {"look": cmd_look}

SCREEN = page.Screen("look", paths={"look:page:<key>": "/looks/<key>"}, views=("look:page",),
                     get={"/api/look": api_look, "/api/look-frame": api_frame, "/api/look-compare": api_compare},
                     verbs={"look": "look:page"})
