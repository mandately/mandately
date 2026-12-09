# SPDX-License-Identifier: BUSL-1.1
"""The doctor acts under standing grants, as its own identity, never as a person (STK-4666).

Its grants. The doctor runs a command of heals.yml `commands` by hand (core.heals `sort`, the act `run <command>`), and
a heals.yml row runs one as the doctor (core.heals `run`) where nothing but its grant would let it run unasked, only
where a grant names it: an `action: heal <command> on <kind>` line of its own standing consent (people.yml `consent`,
core.deputies, STK-4843), the command and the finding's kind named exactly, as the rules load them (`grant`), or `on
any` for a command that only reads (heals.yml `reads`: a `mand` verb that changes nothing, STK-4996). people.yml
is a file that always needs the owner's go, so a new grant takes that go once. A command with a `cost` runs only under a
`spend:` line of the same standing consent, its cap (`a day`, `a week`, else `a month`), and never past it (`capped`).

The Never list (`never`), read before any grant, refused whatever a grant says: a word only a person says (`release`,
`go`, `ship`, `hold`, or a look's reply `ok` or `changes:`); anything in production (the command's `prod`); a secret, a
credential or a grant (a credential name the rules know, sensitive.yml `keys`, a rules file that holds who may do what,
core.deputies POWER, or the words themselves); a push past the land guard (`--no-verify`). A paid command with no cap a
person set, or past it, is refused by `capped`; an act that cannot be undone needs its exact object, which a grant
always has: the loader refuses a `heal` line with no exact command and kind. Ported from the control plane's never list
(tools/preapproval.py:76-81 NEVER and CONSENT_NEVER_WORDS, its policy/consent.yml:92-95 exact object, and
tools/steward.py:40 CREDENTIAL_RE), which refused these in a consent line; it gave no agent grants of its own.

Its identity. The stack runs the doctor's command as a job, never in an agent's container (core.queue `take_heals`),
through this module (`argv`, `main`): the stack's GitHub credentials (the App's and its tokens) are taken out of the
command's environment, and the doctor's own, KEY, held by the stack (keys.yml), stands in as GITHUB_TOKEN and GH_TOKEN,
which the git credential helper answers with (adapters/gitcred.py). Without that key it holds none, and pushes
nothing. git's pre-push hook is one of this module's (HOOK, through git's environment config), which refuses a push to
any branch but `land/*`, and every push when the doctor has no key of its own: the credential's own narrowness (a
person makes it) is the first guard, this the second.

Its record. Every act is a row of its own (KIND, `doctor:<finding row>#<n>`), naming the agent, the command and its
words, the finding, what the doctor said and the grant line that allowed it, and its cost; the stack's run adds its exit
code (`ran`). The row stays open until the daily digest that lists it is past (`digest_lines`, `close`), so the pass
reads open rows only.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from mandately.core import deputies
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import HEAL_ANY

KEY = "MANDATELY_DOCTOR_GITHUB_TOKEN"   # the doctor's own GitHub credential, by name: keys.yml, the stack's env
KIND, RULE = "doctor", "doctor.act"     # an act's row, and its record
SPENT = "doctor:spent:"                 # what the doctor's runs cost in a cap's period: <who>:<period start> -> amount
MODULE = "mandately.core.doctor"
SAID = ("release", "go", "ship", "hold", "ok")                      # words only a person says, and a look's reply
NEVER_WORDS = re.compile(r"\b(secrets?|credentials?|grants?|iam)\b", re.I)   # tools/preapproval.py:81
STACK = ("GITHUB_TOKEN", "GH_TOKEN", "MANDATELY_OWN_GITHUB_TOKEN",            # the stack's own GitHub credentials
         "MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION")
LAND = "refs/heads/land/"
PUSHES = "MANDATELY_DOCTOR_PUSHES"      # set in its command's environment when it holds a key of its own
HOOK = f"""#!/bin/sh
# Mandately: the doctor pushes land branches only, with its own key (core/doctor.py)
if [ -z "${PUSHES}" ]; then
  echo "mandately: the doctor holds no GitHub key of its own ({KEY}), so it pushes nothing" >&2; exit 1
fi
while read local_ref local_sha remote_ref remote_sha; do
  case "$remote_ref" in {LAND}*) ;; *) echo "mandately: the doctor pushes land branches only, never $remote_ref" >&2; exit 1;; esac
