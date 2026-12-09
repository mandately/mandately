# SPDX-License-Identifier: BUSL-1.1
"""What the watch prints about a pass: what it reads, what it changes besides its ledger, what the pass did and what it
could not do. Kept apart from `cli/watch.py`, which also starts the stack's page and keeps the people's Inboxes, so a
test of these lines reaches neither (STK-3765)."""
from __future__ import annotations

from mandately.cli import local


def _doing(conns: dict) -> str:
    """What the watch changes besides its ledger: nothing, or what `writes: true` turns on (STK-2756: with writes on
    it said "changing nothing" and posted asks and merge checks all the same), and the board's writes a team turned
    on one at a time (STK-2984)."""
    on = [what for name, what in (("board", "asks"), ("git", "the merge check"), ("cloud", "test box verdicts"))
          if (conns.get(name) or {}).get("writes") is True]
    said = "posting " + " and ".join(on) if on else "changing nothing"
    if "alerts" in conns and (conns.get("board") or {}).get("writes") is True:
        said += " and filing incidents"         # the board's writes are on, so `on` holds its asks
    some = local.board_writes(conns)
    if some.any and not some.all:               # only these of the board's writes: never incidents
        named = some.on[0] if len(some.on) == 1 else ", ".join(some.on[:-1]) + " and " + some.on[-1]
        said = f"with the board's {named} on" + (f", {said}" if on else "")
    return said


# What a pass could not do, by the PassResult list that holds it: each is said on every pass until it works, with
# its reason (STK-2697: a merge the token could not weigh was silent, while the docs said the watch names it).
NOT_DONE = {"unposted": "An ask was not posted", "unchecked": "A merge check was not posted",
            "unfiled": "Not filed", "unlifted": "Not woken", "unassigned": "Not given to its agent",
            "unmerged": "Not merged", "unshipped": "Not shipped", "unlanded": "Not landed",
            "unkept": "A board Inbox was not kept"}


SAID_MOST = 3       # the redactions a pass's line names by kind and field; the rest it counts


def _and(parts: list[str]) -> str:
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else "".join(parts)


def removed(kept: dict) -> str:
    """The credentials a pass removed before recording, from its record (core.passes `redactions`, `redacted`), by
    kind and field, never a value: "before recording them: github_token in body (2), aws_key in title and 1 more.
    Rotate each one."; "" when it removed none. `mand watch`'s line (`said`) and the bar's pass (cli/overview.py
    `last_pass`) both say it after their count of credentials."""
    n, pairs = int(kept.get("redactions") or 0), (kept.get("redacted") or [])[:SAID_MOST]
    if not n:
        return ""
    named = [f"{kind} in {where}" + (f" ({count})" if count > 1 else "") for kind, where, count in pairs]
    rest = n - sum(count for _, _, count in pairs)
    named += [f"{rest} more"] if rest > 0 else []
    return (f"before recording it: {_and(named)}. Rotate it." if n == 1 else
            f"before recording them: {_and(named)}. Rotate each one.")


def said(res) -> str:
    """What a pass read and recorded, as `mand watch` prints it: its numbers read from the pass's record (core.passes
    `pass:last`, `res.steps`), so the line and the record a screen reads say the same (STK-4492). The units of work
    the rules refused, the credentials removed before recording and a chain that does not hold are said when there
    are any."""
    kept = res.steps or {}
    line = (f"read {kept.get('read', res.read)} events, recorded {kept.get('recorded', res.recorded)} new: "
            f"{res.asks} needed a person's word, {res.disagreements} differed from the rules.")
    refused = int(kept.get("refused") or 0)
    if refused:
        line += f" The rules refused {refused} unit{'' if refused == 1 else 's'} of work."
    n = int(kept.get("redactions") or 0)
    if n:
        line += f" Removed {n} credential{'' if n == 1 else 's'} {removed(kept)}"
    check = kept.get("chain") or {}
    if check.get("holds") is False:
        line += f" The ledger's chain does not hold ({check.get('why')})."
    return line


def _done(res) -> str:
    """What the pass changed beyond its ledger, when it changed anything: " 1 change merged, 1 deploy started." """
    did = [f"{n} {one if n == 1 else many}" for n, one, many in (
        (res.assigned, "item given to its agent", "items given to their agents"),
        (res.lands.opened, "pull request opened from reviewed work", "pull requests opened from reviewed work"),
        (res.lands.updated, "pull request moved to newer reviewed work", "pull requests moved to newer reviewed work"),
        (res.merged, "change merged", "changes merged"),
        (res.shipped, "deploy started", "deploys started"),
        (len(res.notices.pushed), "notice pushed to your team chat", "notices pushed to your team chat"),
        (len(res.inboxes.unassigned), "person unassigned as an ask closed", "people unassigned as asks closed"),
        (len(res.inboxes.unheld), "issue taken from the owner's board Inbox: not an ask",
         "issues taken from the owner's board Inbox: not asks"),
        (len(res.inboxes.archived), "issue's rows archived from a person's board Inbox",
         "issues' rows archived from people's board Inboxes"),
        (len(res.inboxes.unsubscribed), "subscription dropped", "subscriptions dropped")) if n]
    return f" {', '.join(did)}." if did else ""


def _not_done(res) -> list[str]:
    """One line for each thing the pass could not do, with its reason, all tried again on the next pass."""
    return [f"{label}: {str(item).rstrip('.')}. Tried again on the next pass."
            for field_name, label in NOT_DONE.items() for item in getattr(res, field_name, None) or []]


def _what(conns: dict) -> str:
    """What a watch reads, as a person counts it: "1 board and 2 repositories"."""
    parts = []
    if "board" in conns:
        parts.append("1 board")
    n = len(conns.get("git", {}).get("repos") or [])
    if n:
        parts.append(f"{n} repositor{'y' if n == 1 else 'ies'}")
    if "alerts" in conns:
        kinds = [str(cfg["kind"]).capitalize() for _, cfg in local.alerts_entries(conns["alerts"])]
        parts.append("the alerts in " + (" and ".join([", ".join(kinds[:-1]), kinds[-1]]) if len(kinds) > 1 else kinds[0]))
    return (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else "".join(parts)) or "nothing"
