# SPDX-License-Identifier: BUSL-1.1
"""A write the git connection may not make goes to a person, once (STK-4125).

The forge turns some writes away for a permission its own identity lacks (adapters.base `Unpermitted`): GitHub's
`workflows` for a push that changes `.github/workflows/*`, `actions: write` for a re-run of failed jobs. Asking again
turns it away again, so Mandately never tries such a write twice at one commit, and the owner decided
(2026-11-23) to route it to a person rather than grant the permission. Before, the land of a workflow change sat with no
word (STK-4041, 3.5 hours), or was pushed again on every pass (STK-4081, 38 minutes), and a re-run waited for someone to
notice (STK-3979, 4.5 hours).

The caller records the reason on its own row and says it on the issue (core.lander for a land, core.integrator for a
re-run); `ask` asks a person once per write, in the one ask shape, with the commands they run from the forge's
`how` as its details. The control plane asked its Conductor once about every refused land, never re-running it while
the refusal stood (cp/steps/land.py:478-485, :419 `pick_failed`); here the ask is a person's, since no agent holds the
permission either.

At filing, a consent that names a workflow file says the same up front: the `plan` tool's `request` and `draft`
(`at_filing`, core.tools)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from mandately.core import asks
from mandately.core.events import Event
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet

RULE = "permit.person"                  # the ask's rule
WORKFLOWS = ".github/workflows/"        # the files GitHub lets only a token with `workflows` change
Post = Callable[..., tuple]             # the watch's ask poster: (ref, text, who, ask)


def row_id(issue: str, key: str) -> str:
    """The ledger id of the ask `ask` opens for the write `key` on `issue`."""
    return asks.row_id(issue, Event("board", "permit", datetime.min.replace(tzinfo=timezone.utc), issue, asks.ASKER,
                                    id=key))


def commands(how: list[str]) -> str:
    """The commands a person runs, as one fenced block; "" for none."""
    return "```\n" + "\n".join(how) + "\n```" if how else ""


def ask(issue: str, key: str, what: str, why: str, how: list[str], if_no_answer: str, policy: PolicySet,
        ledger: Ledger, now: datetime, post: Post | None, url: str | None = None) -> tuple[bool, str | None]:
    """Ask a person once (the owner, who holds every right) to make the write `what` describes, for `issue`; `key`
    names the write (one ask per key, whatever comes of it), `how` the commands they run and `url` where they act (a
    run's page). (asked: posted now or before, or kept unposted for the watch's next pass; why it was not posted).
    (False, None) with no poster: asks are off this pass."""
    raised = Event("board", "permit", now, issue, asks.ASKER, id=key)
    if ledger.get(row_id(issue, key)) is not None:
        return True, None
    if post is None:
        return False, None
    move = "run the commands in the details with your own access"
    a = asks.Ask(ref=issue, needs="decide", who=[p for p in policy.owner if not policy.is_agent(p)], what=what,
                 why=f"{why} No agent holds that permission, and Mandately does not try it again.",
                 move=(move, "this ask closes once its work does"),
                 options=[("hold", "nobody makes the write, and this ask closes")], recommended=move,
                 if_no_answer=if_no_answer,
                 details="\n".join(x for x in (url and f"Where: {url}", commands(how)) if x) or None)
    made, said = asks.post(a, raised, RULE, now, post, ledger)
    return made is not None, said


def at_filing(scope: list[str]) -> str | None:
    """The line a filing's consent gets when its scope names a workflow file (`.github/workflows/*`): the git
    connection's App cannot push one, so a person lands its change. None when it names none."""
    named = sorted({s for s in scope if (p := s.split(":", 1)[-1].lstrip("/")).startswith(WORKFLOWS) or
                    p.rstrip("/*") in (".github", ".github/workflows")})
    if not named:
        return None
    return (f"The consent names {', '.join(f'`{s}`' for s in named)}: the App cannot push `.github/workflows/*`, "
            "so a person lands this change. Mandately says so on the issue once its commit passes review, with the "
            "commands to run.")