done
"""
PERIODS = {"day": 1, "week": 7}         # a cap's period; any other is a month
PLAIN = ("board:", "git:", "found:")    # what a finding's subject is said without: the issue, change or name


def never(words: list[str], prod: bool, policy) -> str | None:
    """Why the doctor may never run `words` (a command that acts in production when `prod`), whatever a grant says, or
    None (the module docstring)."""
    if prod:
        return "it acts in production, which stays a person's"
    for w in words:
        if w.lower() in SAID or w.lower().startswith("changes:"):
            return f"`{w}` is a word only a person says: `release`, `go`, `ship`, `hold` or a look's reply"
        if NEVER_WORDS.search(w) or policy.credentials(w) or any(f in w for f in deputies.POWER):
            return f"`{w}` names a secret, a credential or a grant, which stay a person's"
        if w == "--no-verify":
            return "it would push past the guard that keeps the doctor's pushes to land branches"
    return None


def lines_of(policy, who: str) -> tuple[str, ...]:
    """The standing consent lines of agent `who` (an id, as people.yml's aliases map it)."""
    return policy.standing_consent.get(policy.person(who)) or policy.standing_consent.get(who) or ()


def grant(command: str, kind: str, policy, who: str, reads: bool = False) -> str | None:
    """The line of `who`'s standing consent that grants `command` on findings of `kind`, as written, else None. A
    command that only reads (`reads`, core.policy `reads_only`) is granted on every kind by a line `on any`."""
    for line in lines_of(policy, who):
        a = deputies.ACTION.match(line.split(":", 1)[1].strip().strip("` ")) if line.startswith("action") else None
        if a is not None and a["heal"] == command and (a["kind"] == kind or reads and a["kind"] == HEAL_ANY):
            return line
    return None


def grantee(command: str, kind: str, policy, register, people, reads: bool = False) -> tuple[str, str] | None:
    """The doctor whose grant names `command` on `kind`, for a run a heals.yml row asks for (core.heals `run`): the
    first role of `register` that may heal whose agent (its id among the board's `people`, else its name) has such a
    grant, as (that id, the role's name); else None."""
    from mandately.core import agents
    for g in register or ():
        if "heal" in g.may and g.agent:
            a = agents.named(g.agent, people, policy.aliases)
            who = a.id if a else g.agent
            if grant(command, kind, policy, who, reads) is not None:
                return who, g.name
    return None


def bar(c, words: list[str], kind: str, policy, who: str, ledger: Ledger, now: datetime,
        whose: str = "your") -> tuple[str, str] | None:
    """Why agent `who` may not run command `c` as `words` on a finding of `kind` under its grant, and what to do
    instead, else None: the Never list first, then the grant, then the cap. `whose` says whose runs the cap is of."""
    why = never(words, c.prod, policy)
    if why:
        return why, "No grant gives that: sort it `person`, so a person does it."
    if grant(c.name, kind, policy, who, c.reads) is None:
        return (f"no grant names {c.name} on `{kind}`: {whose} standing consent in people.yml has no "
                f"`action: heal {c.name} on {kind}` line" + (f" nor `action: heal {c.name} on {HEAL_ANY}`" if c.reads
                                                             else ""), "Sort it `person`, or propose the grant.")
    over, _, _ = capped(c.cost, policy, who, ledger, now, whose)
    return (over, "Sort it `person`, so a person decides the spend.") if over else None


def capped(cost: str, policy, who: str, ledger: Ledger, now: datetime,
           whose: str = "your") -> tuple[str | None, str, float]:
    """A command that costs `cost` a run, for agent `who` now: (why it may not run, else None; its spend line; the
    amount). A paid command needs a `spend:` line a person set, and runs only within it."""
    amount = deputies._amount(cost) if cost else None
    if not amount:
        return None, "", 0.0
    line = next((ln for ln in lines_of(policy, who) if ln.startswith("spend")), "")
    cap = deputies._amount(line) if line else None
    if cap is None:
        return (f"it costs {cost} a run, and no person set a cap for {whose} runs: a `spend:` line of {whose} "
                "standing consent in people.yml", "", amount)
    spent = float(ledger.marks(_spent_key(who, line, now)).get(_spent_key(who, line, now)) or 0)
    if spent + amount > cap:
        return (f"it costs {cost}, and {whose} runs spent {spent:g} of the {cap:g} that `{line}` allows", line, amount)
    return None, line, amount


def _spent_key(who: str, line: str, now: datetime) -> str:
    days = next((n for word, n in PERIODS.items() if re.search(rf"\b{word}\b", line)), 0)
    start = now.date() - timedelta(days=now.weekday() if days == 7 else 0) if days else now.date().replace(day=1)
    return f"{SPENT}{who}:{start.isoformat()}"


def record(finding: Row, who: str, role: str, command: str, words: list[str], kind: str, says: str, line: str,
           spend: tuple[str, float], ledger: Ledger, now: datetime, rule: str = "") -> Row:
    """The doctor's act, a row of its own citing its grant `line`, open until its digest is past; its spend, if any,
    counted against `spend`'s line. `rule`: the heals.yml row that asked for it, when no hand did."""
    n = 1 + sum(1 for _ in ledger.transitions(finding.id) if _.rule == RULE)
    row = Row(id=f"{KIND}:{finding.id}#{n}", kind=KIND, state="asked", opened=now, updated=now,
              refs=[finding.id], data={"agent": who, "role": role, "command": command, "words": words, "kind": kind,
                                       "finding": finding.id, "subject": finding.data.get("subject"), "says": says,
                                       "grant": line, "cost": spend[1], **({"rule": rule} if rule else {})})
    ledger.put(row)
    said = (f"heals.yml's {rule} asked the stack to run `{shlex.join(words)}` as {role}" if rule else
            f"{role} asked the stack to run `{shlex.join(words)}`") + f" under its grant `{line}`."
    for rid in (row.id, finding.id):
        ledger.record(Transition(rid, now, row.state if rid == row.id else finding.state, who, "agent",
                                 from_state=None if rid == row.id else finding.state, event=f"{row.id}#asked",
                                 verdict="record", rule=RULE, reason=said, data={"grant": line, "act": row.id}))
    if spend[1]:
        k = _spent_key(who, spend[0], now)
        ledger.set_mark(k, f"{float(ledger.marks(k).get(k) or 0) + spend[1]:g}")
    return row


def ran(finding: str, done: dict, ledger: Ledger, now: datetime) -> None:
    """The stack ran the doctor's command for `finding` (core.queue `heals_ran`): its act row keeps how it ended."""
    for row in ledger.rows(kind=KIND, open_only=True):
        if row.data.get("finding") == finding and row.state == "asked":
            row.state, row.updated = ("ran" if int(done.get("exit") or 0) == 0 else "failed"), now
            row.data["exit"] = done.get("exit")
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, "mandately", "bot", from_state="asked",
                                     event=f"{row.id}#{row.state}", verdict="record", rule=RULE,
                                     reason=f"Mandately's stack ran it, exit {done.get('exit')}."))


