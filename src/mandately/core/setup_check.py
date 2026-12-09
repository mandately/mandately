# SPDX-License-Identifier: BUSL-1.1
"""The setup check as one (STK-5028, from cli/integrations.py): from the readings `mand ready` keeps (cli/ready.py
`readings`), each piece's reading that counts, what is missing, the first fix and the words the banner, Overview and
the menu's count beside Integrations say it in; and Claude Code's sign-in as Agents shows it (`signin`, from
cli/agents.py).
"""
from __future__ import annotations

from mandately.core.rerun import no_daemon

READS = ("ok", "missing", "note", "later")      # a piece's state that read it; unread and skipped did not
READY = "cli/ready.py"              # the setup check: a rule names one of its pieces by its key
SIGNIN_READ = ("ok", "note", "missing")     # a setup check's states that read Claude Code's sign-in


def setup(readings: list[dict]) -> dict:
    """The setup check as the banner shows it: each piece's newest reading that read it, else its newest from a machine
    that could try it (not one where no daemon runs, core.rerun `no_daemon`), else its newest, with when and where it
    was read; the newest whole run's time, not a part's such as the hourly sign-in (`ready.record`); the pieces
    missing, and the first of them with its fix (`first`, as `mand ready` ends: ready.first_missing) and the one
    command it runs, if any (ready.Piece `command`, which Copy the fix copies). `readings` is `ready.readings`."""

    def rank(p: dict) -> int:
        return 2 if p.get("state") in READS else 0 if no_daemon(p) else 1
    order: list[str] = []
    best: dict[str, dict] = {}
    for r in readings:                                  # newest first
        for p in r["pieces"]:
            key = p.get("key")
            if not key:
                continue
            if key not in order:
                order.append(key)
            have = best.get(key)
            if have is None or rank(p) > rank(have):
                best[key] = {**p, "at": r["at"], "where": r["where"], "by": r.get("by"),
                             "rule": {"file": READY, "key": key}}
    pieces = [best[k] for k in order]
    missing = [p for p in pieces if p["state"] == "missing"]
    silent = unread(pieces)
    whole = next((r for r in readings if not r.get("part")), readings[0] if readings else None)   # the hourly sign-in
    fixes = [{"key": p["key"], "label": p["label"], "detail": p["detail"], "fix": p["fix"],
              "command": p.get("command") or ""} for p in missing]          # a reading before STK-3970 has none
    return {"at": whole["at"] if whole else None, "where": whole["where"] if whole else None,    # alone is a part
            "pieces": pieces, "missing": len(missing), "unread": len(silent), "head": head(pieces, bool(readings)),
            "fixes": fixes,
            "first": fixes[0] if fixes else None, "says": says(fixes, bool(readings), pieces)}


def unread(pieces) -> list[dict]:
    """The pieces the check could not read where the machine could have tried: not a daemon's piece where no daemon
    runs (core.rerun `no_daemon`, ready.REASONS). With nothing missing, the setup check names these, never "nothing is
    missing" (`says`, `head`, `count`, Setup check's own: STK-3977's A connection down, the board silent)."""
    return [p for p in pieces if p["state"] == "unread" and not no_daemon(p)]


def head(pieces: list[dict], ran: bool) -> str:
    n = sum(1 for p in pieces if p["state"] == "missing")
    if not ran:
        return "The setup check has not run yet"
    if n:
        return f"The setup check: {n} {'thing' if n == 1 else 'things'} to fix"
    silent = unread(pieces)
    return f"The setup check: could not read {p_lower(silent[0]['label'])}" if silent else \
        "The setup check: nothing is missing"


def says(fixes: list[dict], ran: bool, pieces: list[dict] = ()) -> str:
    """The banner's first words, as `mand ready` ends (ready.first_missing): the first missing piece; else the first it
    could not read, where the machine could have (`unread`); else that nothing is missing."""
    if not ran:
        return "The setup check has not run yet."
    if fixes:
        return f"First missing: {p_lower(fixes[0]['label'])}."
    silent = unread(pieces)
    return f"The setup check could not read {p_lower(silent[0]['label'])}." if silent else "Nothing is missing."


def count(s: dict) -> str | None:
    """The menu's word beside Integrations: what to fix, else how many pieces it could not read (`unread`), else that
    nothing is missing; None before any check."""
    if s["at"] is None:
        return None
    if s["missing"]:
        return f"{s['missing']} to fix"
    return f"{s['unread']} not read" if s.get("unread") else "nothing missing"


def signin(readings: list[dict]) -> dict | None:
    """Claude Code's sign-in as the newest setup check that read it says ({state, detail, at, where}); None while none
    has: the stack cannot see the daemon, and `mand ready` on the daemon's machine proves it (cli/ready.py)."""
    for r in readings:                  # newest first
        p = next((p for p in r.get("pieces") or [] if p.get("key") == "signin"), None)
        if p and p.get("state") in SIGNIN_READ:
            return {"state": p["state"], "detail": p.get("detail") or "", "at": r["at"], "where": r["where"]}
    return None


def p_lower(label: str) -> str:
    """A label inside a sentence: "the daemon", with the names (Multica, Mandately, `mand`) kept as they are."""
    return label if label.startswith(("mand ", "Multica", "Mandately")) else label[0].lower() + label[1:]
