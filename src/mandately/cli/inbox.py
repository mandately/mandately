# SPDX-License-Identifier: BUSL-1.1
"""Inbox on the stack's page (STK-2971, board 24 reworking board 16; decisions UI2, UI5 and UI12 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md): what waits for you, ranked, each reply a button.

`data(...)` reads it for one person from the ledger the watch writes, through the core's own reads, and counts nothing
another way (core.metrics: callers format, never recount). What waits on the person, and what is left off, is
core.needs_you `found`'s reading, which the watch also writes on each open row (core.needs_you `keep`), so the menu's
count is one read of them (`counted`, STK-4878); this module makes each of its items the row the page draws. Three
lists, as the board's three tabs:

- now, blocked until you answer, ranked: problems first (a run that failed on the model's sign-in, core.intake
  `signin`; a ship that failed, cli/overview `failed`), then by how many open issues wait on the item, its impact class
  and how long it has waited, each with the reason it sits where it does. In it: the asks open for this person
  (core.asks, the whole ask from its row's `shape`: what, why, each reply with what it does, what happens with no
  answer), an agent's ask with its own replies, the quiet period's (core.shift), an appetite's (core.appetite), a late
  wait's (core.timeouts); the requests that wait for their release (core.intake `waiting_release`), and one `release`
  for those whose consent passes; the person's steps (kind `step`), handed to `mand runner steps` on their own machine,
  where the secret stays, with Done for a step with no command and Not now (core.steps, STK-3110); ask issues and
  strays assigned to them (core.intake `open_strays`); host-session work nobody took yet (the owner's); and work
  whose `Waits on:` words name them (core.needs_you `waits`, STK-3042 B46). A step and host-session work are rows
  here, never an assignment: the board Inbox of an owner holds asks only (core.inboxes, STK-3435).
  Left off, as the control plane's bucket() left them off its Needs you (core.needs_you `needs_you`, STK-3435), each
  issue once: standing work, an issue whose ask child is open (listed once, as the ask), work `after` an open issue
  (host-session work stays listed, as it did there), parked work, and work that waits on someone else or a day to come.
- settles, what settles on its own and when: work Mandately put to the Reviewer (core.delegation `waiting`), work that
  waits on an `after` that has not closed (core.reactions' `after.closed` lifts it when it does), and a late wait whose last round
  closes the work.
- the rules forming are the page's own read (GET /api/forming, core.proposals), joined to an item by its word and class.

Each item names the open issues that wait on it (`holds`, `waiting_on`); an ask its own ask issue (`child`), an ask
issue the work it asks about (`parent`); and `ahead` marks what the Inbox written as text (cli/waiting.py) reads beside
it: what a `release` of it would be refused for (`refused`, core.engine `consent_gaps` and `lacking`) and the open
work an ask's row holds (`about`). Work whose wait is the person's from a start date to come is off `now` until that
day, as the control plane's bucket() parked it (core.needs_you `off_needs`), and listed in `coming` with the day
(`dated`), which `shown` keeps among what waits on them. The page reads none of these yet.

Every reply is a word given through the page's word path (`/api/word`, core.words), kept on the ledger as the person;
nothing here writes. An ask the board did not take offers Try again now (`/api/ask-retry`, core.watch `retry`,
STK-3112), and `retried` says what it did. What the system cannot do yet is named by its key in a screen's
`not_built` (cli/page.py, cli/admin.py `NOT_BUILT`), and the page draws it switched off with its issue. The words a person reads are here, so a test reads them from one place. `shown` gives
the issues the Inbox shows a person, which the watch keeps their board Inbox in step with (core.inboxes, STK-3042 B35).

As the canvas's AppInbox draws it (STK-3714): each item names the rule that puts it there with its file (`rule`, UI31:
an ask's own rule line, `cited`; a release its class's `start` in classes.yml), its age (`age`), the people it waits on
(`waits_on`, by people.yml's names, `named`) and, for an agent's ask, the agent that asked (`by`); a release the
Planner drafted says so (`drafted`, core.plans `draft`). The order's own rule is `rules.rank`. In the watch week
(core.control `watching`) `watch` says how many items would have reached the person, each kept here, unposted, until
rules are on; a hold that stands is `hold`. A person who holds no right reads the owner's list, read only, beside
their own (`api_inbox`).

Its calls (cli/page.py): `/api/inbox` is what waits for the person, ranked, and what settles on its own (STK-2971); each
reply on it is a word through `/api/word` (a reply to an agent's ask goes through core/words.py like any word), a step's
Done included, and a step's Not now is `/api/step` (core.steps, STK-3110). A step's Run is `/api/step-run`, offered
while the person's runner watches (`mand runner steps --watch`), kept as the mark their runner takes as their `yes`
(core.steps `ask_run`, STK-4844), which lapses after core.steps RUN_LAPSE and its person may take back while it waits
(`withdraw`, core.steps `withdraw_run`); what the runner did lands as a mark too (core.steps `ran`), shown on the step
and, once the step closed, in `ran` (`run_state`, `ran_items`, read at the request's time: a runner's mark is no event
the stored screen hears). A run that did not work shows in a box of its own that stands out (`failed_box`), which says
to run the command in their own terminal to see what it printed: the output never leaves their machine. Rerun on a run that failed on the model's
sign-in (`/api/rerun`, STK-3111) is kept on the ledger as the owner who asked, and starts on the daemon's machine once
the setup check there proves the sign-in (core.rerun, `mand ready --rerun`). Try again now on an ask the board did not
take (`/api/ask-retry`, STK-3112) posts it once through the watch's board connection, under the lock the watch holds for
its pass, never beside a pass, as Propose opens its pull request (core.watch `retry`).

For a change here: the Inbox (reworked to the canvas's AppInbox by STK-3714) is stored per control issue and held on
`make_inbox` (tests/test_reads.py), the rows the watch keeps for the board's five scenarios, served by the `inbox`
fixture (tests/screens/test_inbox.py). A person's own word shows on the stored screen through `said_on`. It keeps each
person's id beside the name (`waits_on`, a lever's `id`), and its request names them again by the names Multica gave at
a sign-in (`renamed`, as core.names `holders` names who may), so a person nobody signed in as reads as their people.yml id.
Each row names the rule an ask was raised under as a file and a key its schema holds (`cited`): a new rule line given to
`asks.post`, `opened` or `turned_away` gets its row in `EXACT` or `FILES`, or it reads as lifecycle.yml `asks`, and
tests/test_inbox.py lists each line (STK-3714's review: a made-up `<stem>.yml` named `intake.yml` and `hosts.yml`).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from http import HTTPStatus

from mandately.cli import page
from mandately.cli import overview as overview_cli
from mandately.cli.common import UNPOSTED, ask_state
from mandately.core import (appetite, asks, checks, control, delegation, deputies, engine, gate, health, incidents,
                            intake, needs_you, phases, plans, projects, reactions, rerun, selection, ship_summary, shipper,
                            steps, timeouts, watch)
from mandately.core import schema as core_schema
from mandately.core import words as core_words
from mandately.core.checks import ISSUE
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet
from mandately.core import names as core_names

RUNNER = "mand runner steps"    # what a person runs on their own machine for their steps (runner/person.py)
TAGS = {"release": "Release", "go": "Your go", "ship": "Ship", "owner": "Your go"}


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def _key(row_id: str) -> str:
    return row_id.removeprefix("board:").split("/", 1)[0]


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _clock(at: datetime, policy: PolicySet) -> str:
    """A time a person reads: "18:00 on 9 November", in the team's time zone."""
    local = at.astimezone(policy.tz) if policy.tz else at
    return f"{local:%H:%M} on {local.day} {local:%B}"


def class_name(policy: PolicySet, letter: str | None) -> str | None:
    """A class by its name, never its letter (classes.yml `name`)."""
    klass = policy.classes.get(letter) if letter else None
    return getattr(klass, "name", None) if klass else None


def _w(word: str, issue: str, does: str, *, label: str | None = None, text: str | None = None,
       primary: bool = False) -> dict:
    """A reply as a button: the word, the issue it is said on, and its text as a person types it on the board."""
    return {"word": word, "label": label or _cap(word), "issue": issue, "text": text or word, "does": does,
            "primary": primary}


def _hold(issue: str) -> dict:
    return _w("hold", issue, f"Nothing more moves on {issue} until a later word.")


def _open(issue: str, label: str = "Open on the board") -> dict:
    return {"label": label, "open": issue}


def _off(label: str, key: str) -> dict:
    return {"label": label, "not_built": key}


# --- the rule each row names (UI31) -------------------------------------------------------------------------------------
def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