def digest_lines(ledger: Ledger, since: datetime, until: datetime) -> list[str]:
    """The doctor's acts of the window, for the daily digest: what it ran, under which grant, and why."""
    rows = sorted((r for r in ledger.rows(kind=KIND, open_only=True) if since < r.opened <= until),
                  key=lambda r: (r.opened, r.id))
    out = []
    for r in rows:
        d = r.data
        end = {"ran": "", "failed": f", which failed (exit {d.get('exit')})"}.get(r.state, ", which has not run yet")
        subject = str(d.get("subject") or d.get("kind"))
        subject = next((subject.removeprefix(p) for p in PLAIN if subject.startswith(p)), subject)
        out.append(f"- {subject}: ran `{shlex.join(d['words'])}`"
                   f"{end}, under grant `{d.get('grant')}`: {str(d.get('says') or '').rstrip('.')}.")
    if out:
        out.insert(0, f"What the doctor did under its grants ({len(out)}):")
    return out


def close(ledger: Ledger, before: datetime, now: datetime) -> int:
    """Close the doctor's act rows a digest listed already (opened at or before `before`): how many."""
    n = 0
    for row in ledger.rows(kind=KIND, open_only=True):
        if row.opened <= before and row.state != "asked":
            row.closed, row.updated = now, now
            ledger.put(row)
            n += 1
    return n


# --- its identity, where the stack runs its command ---------------------------------------------------------------------
def argv(words: list[str]) -> list[str]:
    """The stack's command for the doctor's `words`: run through this module, as the doctor."""
    return [sys.executable, "-m", MODULE, *words]


def env(base: dict[str, str], hooks: str) -> dict[str, str]:
    """The doctor's command's environment: the stack's GitHub credentials out, its own key in, when it has one, and
    git's pre-push hook from `hooks`."""
    out = {k: v for k, v in base.items() if k not in STACK and k != KEY and k != PUSHES}
    if base.get(KEY):
        out.update(GITHUB_TOKEN=base[KEY], GH_TOKEN=base[KEY], **{PUSHES: "1"})
    n = int(out.get("GIT_CONFIG_COUNT") or 0)
    out.update({f"GIT_CONFIG_KEY_{n}": "core.hooksPath", f"GIT_CONFIG_VALUE_{n}": hooks,
                "GIT_CONFIG_COUNT": str(n + 1), "GIT_TERMINAL_PROMPT": "0"})
    return out


def main(args: list[str] | None = None) -> int:
    """`python -m mandately.core.doctor <words>`: run the doctor's command as the doctor."""
    from mandately.core.schedule import MAND
    words = list(sys.argv[1:] if args is None else args)
    if not words:
        return 2
    if words[0] in MAND and os.environ.get("MANDATELY_MAND"):
        words = [*shlex.split(os.environ["MANDATELY_MAND"]), *words[1:]]
    with tempfile.TemporaryDirectory() as d:
        hook = Path(d, "pre-push")
        hook.write_text(HOOK)
        hook.chmod(0o755)
        return subprocess.run(words, env=env(dict(os.environ), d), check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