ASKS = rule("lifecycle.yml", "asks")            # how an ask reaches its person, and the ask Mandately raises itself
RANK = rule("core/needs_you.py", "rank")        # the order: problems, what blocks most, impact, the longest wait
# Each rule line an ask row can carry (its `rule`, given to core.asks `post`, `opened` or `turned_away`), by the whole
# line: the rules file and key that decide it, or the code that does where no rules key does (UI31).
EXACT = {
    intake.FILING_ASK: rule("selection.yml", "filing"),                        # what a filing lacks, asked once
    selection.ASKED: rule("selection.yml", "params.delegated_release"),        # a release by delegation's ask
    appetite.RULE: rule("playbooks.yml", "playbooks[].phases[].appetite"),     # past a phase's agent runs
    phases.AGAIN_ASK: rule("playbooks.yml", "playbooks[].phases[].again"),     # work shaped again, to release
    projects.STAYED: rule("playbooks.yml", "projects.stages[].stay"),          # a project past its stage's stay
    incidents.SERVER: rule("lifecycle.yml", "incident"), "incident.no_ops": rule("lifecycle.yml", "incident"),
    watch.CHECK_RULE: rule("core/gate.py", "merge_check"),                     # a word the merge check needs
    gate.CONSENT_RULE: rule("core/gate.py", "merge_check"),                    # consent lines it misses
    **{r: rule("lifecycle.yml", "reactions") for r in reactions.RULES.values()},     # a reaction row's ask
}
# By the line's first part, the rest its key in that file: `classes.C.merge` is classes.yml `C.merge` (a class by its
# letter, under `classes`), `retention.ask` lifecycle.yml `retention.ask`, `checks.live_path` playbooks.yml `checks`.
FILES = {"classes": "classes.yml", "people": "people.yml", "sensitive": "sensitive.yml", "lifecycle": "lifecycle.yml",
         "ship": "ship.yml", "shift": "shift.yml", "retention": "lifecycle.yml", "checks": "playbooks.yml",
         "zoom": "playbooks.yml"}
WHOLE = {"retention"}                          # the first part stays in the key
ALONE = {"checks", "zoom"}                     # the file's one key, whatever follows


def in_file(file: str, key: str) -> bool:
    """Does `key` name a key of the rules file `file` (its schema, core.schema `at_path`; `[]` any row of a list)? A
    class's own key (`C.merge`, a class and one of its keys) reads under `classes`."""
    path = key.replace("[]", ".[]").split(".")
    return core_schema.at_path(file, path) is not None or \
        file == "classes.yml" and len(path) > 1 and core_schema.at_path(file, ["classes", *path]) is not None


def cited(raised: str | None) -> dict:
    """The rule an ask was raised under (its row's `rule`), as a file and a key in it: a line `EXACT` names, then
    `<file>.yml: <key>` (prices.yml `caps.month`), a timeout's `timeout.request.todo` (lifecycle.yml
    `request.states.todo.timeout_h`, `.close` its `close_after_h`), then a first part `FILES` names. A key its file's
    schema does not hold, a line none of these reads, and an ask an agent raised (`ask.agent`) are lifecycle.yml
    `asks`: no file is ever made up from the line."""
    line = str(raised or "").split("@", 1)[0].strip()
    if line in EXACT:
        return EXACT[line]
    if ".yml: " in line:
        file, key = line.split(": ", 1)
        found = rule(file, key.split()[0] if key.split() else key)          # `spend <source>`: the key `spend`
    elif line.startswith("timeout.") and line.count(".") >= 2:
        block, state, *close = line.split(".")[1:]
        found = rule("lifecycle.yml", f"{block}.states.{state}.{'close_after_h' if close else 'timeout_h'}")
    else:
        stem, _, key = line.partition(".")
        if stem not in FILES or not key:
            return ASKS
        found = rule(FILES[stem], stem if stem in ALONE else f"{stem}.{key}" if stem in WHOLE else key)
    return found if in_file(found["file"], found["key"]) else ASKS


CLEAR = "Nothing waits for you."
REPEATED = rule("core/health.py", "_repeated_asks")     # an issue asked the same question while the one before stood


def deadline(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """When an open ask stops waiting quietly: a timeout's ask by when its work closes on its own (core.needs_you
    `closes_at`); any other by when the work it asks about passes its state's `timeout_h` and is asked about again
    (core.timeouts `wait`). Where neither holds, it has none and waits for its answer; each with the rule that sets
    it, and `none` where it has none (the Inbox's row leaves that line out: an ask waits for its answer)."""
    if row.data.get("timeout"):
        closes = needs_you.closes_at(row, policy, ledger)
        late = ledger.get(str(row.data["timeout"].get("row") or ""))
        key = f"{late.kind}.states.{late.state}.close_after_h" if late is not None else "asks"
        if closes is not None:
            return {"text": f"Closes on its own by {_clock(closes, policy)}.", "rule": rule("lifecycle.yml", key)}
        return {"text": "Its wait asks again in its next round.", "rule": rule("lifecycle.yml", key.replace(
            "close_after_h", "repeat_h"))}
    work = ledger.get(row.refs[0]) if row.refs else None
    w = timeouts.wait(work, policy, ledger, now) if work is not None and work.closed is None else None
    if w is not None and not w.stalled:
        due = w.since + timedelta(hours=w.limit)
        key = f"{w.block}.states.{work.state}.timeout_h"
        return {"text": f"{_key(work.id)} is asked about again at {_clock(due, policy)}, once it waits "
                        f"{_n(round(w.limit), 'hour', 'hours') if w.limit >= 1 else 'its limit'} in {work.state}.",
                "rule": rule("lifecycle.yml", key) if in_file("lifecycle.yml", key) else ASKS}
    key = f"{timeouts.BLOCKS[work.kind]}.states.{work.state}.timeout_h" if work is not None and \
        work.kind in timeouts.BLOCKS else None
    if key and work.closed is None and in_file("lifecycle.yml", key):
        return {"text": f"No deadline: lifecycle.yml gives {work.state} no time limit, so it waits for an answer.",
                "rule": rule("lifecycle.yml", key), "none": True}
    return {"text": "No deadline: it waits for an answer.", "rule": ASKS, "none": True}


def _item(kind: str, tag: str, tone: str, issue: str, text: str, **more) -> dict:
    out = {"id": more.pop("id", f"{kind}:{issue}"), "kind": kind, "tag": tag, "tone": tone, "issue": issue,
           "title": None, "text": text, "klass": None, "klass_name": None, "sub": "", "none": "", "rank": "",
           "since": None, "words": [], "appetite": None, "acts": [], "code": None, "command": None, "fix": None,
           "notes": [], "forming": None, "blocks": 0, "holds": [], "problem": False, "parent": None, "child": None,
           "about": None, "refused": None, "coming": None, "rule": ASKS, "age": "", "on": [], "waits_on": [],
           "by": None, "drafted": False, "state": None, "deadline": None, "repeated": None, "summary": None,
           "summary_at": None, "decided": None, "checked": None, "also": None, "failed": None, "sends": None}
    out.update(more)
    return out


def _request(ledger: Ledger, key: str) -> Row | None:
    return ledger.get(f"board:{key}")


def _about(item: dict, policy: PolicySet, row: Row | None) -> dict:
    """The issue's title and class on an item, from its request's row."""
    if row is not None:
        item["title"] = row.data.get("title")
        item["klass"] = item["klass"] or row.impact
    item["klass_name"] = class_name(policy, item["klass"])
    return item


# --- the asks -----------------------------------------------------------------------------------------------------------
def _repeated(ledger: Ledger) -> dict[str, tuple[str, int]]:
    """Each issue asked the same question again while it still stood: {key: (the word, how many asks)}
    (core.health)."""
    found = health._repeated_asks(ledger)
    return {_key(a["issue"]): (a["word"], a["asks"]) for a in (found.data["asks"] if found else [])}


def _raised_why(row: Row, ledger: Ledger) -> str:
    """Why an ask kept before its shape was: the verdict that raised it, as the ledger recorded it."""
    event = row.data.get("event")
    for t in ledger.transitions(row.refs[0] if row.refs else row.id):
        if t.event == event and t.verdict == "ask":
            return t.reason
    return ""


def _replies(row: Row, issue: str, shape: dict | None) -> tuple[list[dict], dict | None, list[dict]]:
    """An ask's replies as buttons: (the words, an `appetite <n>` reply as a number to choose, the acts). The move on
    the board a timeout's ask offers is an act that opens the issue."""
    words, choose, acts = [], None, []
    if shape and shape.get("options"):
        rec = shape.get("recommended")
        for reply, does in shape["options"]:
            n = asks.counted((reply, does))     # `appetite <n>`: the person chooses n; {n} in `does` takes it
            if n is not None:
                choose = {**n, "issue": issue}
                continue
            words.append(_w(reply, issue, _cap(does) + ".", primary=reply == rec))
        if shape.get("move"):                   # a reply to type (`scope +<repo>:<path>`, core.gate) or a move to make
            move = shape["move"][0]
            acts.append(_open(issue, f"Reply {move} on the board" if move.startswith("`") else
                              f"{_cap(move)} on the board"))
    else:
        word = asks.word(str(row.data.get("needs") or ""))
        words = [_w(word, issue, f"{issue} goes ahead.", primary=True), _hold(issue)]
    moved = (shape or {}).get("move") and shape["move"][0] == shape.get("recommended")    # the move is recommended
    if words and not any(w["primary"] for w in words) and (shape or {}).get("recommended") != "none" and not moved:
        words[0]["primary"] = True             # an ask that recommends none ("it depends") leaves every reply equal
    return words, choose, acts


def _agent_ask(row: Row, issue: str) -> tuple[list[dict], str]:
    """An agent's ask: its own replies, the recommended one first, then `hold`; and who asked."""
    rec = row.data.get("recommended")
    replies = sorted(row.data.get("replies") or [], key=lambda r: r != rec)
    words = [_w(r, issue, f"Your answer to {issue}'s ask: {r}.", primary=r == rec) for r in replies]
    return words + [_hold(issue)], str(row.data.get("asked_by") or "An agent")


def _said_on(item: dict, needs: str, control_issue: str | None) -> str:
    """Where an ask's buttons say their word: its issue, except a `go` asked on the control issue for a change that
    names no issue, which goes on the ask's own issue, where the merge check reads it (core/gate.py `no_issue`). On the
    control issue a `go` counts for nothing and a `hold` holds all work (STK-4471, STK-4415, STK-4469: the Inbox's Go was said
    there three times and counted none)."""
    issue, child = item["issue"], item.get("child")
    under = bool(control_issue) and issue.upper() == str(control_issue).upper()
    return child if child and under and asks.word(needs) == "go" else issue


def _ask(row: Row, issue: str, policy: PolicySet, ledger: Ledger, now: datetime, control_issue: str | None,
         repeated: dict[str, tuple[str, int]]) -> dict:
    """An ask as its item: an agent's, a late wait's (one whose work closes on its own says by when), a decision of its
    own, or a word's."""
    shape = row.data.get("shape")
    needs_ = str(row.data.get("needs") or "")
    rule_ = str(row.data.get("rule") or "")
    item = _item("ask", "Ask", "ask", issue, "", id=row.id, since=row.opened.isoformat(),
                 child=str(row.data.get("child") or "") or None,     # its own ask issue (core.asks `own_issue`)
                 rule=cited(rule_), on=list(row.data.get("who") or []))
    if row.data.get("asked_by"):
        item["words"], who = _agent_ask(row, issue)
        item["text"] = str(row.data.get("what") or f"{who} asks on {issue}.")
        item["sub"] = f"Asked by {who}."
        item["by"] = {"name": who, "kind": "agent"}
        item["none"] = "If no answer: it waits for you."
        rec = row.data.get("recommended")
        item["forming"] = {"word": rec} if rec else None
        if needs_ == "test":                    # a look: its kit, on its own page (cli/look.py, STK-4844)
            item["acts"].append({"label": "Open the look kit", "look": issue})
    elif row.data.get("timeout"):
        item.update(kind="late", tag="Late", tone="late")
        item["words"], item["appetite"], item["acts"] = _replies(row, issue, shape)
        item["text"] = (shape or {}).get("what") or f"{issue} waits past its limit."
        item["sub"] = (shape or {}).get("why") or _raised_why(row, ledger)
        item["none"] = f"If no answer: {(shape or {}).get('if_no_answer') or 'it stays where it is.'}"
        closes = needs_you.closes_at(row, policy, ledger)
        item.update(state=ask_state(row), deadline=deadline(row, policy, ledger, now))
        if closes is not None:
            item.update(when=closes.isoformat(), when_text=f"by {_clock(closes, policy)}")
            return item
    else:
        own = bool(row.data.get("replies"))
        tag = "Decide" if own else "Ask" if rule_.startswith(appetite.RULE) or rule_.startswith("checks.") \
            or rule_ == gate.CONSENT_RULE else TAGS.get(asks.word(needs_), "Ask")
        item.update(kind="decide" if own else asks.word(needs_) if tag in TAGS.values() else "ask", tag=tag,
                    tone="word" if tag in TAGS.values() else "ask")
        if own:
            text = row.data.get("what") or "The quiet period asks how to use it."
            rec = (shape or {}).get("recommended")
            item["words"] = [_w(r, issue, f"Your answer: {r}.", primary=r == rec) for r in row.data["replies"]]
            if item["words"] and not any(w["primary"] for w in item["words"]):
                item["words"][0]["primary"] = True
        else:
            text = (shape or {}).get("what") or f"{issue} waits for {asks.wanted(needs_)}."
            item["words"], item["appetite"], item["acts"] = _replies(row, _said_on(item, needs_, control_issue),
                                                                     shape)
        item["text"] = text
        item["sub"] = (shape or {}).get("why") or _raised_why(row, ledger)
        none = (shape or {}).get("if_no_answer")
        item["none"] = f"If no answer: {none}" if none else "If no answer: it waits for your word."
        word = next((w["word"] for w in item["words"] if w["primary"]), None)
        item["forming"] = {"word": word} if word and word in ("release", "go", "ship") else None
    item["state"] = ask_state(row)
    if (left := deputies.left_reason(row, ledger)) is not None:     # its box: why its person's deputy left it
        item["decided"] = LEFT_LINE.format(reason=left.rstrip("."))
    if isinstance(row.data.get("summary"), dict):       # a ship ask's summary (core.ship_summary, STK-4844),
        fresh = shipper.summary_now(row, policy, ledger, now) if row.closed is None else None
        said = fresh or row.data["summary"]             # worked out again while it stands: `ship all` deploys
        item["summary"] = ship_summary.lines(said)      # what waits when it is said
        item["summary_at"] = said.get("at") or row.opened.isoformat()
    if item["deadline"] is None:
        item["deadline"] = deadline(row, policy, ledger, now)
    if row.state == "unposted":
        item["notes"].append(UNPOSTED)
        item["acts"].append({"label": "Try again now", "retry": row.id})
    if issue in repeated:
        word, n = repeated[issue]
        item["repeated"] = {"says": f"Asked {n} times for {asks.word(word)} on {issue}, each while the one before "
                                    "still stood: answer the newest, and close the older ones' issues.",
                            "rule": REPEATED}
    if issue != control_issue:
        _about(item, policy, _request(ledger, issue))
    if item["forming"] is not None:
        item["forming"]["klass"] = item["klass"]
    return item


def ask_items(policy: PolicySet, ledger: Ledger, person: str, now: datetime, skip: set[str],
              control_issue: str | None) -> tuple[list[dict], list[dict]]:
    """The asks open for `person` (core.needs_you `asked`): (those that block until they answer, those that settle on their
    own)."""
    make = items(policy, ledger, person, now, control_issue)
    now_, settles = needs_you.asked(policy, ledger, person, skip)
    return [make(n) for n in now_], [make(n) for n in settles]


# --- releases -----------------------------------------------------------------------------------------------------------
def _consent_line(row: Row, policy: PolicySet, klass: str | None) -> tuple[bool, str]:
    """(it may be released in one word with others, what its consent says)."""
    if not policy.consent_of(klass or policy.default_class):
        return True, "Its class needs no consent lines."
    check = row.data.get("consent_check")
    if check is None:
        return False, "Mandately has not read its consent yet."
    if check.get("missing"):
        return False, f"Its consent lacks {', '.join(check['missing'])}. Add them to its description first."
    return True, "Its consent has every line its class needs."


def _release(row: Row, key: str, policy: PolicySet) -> dict:
    ready, consent = _consent_line(row, policy, row.impact)
    review = row.data["route"].get("start") == "review"
    item = _item("release", "Release", "word", key, row.data.get("title") or f"{key} waits for a release.",
                 since=row.opened.isoformat(), ready=ready, drafted=plans.draft(row) is not None,
                 rule=rule("classes.yml", f"{row.impact or policy.default_class}.start"),
                 on=list(row.data["route"].get("holders") or []),
                 sub=consent + (" The Reviewer may release it too." if review else ""),
                 none="If no answer: it waits for your release.",
                 words=[_w("release", key, f"Work on {key} starts, within its consent.", primary=True),
                        _hold(key)],
                 acts=[{"label": "Edit", "form": key}])
    _about(item, policy, row)
    item["forming"] = {"word": "release", "klass": item["klass"]}
    return item


def releases(policy: PolicySet, ledger: Ledger, person: str, now: datetime, control_issue: str | None) -> list[dict]:
    """The releases on this person's Needs you as the Inbox draws them (core.needs_you `listed_releases`, which
    Overview's `release` counts)."""
    make = items(policy, ledger, person, now, control_issue)
    return [make(n) for n in needs_you.listed_releases(policy, ledger, person, now, control_issue)]


def batch(items: list[dict]) -> dict | None:
    """One `release` for every release item whose consent passes, said on the first of them, when there are 2 or
    more (core.commands: a word that names issues is said for each); "each confirmed by the Planner's draft" when the
    Planner drafted each (core.plans `draft`)."""
    ready = [i for i in items if i["kind"] == "release" and i.get("ready")]
    if len(ready) < 2:
        return None
    keys, drafted = [i["issue"] for i in ready], all(i["drafted"] for i in ready)
    return {"issues": keys, "on": keys[0], "text": f"release {' '.join(keys)}", "label": f"Release {len(keys)}",
            "does": f"One release naming {_names(keys)}, given as you. Each starts within its consent.",
            "head": f"Release {len(keys)} ready", "drafted": drafted,
            "hint": f"{', '.join(keys)}: " + ("each confirmed by the Planner's draft." if drafted else
                                             "each one's consent has every line its class needs."),
            "rule": rule("people.yml", "roles.release")}


def _names(keys: list[str]) -> str:
    return keys[0] if len(keys) == 1 else f"{', '.join(keys[:-1])} and {keys[-1]}"


# --- steps, strays, ask issues and host work ----------------------------------------------------------------------------
def later_choices(policy: PolicySet, now: datetime) -> list[dict]:
    """Not now's times: each a number of hours (core.steps LATER_HOURS) and when the step comes back."""
    return [{"hours": h, "label": _n(h, "hour", "hours") if h < 24 else _n(h // 24, "day", "days"),
             "until": (now + timedelta(hours=h)).isoformat(), "until_text": _clock(now + timedelta(hours=h), policy)}
            for h in steps.LATER_HOURS]


def later_says(policy: PolicySet, key: str, until: datetime) -> str:
    """What the page says once a step is out of the Inbox."""
    return f"{key} is out of your Inbox until {_clock(until, policy)}. Its due time still counts."


def _step(row: Row, key: str, policy: PolicySet, ledger: Ledger, person: str, now: datetime) -> dict:
    """A step of this person's (core.needs_you `own_steps`), handed to `mand runner steps` on their machine; one with no
    command also takes its reply word here, Done, as a word through the page (core.words). Not now takes the step out
    of the Inbox until the time they choose. Its own words say what it is; its request, with its class, is named under
    them, never as its title: six steps of one request read as one item six times (2026-12-04, STK-4916 to
    STK-4924)."""
    request = row.data.get("request")
    reply = str(row.data.get("reply") or "done")
    command = row.data.get("command")
    sub = ("Only a person can do this. Run it on your own machine: the runner shows the command and runs it on "
           "your yes. Any secret it reads stays there. Mandately records that the step ran."
           if command else f"Only a person can do this. Do it, then say {reply} here, or reply `{reply}` with the "
                           "runner on your own machine.")
    done = _w(reply, key, f"{key} closes on Mandately's next pass, as the same reply on the board closes it.",
              primary=True)
    off = {"label": "Run", "off": RUN_OFF}
    item = _item("step", "Step", "step", key, row.data.get("what") or row.data.get("title") or key,
                 since=row.opened.isoformat(), sub=sub, code=RUNNER, command=command, reply=reply,
                 rule=rule("lifecycle.yml", "step"), on=[person],
                 none=f"If no answer: {request} waits." if request else "If no answer: it waits.",
                 words=[] if command else [done],
                 acts=([off] if command else []) + [{"label": "Not now", "later": later_choices(policy, now)}])
    req = _request(ledger, request) if request else None
    if req is not None:
        item["sub"] = f"For {request}: {req.data.get('title') or request}. {sub}"
    item["sends"] = steps.sends_back(row.data.get("returns"), request, key) if command else None
    item = _about(item, policy, req)
    item["title"] = None
    return item


# --- Run from the page (STK-4844) ---------------------------------------------------------------------------------------
RUN_OFF = (f"Run shows here while your runner watches: start `{RUNNER} --watch` on your own machine. This page runs no "
           "command.")


def ran_says(r: dict, key: str, reply: str, policy: PolicySet, closed: bool = False) -> str:
    """What the page says of the runner's word on a Run (core.steps `ran`), as soon as it lands: on the step while it
    is open, and under Ran from the page once it `closed` (`ran_items`). A run that did not work leaves its step open
    (core.steps NOT_DONE)."""
    where = f"on {r['runner']} " if r.get("runner") else ""
    when = _clock(r["at"], policy)
    if r.get("result") == "refused":
        return f"Not run {where}at {when}: {r.get('why') or 'the runner refused it'}. Check the step, then press Run again."
    if r.get("result") == steps.LAPSED:
        return f"Not run: {r.get('why') or steps.LAPSED_WHY}, at {when}. Press Run again while your runner watches."
    code = f"exit code {r['exit']}" if r.get("exit") is not None else "no exit code"
    held = "" if r.get("matched") is None else ", and its output contained the expected text" if r["matched"] else \
        ", and its output did not contain the expected text"
    held += but_why(r)
    if r.get("result") == "unposted":
        return f"Ran {where}at {when}: {code}{held}. Its reply was not posted: {r.get('why') or 'the board refused it'}."
    ran = f"Ran {where}at {when}: {code}{held}."
    if r.get("result") == "ok":
        return f"{ran} It replied `{reply}`, and {key} " + ("closed." if closed else "closes on Mandately's next pass.")
    if closed:
        return f"{ran} It did not work, and {key} is closed."
    return f"{ran} It replied `{steps.NOT_DONE}`, so {key} stays open: fix what it checks, then press Run again."


def but_why(r: dict) -> str:
    """What made a run that exited well not work, as its runner said it (runner/person.py `collect`): the files its step
    sends back, missing or not sent, after ", but"; else nothing."""
    return f", but {r['why']}" if r.get("why") and r.get("result") == "failed" else ""


def run_state(item: dict, policy: PolicySet, ledger: Ledger, person: str, now: datetime) -> dict:
    """A step item with what Run from the page says now, read from the marks at `now` (a stored screen's read keeps
    none of it, `said_on`): Run while the person's runner watches (core.steps `watching`), the Run they pressed until
    their runner takes it, and what their runner did with it (`ran_says`); else the off act, `RUN_OFF`. A run that did
    not work is `failed` instead (`failed_box`), the box that stands out on the step, kept while the watch's finding on
    it is open (`failed_run`). A Run the runner took and still runs is Running, off, with where and since when (core.steps
    `runs_taken`), and no box for an earlier run; one its runner stopped seeing says so, and Run is offered again. A step
    with no command takes its reply here instead, and is left as it is."""
    if item.get("kind") != "step" or not item.get("command"):
        return item
    key, reply = item["issue"], item.get("reply") or "done"
    asked = steps.runs_asked(ledger, person, now).get(key)
    landed = steps.replies(ledger, person, now).get(key)
    taken = steps.runs_taken(ledger, person, now).get(key) if asked is None else None
    notes = [n for n in item.get("notes") or [] if not n.startswith(RAN_NOTE)]
    failed, going = None, bool(taken and taken["going"])   # a run going: what an earlier one did is not the step's now
    if taken is not None and not going:
        notes.append(RAN_NOTE + taken_says(taken, policy))
    if not going and landed is not None and asked is None:
        if steps.worked(landed) is False:
            failed = failed_box(ran_says(landed, key, reply, policy))
        else:
            notes.append(RAN_NOTE + ran_says(landed, key, reply, policy))
    elif not going and asked is None and (last := failed_run(ledger, key)) is not None:
        failed = failed_box(failed_says(last, key, policy))
    acts = [a for a in item["acts"] if "run" not in a and "off" not in a]
    runner = steps.runner_of(ledger, person) or "your machine"
    if asked is not None:
        at = datetime.fromisoformat(asked["at"])
        run = {"label": "Run", "run": key, "asked_at": asked["at"], "withdraw": "Take back",
               "said": f"You pressed Run at {_clock(at, policy)}. Your runner on {runner} runs it on its next look, "
                       f"and its reply shows here. It lapses at {_clock(at + steps.RUN_LAPSE, policy)} if your runner "
                       "has not taken it."}
    elif going:
        run = {"label": "Running", "off": f"Your runner on {taken.get('runner') or runner} took it at "
                                          f"{_clock(taken['at'], policy)} and is running it now. Its reply shows "
                                          "here when it ends."}
    elif steps.watching(ledger, person, now):
        run = {"label": "Run", "run": key, "runner": runner,
               "does": f"Your runner on {runner} runs this command, as if you typed yes there. Any secret it reads "
                       "stays on that machine, and its reply shows here." + (f" {item['sends']}" if item.get("sends")
                                                                             else "")}
    else:
        run = {"label": "Run", "off": RUN_OFF}
    return {**item, "notes": notes, "acts": [run, *acts], "failed": failed}


RAN_NOTE = "Your runner: "


def taken_says(taken: dict, policy: PolicySet) -> str:
    """A taken Run its runner stopped seeing before it told what became of it (core.steps `runs_taken`)."""
    where = f"on {taken['runner']} " if taken.get("runner") else ""
    return (f"Took it {where}at {_clock(taken['at'], policy)} and stopped before it replied, so nothing says how it "
            "ended. Check what the command does before you run it again.")

# A step's last run that did not work, as the box on the step says it (`failed_box`): its output never left the
# machine that ran it (the owner's decision of 2026-12-06), so the box says where to see it.
FAILED_TITLE = "Its last run did not work"
SEE_OUTPUT = "To see what it printed, run the command in your own terminal. The output stays on your machine."


def failed_box(says: str) -> dict:
    """The box on a step whose last run did not work, which the page draws so it stands out: FAILED_TITLE, what the
    run did (`ran_says`, `failed_says`) and where to see what it printed (SEE_OUTPUT)."""
    return {"title": FAILED_TITLE, "says": says, "see": SEE_OUTPUT}


def failed_run(ledger: Ledger, key: str) -> dict | None:
    """The step's last run that did not work (core.steps `failures`) while the watch's `failed_steps` finding on it is
    open (core.health), which outlives the runner's word on it (core.steps RAN_KEEP); else None."""
    row = ledger.get(health.finding_id("failed_steps", f"board:{key}"))
    return steps.failures(ledger).get(key) if row is not None and row.closed is None else None


def failed_says(r: dict, key: str, policy: PolicySet) -> str:
    """What the step says of its last run that did not work once the runner's word on it has gone (`failed_run`)."""
    where = f"on {r['runner']} " if r.get("runner") else ""
    code = f"exit code {r['exit']}" if r.get("exit") is not None else "no exit code"
    held = (", and its output did not contain the expected text" if r.get("matched") is False else "") + but_why(r)
    return f"Ran {where}at {_clock(r['at'], policy)}: {code}{held}. {key} stays open until its command is fixed and " \
           "it runs again."


def ran_items(policy: PolicySet, ledger: Ledger, person: str, now: datetime) -> list[dict]:
    """The runner's word on each Run the person pressed whose step has closed since, within RAN_KEEP (core.steps
    `replies`): the reply that closed it, shown once it lands, apart from what waits on them. Each is an item as the
    Inbox draws every other (`_item`, the feed's card): its tag, the step, its class, where and when it ran, the step's
    title, what the run did (`ran_outcome`), the command that ran and `Open on the board`; `says` is the whole
    sentence as the step said it while open (`ran_says`)."""
    out = []
    for key, r in sorted(steps.replies(ledger, person, now).items(), key=lambda kv: kv[1]["at"], reverse=True):
        row = steps.step_row(ledger, key)
        if row is None or row.closed is None:
            continue
        reply = str(row.data.get("reply") or "done")
        tag, tone, outcome = ran_outcome(r, key, reply)
        where = f"on {r['runner']} " if r.get("runner") else ""
        command = row.data.get("command") or None
        item = _item("ran", tag, tone, key, outcome, id=f"ran:{key}", title=row.data.get("what") or row.data.get(
                     "title") or key, since=r["at"].isoformat(), code=command, command=command,
                     rule=rule("core/steps.py", "RAN_KEEP"), acts=[_open(key)], result=r.get("result"),
                     at=r["at"].isoformat(), says=ran_says(r, key, reply, policy, closed=True))
        work = _request(ledger, str(row.data.get("request") or "").upper()) if row.data.get("request") else None
        item["klass"] = work.impact if work is not None else None
        item["klass_name"] = class_name(policy, item["klass"])
        item["age"] = f"{where}at {_clock(r['at'], policy)}"
        out.append(item)
    return out


def ran_outcome(r: dict, key: str, reply: str) -> tuple[str, str, str]:
    """(its tag, its tone, what it did) for a Run whose step has closed, as its card in Ran from the page says it, where
    and when in its head (`ran_items`): `Ran` and its exit code, its expected text and its reply; `Did not work`, a
    problem's tone; `Not run`, when the runner refused it or it lapsed."""
    if r.get("result") in ("refused", steps.LAPSED):
        why = r.get("why") or ("the runner refused it" if r.get("result") == "refused" else steps.LAPSED_WHY)
        return "Not run", "prob", f"{why[:1].upper()}{why[1:]}."
    code = f"Exit code {r['exit']}" if r.get("exit") is not None else "No exit code"
    held = "" if r.get("matched") is None else ", and its output contained the expected text" if r["matched"] else \
        ", and its output did not contain the expected text"
    held += but_why(r)
    if r.get("result") == "unposted":
        return "Ran", "step", f"{code}{held}. Its reply was not posted: {r.get('why') or 'the board refused it'}."
    if r.get("result") == "ok":
        return "Ran", "step", f"{code}{held}. It replied `{reply}`, and {key} closed."
    return "Did not work", "prob", f"{code}{held}. It did not work, and {key} is closed."


# --- your deputy (STK-4985) ---------------------------------------------------------------------------------------------
DEPUTY_TAGS = {deputies.COUNTED: "Said {word}", deputies.REFUSED: "Did not count", deputies.LEFT: "Left for you",
               "with": "With your deputy", "back": "Set back"}
DEPUTY_RULES = {deputies.COUNTED: rule("people.yml", "consent"), deputies.REFUSED: rule("core/deputies.py", "judge"),
                deputies.LEFT: rule("core/deputies.py", "leave"), "with": rule("core/deputies.py", "routed"),
                "back": rule("core/deputies.py", "escaped")}
HOLD_DOES = "Holds {work} and sets your deputy back until its row in people.yml changes."
LEFT_LINE = "Your deputy left this for you: {reason}."


def said(word: str) -> str:
    """A deputy's word as its card's tag names it: an ask's option is kept as the ask wrote it, so STK-5000's
    `changes: on /standards, ...` was kept as `changes: <what to fix>`, and its tag reads Said changes."""
    return word.split(":", 1)[0].strip()


def _first_rest(text: str) -> tuple[str, str]:
    first, _, rest = str(text or "").strip().partition("\n")
    return first.strip(), rest.strip()


def deputy_items(policy: PolicySet, ledger: Ledger, person: str, now: datetime) -> list[dict]:
    """What `person`'s deputy did for them over the last 7 days, and each older ask that still waits, newest first
    (core.deputies `record`, `SHOWN`): one card per ask that went to it, and one per act on no ask, each the feed's card
    (`_item`). Its tag the state (`DEPUTY_TAGS`); its head the work, the ask's own issue, when and the class; what it
    asks the ask's head line; its box the line that decided it (the standing consent line that let the word count, the
    rule that refused it, the reason it left the ask, or the escape that set it back) and what the deputy checked,
    folded; its foot `Open on the board`, `hold` on a counted word while the work is open (said where the word was, so
    it holds the work and is an escape, core.deputies `escaped`; on closed work it would hold nothing, the owner's look
    of 2026-12-07) and `Answer it` on an ask left for them that still waits, which opens its card in Blocked until you
    answer."""
    out = []
    for e in deputies.record(policy, ledger, person, now):
        act, ask = e.act, e.ask
        work = ask.refs[0].removeprefix("board:") if ask is not None and ask.refs else str(act.data.get("ref") or "")
        on = (asks.own_issue(ask) if ask is not None else None) or str(act.data.get("on") or act.data.get("ref"))
        head = asks.HEAD.match(str(ask.data.get("head") or "")) if ask is not None else None
        word = str(act.data.get("word") or "") if act is not None else ""
        item = _item("deputy", DEPUTY_TAGS[e.state].format(word=said(word)), "prob" if e.state == "back" else "word", work,
                     head["what"] if head else str(ask.data.get("head") or "") if ask is not None else
                     f"Said on {on}.", id=f"deputy:{ask.id if ask is not None else act.id}", state=None,
                     since=e.at.isoformat(), rule=DEPUTY_RULES[e.state], acts=[_open(on)], deputy=e.state)
        item["also"] = on if on and on.upper() != work.upper() else None
        item["age"] = f"at {_clock(e.at, policy)}"
        if act is not None:
            _, rest = _first_rest(act.data.get("text") or "")
            item["checked"] = (act.data.get("checked") if e.state == deputies.LEFT else rest) or None
            item["decided"] = (
                f"{_cap(e.escape.reason)}" if e.state == "back" and e.escape is not None else
                f"Counted under {act.data.get('by')}." if e.state == deputies.COUNTED else
                f"{_cap(str(act.data.get('why') or ''))}.")
        req = _request(ledger, work)
        if e.state == deputies.COUNTED and req is not None and req.closed is None:
            item["words"] = [_w("hold", str(act.data.get("ref") or on), HOLD_DOES.format(work=work))]
        if e.state == deputies.LEFT and ask is not None and ask.closed is None:
            item["acts"].append({"label": "Answer it", "answer": ask.id})
            item["on"] = [person]
        _about(item, policy, req)
        out.append(item)
    return out


def _stray(row: Row, key: str, policy: PolicySet, person: str) -> dict:
    item = _item("stray", "Assigned", "ask", key, row.data.get("title") or key,
                 since=row.data["stray"]["at"], rule=rule("core/intake.py", "open_strays"), on=[person],
                 sub="Assigned to you, and it is neither an ask nor a step, so no agent takes it.",
                 none="If no answer: it stays with you until it goes to an agent or becomes an ask.",
                 acts=[_open(key)])
    return _about(item, policy, row)


def _ask_issue(row: Row, key: str, policy: PolicySet, person: str) -> dict:
    """An ask issue on the board assigned to this person (core.needs_you `ask_issues`): its replies are on the issue."""
    item = _item("ask_issue", "Ask", "ask", key, row.data.get("title") or key, since=row.opened.isoformat(),
                 rule=rule("lifecycle.yml", "asks.metadata"), on=[person],
                 sub="An ask filed on your board. Its replies are on the issue.",
                 none="If no answer: it waits for you.", acts=[_open(key, "Answer on the board")],
                 parent=str(row.data.get("parent") or "").upper() or None)   # the work it asks about
    return _about(item, policy, row)


def _host(row: Row, key: str, policy: PolicySet, person: str) -> dict:
    """Host-session work nobody took yet (core.needs_you `hosts`): the owner's, since a host session runs on their
    machine."""
    item = _item("host", "Host", "step", key, row.data.get("title") or key, since=row.opened.isoformat(),
                 rule=rule("lifecycle.yml", "hosts"), on=[person],
                 sub="Work for a host session on your machine. It starts when a session takes it on the board.",
                 none="If no answer: it waits for a session.", acts=[_open(key)])
    return _about(item, policy, row)


def _waits(row: Row, key: str, on: str, policy: PolicySet, person: str) -> dict:
    """Open work whose `Waits on:` words (`on`) name the person (core.needs_you `waits`): only they move it."""
    item = _item("waits", "Waits on you", "step", key, row.data.get("title") or key,
                 since=row.opened.isoformat(), sub=f"It waits on you: {on}",
                 rule=rule("lifecycle.yml", "waits"), on=[person],
                 none="If no answer: it waits.", acts=[_open(key)])
    return _about(item, policy, row)


def ahead(items: list[dict], policy: PolicySet, ledger: Ledger, control_issue: str | None) -> None:
    """Mark on each item what the Inbox written as text reads beside it: `refused`, what a person's `release` of the
    work would be refused for now (core.engine `consent_gaps`, the check the word meets, in its `lacking` words;
    the control plane's cp/steps/needs_you.py:664-665, from its intake's `release_refused`); and `about`, the work an
    ask on its own issue (`child`), or an ask issue (`parent`), asks about, while that work is open and not standing,
    which the control plane's row held (:654-657)."""
    for i in items:
        gaps = engine.consent_gaps(f"board:{i['issue']}", policy, ledger) if i["kind"] == "release" else []
        if gaps:
            i["refused"] = engine.lacking(i["issue"], gaps, policy, ledger)
        work = i["issue"] if i.get("child") else i.get("parent") if i["kind"] == "ask_issue" else None
        row = _request(ledger, work) if work else None
        if row is not None and row.closed is None and not needs_you.standing(row, control_issue):
            i["about"] = work


# --- problems -----------------------------------------------------------------------------------------------------------
SIGNIN_FIX = ("On the daemon's machine, make the token again as the install guide's step \"Give the daemon Claude "
              "Code\" says: run `claude setup-token`, sign in, and save the token it prints. Then run `mand ready` "
              "there: it proves the sign-in.")


def rerun_does(key: str) -> str:
    """Rerun's question, before anything is asked."""
    return f"Rerun {key} now? Mandately checks the sign-in first, and the run starts only if Claude answers."


def rerun_said(key: str, at: datetime, policy: PolicySet, who: str = "You") -> str:
    """What the page says once the rerun is asked: the answer's line, and the problem's note until the check answers,
    in one sentence, so the read the stack pushes after the answer swaps nothing a person can see."""
    return (f"{who} asked for a rerun of {key} at {_clock(at, policy)}. It starts once the setup check on the daemon's "
            "machine proves the sign-in.")


def _rerun_note(r: rerun.Rerun, key: str, person: str, policy: PolicySet) -> str:
    """Where a rerun asked on the problem stands (core.rerun)."""
    who = "You" if policy.person(r.by) == person else r.name
    if r.state == "asked":
        return rerun_said(key, r.at, policy, who)
    if r.state == "started":
        return (f"The setup check proved the sign-in at {_clock(r.checked or r.at, policy)}, and {r.agent}'s run on "
                f"{key} started again. This problem clears once a run there ends well.")
    return (f"The rerun {'you' if who == 'You' else who} asked for started nothing at "
            f"{_clock(r.checked or r.at, policy)}. {_cap(r.why)}.")


def _signin(row: Row, key: str, policy: PolicySet, ledger: Ledger, person: str) -> dict:
    """An issue whose agent run failed on the model's sign-in (core.intake `signin`), for the owner."""
    s = row.data["signin"]
    acts, notes = _rerun_acts(key, rerun.of(ledger, key), person, policy)
    item = _item("signin", "Problem", "prob", key,
                 f"{s.get('agent') or 'An agent'} could not run on {key}: your model account refused Claude "
                 "Code's sign-in.", since=s.get("at"), problem=True, fix=SIGNIN_FIX,
                 rule=rule("core/rerun.py", "gated"), on=list(policy.owner),
                 by={"name": s.get("agent"), "kind": "agent"} if s.get("agent") else None,
                 rank="every agent run there fails until the sign-in works",
                 sub="Every agent run on that machine fails the same way until the sign-in works. Nothing was "
                     "changed.",
                 acts=acts, notes=notes)
    return _about(item, policy, row)


def _rerun_acts(key: str, asked: rerun.Rerun | None, person: str, policy: PolicySet) -> tuple[list[dict], list[str]]:
    """A sign-in problem's acts and notes, from the rerun asked on it (core.rerun `of`)."""
    acts = [{"label": "Show the steps", "show": "fix"}]
    if asked is None or asked.state != "asked":         # a rerun waits: nothing more to ask until the check answers
        acts.append({"label": "Rerun", "rerun": key, "does": rerun_does(key)})
    return acts, [_rerun_note(asked, key, person, policy)] if asked else []


def _ship(row: Row, ask: Row, policy: PolicySet, ledger: Ledger) -> dict:
    """A ship that failed while its ask stands (cli/overview `card`, core.needs_you `ships`), with that ask's replies, for
    whoever holds `ship`."""
    f = overview_cli.card(row, ask)
    waiting = asks.waiting(f["issue"], ledger)
    raised = cited(waiting[0].data.get("rule")) if waiting else rule("ship.yml", "smoke")
    return _item("ship_failed", "Problem", "prob", f["issue"], f["head"], id=f["id"], since=f["at"], problem=True,
                 rule=raised if raised != ASKS else rule("ship.yml", "smoke"), on=policy.holders("ship"),
                 sub=f["why"] or "The check after the deploy failed.", rank="a deploy failed",
                 none=f"If no answer: {f['none'] or 'nothing is rolled back, and the next ship waits.'}",
                 words=f["words"])


def ship_items(policy: PolicySet, ledger: Ledger, person: str) -> tuple[list[dict], set[str]]:
    """Each ship that failed while its ask stands, for whoever holds `ship`; and the ids of the asks they stand for, so
    those are not listed twice (core.needs_you `ships`)."""
    failed, skip = needs_you.ships(policy, ledger, person)
    return [_ship(n["row"], n["ask"], policy, ledger) for n in failed], skip


def items(policy: PolicySet, ledger: Ledger, person: str, now: datetime, control_issue: str | None):
    """What makes each of core.needs_you's items into the row the Inbox draws, by its kind."""
    repeated = _repeated(ledger)

    def make(n: dict) -> dict:
        row, key, kind = n["row"], n["issue"], n["kind"]
        if kind == "ask":
            return _ask(row, key, policy, ledger, now, control_issue, repeated)
        if kind == "ship_failed":
            return _ship(row, n["ask"], policy, ledger)
        if kind == "release":
            return _release(row, key, policy)
        if kind == "signin":
            return _signin(row, key, policy, ledger, person)
        if kind == "step":
            return _step(row, key, policy, ledger, person, now)
        if kind == "ask_issue":
            return _ask_issue(row, key, policy, person)
        if kind == "stray":
            return _stray(row, key, policy, person)
        if kind == "host":
            return _host(row, key, policy, person)
        return _waits(row, key, n["wait"].on, policy, person)
    return make


# --- what settles on its own --------------------------------------------------------------------------------------------
def _holds(row: Row, person: str, policy: PolicySet) -> bool:
    return person in policy.owner or person in ((row.data.get("route") or {}).get("holders") or [])


def delegated_items(policy: PolicySet, ledger: Ledger, person: str) -> list[dict]:
    """Work Mandately put to the Reviewer (core.delegation): its agree starts it, else this person is asked."""
    wait = delegation.timeout((policy.selection or {}).get("params") or {})
    out = []
    for p in delegation.waiting(ledger):
        if not _holds(p.row, person, policy):
            continue
        key, by = _key(p.row.id), p.at + wait
        item = _item("delegated", "Release", "word", key, p.row.data.get("title") or key, since=p.at.isoformat(),
                     when=by.isoformat(), when_text=f"by {_clock(by, policy)}",
                     rule=rule("selection.yml", "params.delegated_release"),
                     on=list((p.row.data.get("route") or {}).get("holders") or []),
                     sub=f"Release by delegation: Mandately put it to the Reviewer ({p.rule}). The Reviewer's agree "
                         "starts it.",
                     none=f"With an objection, or no answer by {_clock(by, policy)}: you are asked to release it.",
                     words=[_w("release", key, f"Work on {key} starts now, before the Reviewer answers.",
                               label="Release now", primary=True), _hold(key)])
        out.append(_about(item, policy, p.row))
    return out


def after_items(policy: PolicySet, ledger: Ledger, person: str) -> list[dict]:
    """Released work that waits on an `after` naming open issues: core.reactions wakes it once they all close. Host-session
    work is left out: it waits for a session, and Needs you lists it once (core.needs_you `hosts`, STK-3502)."""
    out = []
    for row in sorted(ledger.rows(kind="request"), key=lambda r: (r.opened, r.id)):
        if row.closed is not None or (row.data.get("route") or {}).get("kind") == "host" \
                or not _holds(row, person, policy):
            continue
        keys = list(dict.fromkeys(k.upper() for k in ISSUE.findall(checks.after_of(row, policy))))
        waiting = [k for k in keys if (r := ledger.get(f"board:{k}")) is not None and r.closed is None]
        if not waiting or not intake.released(row, policy, ledger):
            continue
        key = _key(row.id)
        item = _item("after", "After", "ask", key, row.data.get("title") or key, since=row.opened.isoformat(),
                     when=None, when_text=f"once {_names(waiting)} {'closes' if len(waiting) == 1 else 'close'}",
                     rule=rule("lifecycle.yml", "waits"), on=list((row.data.get("route") or {}).get("holders") or []),
                     sub=f"It comes after {_names(waiting)}. Mandately wakes it once "
                         f"{'that closes' if len(waiting) == 1 else 'they all close'}.",
                     none="Nothing needs you: it starts on its own.", acts=[_open(key)])
        out.append(_about(item, policy, row))
    return out


def named(items: list[dict], names: dict[str, str], agents: dict[str, str] | None = None) -> list[dict]:
    """Each item with the people it waits on, each once, in its order: {id, name}, by the names `names` gives (cli/overview
    `names`, read with the screen; the page's request names them again by Multica's names, `renamed`); and the agent
    or person who asked it (`by`) by the name the page gives them (`agents`, core.names `agent_names`, as Record and
    Company name an agent's account), not `multica-agent:<uuid>`."""
    for i in items:
        i["waits_on"] = [{"id": p, "name": names.get(p) or p} for p in dict.fromkeys(i["on"]) if p]
        raw = (i.get("by") or {}).get("name")
        if raw and (called := (agents or {}).get(raw) or names.get(raw)) and called != raw:
            i["by"] = {**i["by"], "name": called}
            i["sub"] = i["sub"].replace(raw, called) if i.get("sub") else i.get("sub")
    return items


def renamed(found: dict, names: dict[str, str]) -> dict:
    """The Inbox as stored, with each person it waits on named as Multica names them where `names` (people.yml's id ->
    the name the board gives, at a sign-in) has them: a stored screen holds the names it was read with."""
    def again(items: list[dict]) -> list[dict]:
        return [{**i, "waits_on": [{**w, "name": names.get(w["id"]) or w["name"]} for w in i.get("waits_on") or []]}
                for i in items]
    out = {**found, **{k: again(found.get(k) or []) for k in ("now", "settles", "coming")},
           **({"deputy": {**found["deputy"], "items": again(found["deputy"]["items"])}} if found.get("deputy") else {}),
           "name": names.get(found.get("person")) or found.get("name")}
    for lever in ("watch", "hold"):                 # who said `watch` or `hold`
        if found.get(lever):
            out[lever] = {**found[lever], "by": names.get(found[lever].get("id")) or found[lever]["by"]}
    if found.get("team"):
        theirs = found["team"]
        out["team"] = {**theirs, "now": again(theirs.get("now") or []),
                       "name": names.get(theirs.get("person")) or theirs.get("name")}
    return out


def _settled_order(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda i: (i.get("when") is None, i.get("when") or "", i["id"]))


def watch_line(n: int) -> str:
    """The watch week's line (core.control `watching`): what would have reached the person, kept here unposted."""
    return (f"{_n(n, 'ask', 'asks')} would have reached you; each stays here, unposted, until rules are on." if n else
            "Nothing would have reached you yet. What waits for you shows here, unposted, until rules are on.")


def levers(policy: PolicySet, ledger: Ledger, control_issue: str | None, names: dict[str, str]) -> dict:
    """The control issue's levers the Inbox says (core.control `levers`): the watch week, with the person who said
    `watch`, and a hold that stands, with who said it; each None when it does not stand."""
    lv = control.levers(control_issue, ledger)
    said = lambda t: {"id": policy.person(t.actor), "by": names.get(policy.person(t.actor)) or t.actor,  # noqa: E731
                      "at": t.at.isoformat()}
    return {"watch": said(lv.watching) if lv.watching is not None else None,
            "hold": said(lv.held) if lv.held is not None else None}


def settles_line(items: list[dict], policy: PolicySet) -> str:
    if not items:
        return "Nothing settles on its own now."
    timed = [datetime.fromisoformat(i["when"]) for i in items if i.get("when")]
    by = f" by {_clock(max(timed), policy)}" if timed and len(timed) == len(items) else ""
    return f"{_n(len(items), 'item settles', 'items settle')} on its own{by}. None needs you." if len(items) == 1 \
        else f"{_n(len(items), 'item', 'items')} settle on their own{by}. None needs you."


def retried(got: watch.Retried, issue: str, policy: PolicySet) -> str:
    """What Try again now did on an ask the board did not take (core.watch `retry`), as the person reads it."""
    still = "It stays here, and Mandately tries again on each pass."
    if got.outcome == "posted":
        return f"Posted on {issue} on your board at {_clock(got.at, policy)}. Answer there or here."
    if got.outcome == "refused":
        return f"Not posted: {got.why}. {still}"
    if got.outcome == "withdrawn":
        return f"Nothing to post: {got.why} The ask is closed."
    if got.outcome == "done":
        return f"Already posted on {issue}. Nothing was posted again." if got.why == "open" else \
            "This ask is closed already. Nothing was posted."
    if got.outcome == "off":
        return ("Your rules keep the board's writes for asks off (`writes` in connections.yml), so nothing was posted. "
                "It stays here.")
    if got.outcome == "watching":
        return "It is your watch week, so Mandately posts nothing. The ask stays here until rules are on."
    return f"Not posted this time. {still}"


# --- how asks reach you (11_ui_gaps section 3, "Asks (setup and list)") -------------------------------------------------
def asks_setup(policy: PolicySet, ledger: Ledger) -> dict:
    """How the rules mark an ask issue on the board (lifecycle.yml `asks`), how long a closed ask is kept, and the
    asks the board did not take."""
    marks = [f"`{k}: {v}`" for k, v in sorted(policy.ask_metadata.items())]
    if policy.ask_title is not None:
        marks.append(f"a title that matches `{policy.ask_title.pattern}`")
    marked = (f"An issue on your board is an ask when it has {' or '.join(marks)}." + (
        " Mandately files each ask it raises as one, assigned to the one person it asks." if policy.ask_metadata
        else "") if marks else
              "Your rules mark no board issue as an ask: lifecycle.yml `asks` names no mark. The asks Mandately "
              "raises are comments on the issue they are about.")
    days = policy.retention.get("ask")
    kept = (f"A closed ask is kept {_n(days, 'day', 'days')} on the ledger." if days else
            "The ledger keeps every ask: lifecycle.yml sets no retention for asks.")
    unposted = len(asks.unposted(ledger))
    return {"marked": marked, "kept": kept, "file": "lifecycle.yml",
            "shape": "Every ask says what waits, why it needs a person, the replies with what each does, and what "
                     "happens with no answer.",
            "unposted": f"{_n(unposted, 'ask', 'asks')} your board did not take "
                        f"{'waits' if unposted == 1 else 'wait'} to be posted again." if unposted else None}


# --- the page -----------------------------------------------------------------------------------------------------------
def data(policy: PolicySet, ledger: Ledger, *, person: str, control_issue: str | None, now: datetime) -> dict:
    """Everything the Inbox shows, for `person` (their id under people.yml): what waits on them as core.needs_you `found`
    reads it, ranked."""
    found = needs_you.found(policy, ledger, person, now, control_issue, items(policy, ledger, person, now, control_issue))
    blocked = needs_you.waiting_on(policy, ledger)
    now_ = needs_you.rank(found.now, blocked, now, list(policy.classes))
    ahead(now_, policy, ledger, control_issue)
    once: dict[str, dict] = {}
    for i in found.later:                       # an issue once, as its first item
        once.setdefault(i["issue"], i)
    coming = sorted(needs_you.rank(list(once.values()), blocked, now, list(policy.classes)),
                    key=lambda i: (i["coming"]["day"], i["issue"]))
    settles = needs_you.aged(_settled_order([*delegated_items(policy, ledger, person),
                                             *after_items(policy, ledger, person), *found.settles]), now)
    names, agents = core_names.names(policy, ledger), core_names.agent_names(policy, ledger)
    mine = deputy_items(policy, ledger, person, now) if deputies.of_person(policy, person) is not None else None
    for part in (now_, settles, coming, mine or []):
        named(part, names, agents)
    said = levers(policy, ledger, control_issue, names)
    watching = {**said["watch"], "line": watch_line(len(now_))} if said["watch"] else None
    return {"at": now.isoformat(), "person": person, "name": names.get(person) or person, "now": now_,
            "batch": batch(found.ready), "settles": settles, "coming": coming,
            "settles_line": settles_line(settles, policy),
            "counts": {"now": len(now_), "settles": len(settles)}, "watch": watching, "hold": said["hold"],
            "clear": CLEAR if not now_ else None, "asks": asks_setup(policy, ledger),
            "deputy": None if mine is None else {
                "items": mine, "count": sum(i["deputy"] == deputies.LEFT and any("answer" in a for a in i["acts"])
                                            for i in mine)},
            "rules": {"rank": RANK, "asks": ASKS, "settles": rule("lifecycle.yml", "waits"),
                      "forming": rule("core/proposals.py", "forming"),
                      "watch": rule("core/control.py", "watching"), "hold": rule("core/control.py", "held")}}


def shown(policy: PolicySet, ledger: Ledger, *, person: str, control_issue: str | None,
          now: datetime) -> dict[str, set[str]]:
    """The issues the Inbox shows `person`, now, settling on its own or coming to them on a day (`coming`), each with
    the kinds of its items: what waits on them, which the watch keeps their board Inbox in step with (core.inboxes,
    STK-3042 B35). Work that becomes theirs on a day still waits on them there: its rows stay and they stay
    subscribed."""
    found = data(policy, ledger, person=person, control_issue=control_issue, now=now)
    out: dict[str, set[str]] = {}
    for item in [*found["now"], *found["settles"], *found["coming"]]:
        out.setdefault(item["issue"], set()).add(item["kind"])
    return out


def said_on(found: dict, policy: PolicySet, ledger: Ledger, person: str, now: datetime) -> dict:
    """The Inbox as a stored screen holds it (`data`), with what the person did on it read on top, each from its own
    row or mark, so it shows at once, before the screen is read again: a step they set to Not now leaves it (core.steps
    `later`), an ask Try again now posted loses its note and its act (its row's state), a sign-in problem says
    where the rerun asked on it stands (core.rerun `of`), and a word they gave here that waits for the next pass says
    when (`said_at`), so a redraw shows it given, never as a button to give again (core.words `waiting`, STK-3765)."""
    hidden = steps.later(ledger, now)
    given = {(s.ref, s.text): s.at.isoformat() for _, s in core_words.waiting(ledger) if policy.person(s.actor) == person}
    out = []
    for i in found["now"]:
        if i["kind"] == "step" and i["issue"] in hidden and policy.person(str(hidden[i["issue"]]["by"])) == person:
            continue
        i = dict(i)
        i["words"] = [{**w, "said_at": given[w["issue"], w["text"]]} if (w["issue"], w["text"]) in given else w
                      for w in i["words"]]
        retry = next((a["retry"] for a in i["acts"] if "retry" in a), None)
        row = ledger.get(retry) if retry else None
        if retry and (row is None or row.state != "unposted" or row.closed is not None):
            i["acts"] = [a for a in i["acts"] if "retry" not in a]
            i["notes"] = [n for n in i["notes"] if n != UNPOSTED]
            i["state"] = ask_state(row) if row is not None else i.get("state")
        if i["kind"] == "signin":
            i["acts"], i["notes"] = _rerun_acts(i["issue"], rerun.of(ledger, i["issue"]), person, policy)
        out.append(run_state(i, policy, ledger, person, now))
    if found.get("deputy"):
        found = {**found, "deputy": {**found["deputy"], "items": [
            {**i, "words": [{**w, "said_at": given[w["issue"], w["text"]]} if (w["issue"], w["text"]) in given else w
                            for w in i["words"]]} for i in found["deputy"]["items"]]}}
    watching = {**found["watch"], "line": watch_line(len(out))} if found.get("watch") else None
    return {**found, "now": out, "counts": {**found["counts"], "now": len(out)}, "clear": CLEAR if not out else None,
            "watch": watching, "ran": ran_items(policy, ledger, person, now)}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet, person: str):
    """The Inbox as the page keeps it for `person` (core.reads), with the control issue."""
    def compute(snap, now):
        return data(policy, snap, person=person, control_issue=pg.control(snap), now=now)
    return f"inbox:{person}", compute


def api_inbox(call) -> dict:
    """GET /api/inbox: what waits for the signed-in person, ranked, and what settles on its own (`data`). A person who
    holds no right in people.yml also reads what waits for the owner, read only (`team`), so they see whom each item
    asks (STK-3714, the canvas's Read only)."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Inbox reads your ledger, on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    person = call.who(policy)
    mine = kept(pg, policy, person)
    owner = next(iter(policy.owner), None) if call.person.read_only else None
    with pg.opened() as led:
        with_control = page.read_with(policy, pg.control(led))
        out, at = call.screen(led, mine, with_control, said=lambda v, led_, _: said_on(
            v, policy, led_, person, pg.keeper.clock()))
        if owner is not None and owner != person:
            theirs, _ = call.screen(led, kept(pg, policy, owner), with_control)
            out = {**out, "team": {k: theirs.get(k) for k in ("person", "name", "now", "batch", "counts")}}
    return {**renamed(out, pg.names(policy)), "as_of": at, "reading": pg.keeper.reading(mine[0])}


def api_rerun(call, body: dict) -> dict:
    """POST /api/rerun {issue}: the signed-in owner asks to rerun the agent's run that failed on the model's sign-in
    there, kept on the ledger as them (core.rerun `ask`). Nothing starts here: the setup check on the daemon's machine
    (`mand ready --rerun`) starts it once it proves the sign-in."""
    from mandately.core import rerun as core_rerun
    pg = call.page
    if pg.team is None:
        raise page.Refused("A rerun is asked on your stack's page, where you sign in with Multica. Here, mand admin "
                           "shows your rules only.", HTTPStatus.FORBIDDEN)
    policy, actor = pg.team.rules(), call.actor
    if policy.person(actor) not in policy.owner:
        raise page.Refused("Rerun is for an owner in people.yml: the sign-in problem is on their Inbox.",
                           HTTPStatus.FORBIDDEN)
    ref = body.get("issue")
    if not isinstance(ref, str) or not ref.strip():
        raise page.Refused("Send the issue to rerun.")
    now = pg.keeper.clock()
    with pg.opened() as led:
        try:
            asked = core_rerun.ask(led, ref.strip().upper(), actor, call.person.name, now)
        except ValueError as e:
            raise page.Refused(str(e), HTTPStatus.CONFLICT) from e
    return {"issue": asked.issue, "at": asked.at.isoformat(), "said": rerun_said(asked.issue, now, policy)}


def api_step(call, body: dict) -> dict:
    """POST /api/step {step, hours}: the signed-in person's Not now on one of their own open steps: out of their Inbox
    for `hours` (core.steps LATER_HOURS), kept on the ledger as them, its wait and `timeout_h` going on (core.steps
    `not_now`, STK-3110). Their Done is a word, through /api/word."""
    import threading
    from mandately.core import steps as core_steps
    pg = call.page
    if pg.team is None:
        raise page.Refused("Not now on a step is said on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.FORBIDDEN)
    ref, hours = body.get("step"), body.get("hours")
    if not isinstance(ref, str) or isinstance(hours, bool) or not isinstance(hours, int):
        raise page.Refused("Send the step and how many hours.")
    policy, now = pg.team.rules(), pg.keeper.clock()
    _, _, lock = pg.git() if pg.git else (None, None, threading.Lock())
    with lock, pg.opened() as led:
        try:
            until = core_steps.not_now(policy, led, ref, call.actor, call.session.name, hours, now)
        except core_steps.NotYours as e:
            raise page.Refused(str(e), HTTPStatus.FORBIDDEN) from e
        except ValueError as e:
            raise page.Refused(str(e), HTTPStatus.CONFLICT) from e
    key = ref.strip().upper()
    return {"step": key, "until": until.isoformat(), "says": later_says(policy, key, until)}


def api_step_run(call, body: dict) -> dict:
    """POST /api/step-run {step}: the signed-in person's Run of one of their own open steps, kept as the mark their
    runner takes as their `yes` (core.steps `ask_run`, STK-4844). Only while their runner watches (core.steps
    `watching`): else it would wait unseen. This page holds no key and runs nothing. With `withdraw`: the person takes
    back their Run before their runner took it (core.steps `withdraw_run`)."""
    import threading
    from mandately.core import steps as core_steps
    pg = call.page
    if pg.team is None:
        raise page.Refused("Run on a step is pressed on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.FORBIDDEN)
    ref = body.get("step")
    if not isinstance(ref, str) or not ref.strip():
        raise page.Refused("Send the step.")
    policy, now = pg.team.rules(), pg.keeper.clock()
    person = call.who(policy)
    _, _, lock = pg.git() if pg.git else (None, None, threading.Lock())
    if body.get("withdraw"):
        with lock, pg.opened() as led:
            try:
                core_steps.withdraw_run(policy, led, ref.strip(), call.actor)
            except core_steps.NotYours as e:
                raise page.Refused(str(e), HTTPStatus.FORBIDDEN) from e
            except ValueError as e:
                raise page.Refused(str(e), HTTPStatus.CONFLICT) from e
        key = ref.strip().upper()
        return {"step": key, "at": None, "says": f"You took back your Run on {key}. Nothing runs."}
    with lock, pg.opened() as led:
        if not core_steps.watching(led, person, now):
            raise page.Refused(f"Your runner is not watching, so nothing was asked. {RUN_OFF}", HTTPStatus.CONFLICT)
        try:
            core_steps.ask_run(policy, led, ref.strip(), call.actor, call.session.name, now)
        except core_steps.NotYours as e:
            raise page.Refused(str(e), HTTPStatus.FORBIDDEN) from e
        except ValueError as e:
            raise page.Refused(str(e), HTTPStatus.CONFLICT) from e
        runner = core_steps.runner_of(led, person) or "your machine"
    key = ref.strip().upper()
    return {"step": key, "at": now.isoformat(),
            "says": f"Run asked on {key}. Your runner on {runner} runs it on its next look, and its reply shows here. "
                    f"It lapses in {int(core_steps.RUN_LAPSE.total_seconds() // 60)} minutes if your runner has not "
                    "taken it."}


def api_ask_retry(call, body: dict) -> dict:
    """POST /api/ask-retry {ask}: post an ask the board did not take now, through the watch's board connection, under
    the lock the watch holds for its pass, so the pass and the page never post it twice (core.watch `retry`). Who the
    ask is for, or the owner, may; the answer says what it did (`retried`)."""
    import threading
    from mandately.core import watch as core_watch
    pg = call.page
    if pg.team is None:
        raise page.Refused("An ask is posted again on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.FORBIDDEN)
    ask = body.get("ask")
    if not isinstance(ask, str):
        raise page.Refused("Send the ask.")
    pol = pg.team.rules()
    person = call.who(pol)
    conn, writes, lock = pg.board() if pg.board else (None, None, threading.Lock())
    with lock, pg.opened() as led:
        row = led.get(ask)
        if row is None or row.kind != "ask":
            raise page.Refused("Mandately holds no such ask. Read the Inbox again.", HTTPStatus.NOT_FOUND)
        who = list(row.data.get("who") or [])
        if person not in who and person not in pol.owner:
            raise page.Refused(f"This ask is for {', '.join(who) or 'the owner'}, so only they can try it again.",
                               HTTPStatus.FORBIDDEN)
        if conn is None:
            raise page.Refused("The watch has not reached your board yet, so nothing was posted. Mandately tries again "
                               "on its next pass.", HTTPStatus.SERVICE_UNAVAILABLE)
        issue = row.refs[0].removeprefix("board:") if row.refs else ask
        got = core_watch.retry(ask, conn, pol, led, pg.keeper.clock(), writes, pg.control(led))
    return {"ask": ask, "issue": issue, "outcome": got.outcome, "text": retried(got, issue, pol)}


def counted(call, ledger) -> dict:
    """The number beside Inbox in the menu (/api/counts, cli/page.py `Screen.counted`): what waits for the signed-in
    person now, as the screen draws it, read from the open rows on the page's read for the counts: whom each waits on,
    as the watch's last pass wrote it (core.needs_you `count`, STK-4878). Never the stored screen, the Inbox's own read
    (`data`) or a read in the watch's pass; before a pass wrote the rows, core.needs_you `found` for the person alone."""
    pg, policy = call.page, page.count_on(call, ledger)
    now = pg.keeper.clock()
    person = call.who(policy)
    n = needs_you.count(policy, ledger, person, now)
    if n is None:
        n = len(needs_you.found(policy, ledger, person, now, pg.control(ledger)).now)
    return {"area:inbox": n or None}


SCREEN = page.Screen("inbox", counted=counted, paths={"area:inbox": "/inbox"},
                     views=("area:inbox",), get={"/api/inbox": api_inbox},
                     post={"/api/rerun": api_rerun, "/api/step": api_step, "/api/step-run": api_step_run,
                           "/api/ask-retry": api_ask_retry},
                     kept=(page.Kept(kept, "/api/inbox", people=True, control=True),),
                     verbs={"runner steps": "area:inbox"},
                     words={w: "area:inbox" for w in ("release", "go", "hold", "ship", "appetite", "project", "debt")})
