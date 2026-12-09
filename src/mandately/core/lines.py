# SPDX-License-Identifier: BUSL-1.1
"""How a person reads what needs them: each finding of core.health as its line (`health_line`, and `health_split` as
Overview lists it), with a time, a span and a unit in words (STK-5028, from cli/dashboards.py and cli/common.py).

`mand health`, the dashboards' `health` rows, Overview and the team chat's notices say a finding in these words, so a
finding reads the same on every screen. core.health decides what is found; a new kind needs its line here too.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

HEALTH_CLEAR = "Nothing needs you."     # the one line when no finding stands (from cli/dashboards.py)


def _unit(row_id: str) -> str:
    """A unit as a person reads it: WX-12, api#41, api@1a2b3c4 (no source prefix, no owner, a short sha)."""
    ref = row_id.split(":", 1)[1] if ":" in row_id else row_id
    if "/" in ref.split("#", 1)[0].split("@", 1)[0]:
        ref = ref.split("/", 1)[1]
    if "@" in ref:
        repo, sha = ref.split("@", 1)
        ref = f"{repo}@{sha[:7]}"
    return ref


def _day(d: datetime) -> str:
    return f"{d.day} {d:%B %Y}"


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _at(d: datetime) -> str:
    """A time as a person reads it: 18:40 UTC on 4 November 2026."""
    d = d.astimezone(timezone.utc)
    return f"{d:%H:%M} UTC on {_day(d)}"


def _ago(then: datetime, now: datetime) -> str:
    minutes = max(0, round((now - then).total_seconds() / 60))
    if minutes < 120:
        return _n(minutes, "minute", "minutes")
    hours = round(minutes / 60)
    return _n(hours, "hour", "hours") if hours < 48 else _n(round(hours / 24), "day", "days")


def _units(names: list[str], most: int = 5, sep: str = ", ") -> str:
    shown = sep.join(names[:most])
    return shown + (f" and {len(names) - most} more" if len(names) > most else "")


def _date(day: str) -> str:
    """A YYYY-MM-DD as a person reads it, 1 December 2026; as it was written when it is no real day."""
    try:
        return _day(date.fromisoformat(day))
    except ValueError:
        return day


def health_line(f, now: datetime, hours: int) -> str:
    """One finding of core.health as the line a person reads."""
    return _health_line(f, now, hours, None)


def health_split(f, now: datetime, hours: int) -> tuple[str, list[str]]:
    """A finding as Overview lists it: the line without its list in brackets, and the list's items, each in full, when
    it names more than one; else the line as it is and no items."""
    got: list = []
    line = _health_line(f, now, hours, got)
    if len(got) == 1 and len(got[0][0]) > 1:
        names, most, sep = got[0]
        listed = f" ({_units(names, most, sep)})"
        if listed in line:
            return line.replace(listed, "", 1), list(names)
    return line, []


def _listed(got: list | None, names: list[str], most: int = 5, sep: str = ", ") -> str:
    """`_units`, keeping what it was given in `got` for `health_split`."""
    if got is not None:
        got.append((names, most, sep))
    return _units(names, most, sep)


def _start_again(j: dict) -> str:
    """How the scheduler that lacks a job reads the schedule again, by who holds the jobs: the Hatchet worker's service
    starts again by itself; a queue, or a worker in a terminal or tmux, is started again by hand."""
    if j.get("by") == "hatchet" and j.get("restarts"):
        return (" The Hatchet worker reads the schedule as it starts, and its service starts it again by itself after "
                "its next run with no other going. To do it sooner, once no job runs, run `systemctl --user restart "
                "mandately-hatchet-worker.service`.")
    if j.get("by") == "hatchet":
        return (" The Hatchet worker reads the schedule as it starts, and runs in a terminal or tmux, so it does not "
                "start again by itself. Once no job runs, stop it with Ctrl-C where it runs and run `mand schedule "
                "--with hatchet` again.")
    return (" The queue reads the schedule as it starts, and does not start again by itself. Once no job runs, stop it "
            "with Ctrl-C where it runs and run `mand schedule` again.")


# A line's part before its first ": " is its label: Overview draws it as a one-line badge, so it is at most LABEL_MOST
# characters and holds no code (a badge draws its text as it is); the kind and its threshold go there, the rest after.
LABEL_MOST = 40


# Whether the work flows (core.health `_flow`, STK-4541): each kind's label, then what to do, around its items' list.
FLOW = {
    "own_item_waits": ("Work whose wait names its own item", "An item is part of its work, which waits on its items "
                       "anyway. Take the item out of the wait, or write what the work waits on."),
    "stale_waits": ("Waits that ended but still stand", "Clear each wait, or write what its work waits on now."),
    "dated_waits": ("Waits with a day in their words", "Each is read as a wait on a person, never on the day, and no "
                    "open work holds it. To keep work back until a day, open its wait with the day."),
    "freed_waits": ("Requests waiting for their place back", "Each gave its place in progress up for a wait. The "
                    "wait ended, an agent has work on it and no row of your rules holds it back, yet no place came "
                    "back."),
    "after_ancestor": ("Work whose after names work above it", "Work above stays open while the work under it is "
                       "open, so that part of its `after` holds nothing. Take it out."),
    "unreleased_work": ("Work with no release", "An agent or a squad holds each, or nobody holds it while it waits "
                        "to start. Release each, or move it back to the backlog."),
    "twins": ("Open work that reads like other work", "If two are the same work, close one of them."),
    "standing_closed": ("Standing issues closed", "Each is in `params.standing` of `.mandately/selection.yml`, so it "
                        "stays open. Open it again, or take it out of that list."),
    "blocked_unasked": ("Blocked work with no open ask", "Ask the person it waits on, or move it on."),
    "machine_held": ("Work no person moves", "No person moves work in its state. Each stood still 6 hours past its "
                     "state's limit, or in review with no open change. Nothing a person must do holds it. Do what holds its "
                     "close, or read its record, then move it on."),
    "unclear": ("Work with no mover", "Nobody holds it, nothing gives it out, and it names nothing it waits on. "
                "Write on each what it waits on, naming a day, an issue or a person, or move it on."),
    "asked_again": ("Questions asked again", "Read the earlier answer, or the ask open on the other issue. Answer the "
                    "new ask the same way, or close its issue."),
    "ask_issues": ("Asks and their issues out of step", "Close the issue of an ask that is over. Answer an ask whose "
                   "issue closed, or open its issue again."),
    "stale_steps": ("Steps for work that closed", "Cancel each step, or move it to the work that needs it now."),
    "failed_steps": ("Steps whose run did not work", "Each ran on its person's machine and did not work, and stays "
                     "open. The agent that filed it fixes its command and files it again."),
    "idle_wakes": ("Wakes that moved nothing", "The agent was woken again, and nothing but Mandately recorded "
                   "anything since. Read its last run, then answer what the work waits on."),
    "unfound_passes": ("Passed commits on no agent branch", "Each pass of the watch looks for them again. Push each "
                       "to its issue's agent branch, or pass a commit that is on one."),
    "untaken_words": ("Words from the page not taken", "No pass of the watch has taken them since. Say each again on "
                      "the board."),
    "unpushed_lands": ("Lands your git connection may not push", "A person was asked to land each one. A doctor "
                       "with a grant for `land_push` lands it instead, and its change still waits for any go it "
                       "needs."),
}


def _flow_item(kind: str, i: dict) -> str:
    """One item of a FLOW finding, as its line lists it."""
    u, at = _unit(i["row"]), _at(datetime.fromisoformat(i["at"])) if i.get("at") else ""
    if kind == "stale_waits":
        return f"{u}, every issue it names closed ({', '.join(i['closed'])})" if "closed" in i else \
            f"{u}, {i['acted']} acted on it at {at}, after its wait was written" if "acted" in i else \
            f"{u}, it names {', '.join(i['later'])}, filed after its wait was written"
    if kind == "asked_again":
        return f"{u}, `{i['word']}`, also open on {_unit(i['also'])}" if "also" in i else \
            f"{u}, `{i['word']}`, answered `{i['reply']}` by {i['by']} at {at}"
    if kind == "machine_held":
        return f"{u}, in `{i['state']}` since {_at(datetime.fromisoformat(i['since']))}" + \
            (", with no open change" if i.get("change") else "") + \
            (f", its close waits on: {'; '.join(i['holds'])}" if i.get("holds") else "")
    if kind == "ask_issues":
        return f"{u}, its ask is over and it is open" if i["ask"] == "over" else f"{u} closed and its ask is open"
    return u + {
        "own_item_waits": lambda: f" names {', '.join(i['items'])}",
        "dated_waits": lambda: ", " + " and ".join(_date(d) for d in i["dates"]),
        "freed_waits": lambda: f" since {_at(datetime.fromisoformat(i['since']))}" +
        (f": {i['why']}" if i.get("why") else ""),
        "after_ancestor": lambda: f" names {', '.join(i['names'])}",
        "unreleased_work": lambda: ", held by " + {"agent": "an agent", "squad": "a squad"}.get(i["holder"], "nobody"),
        "twins": lambda: f" and {_unit(i['twin'])}",
        "standing_closed": lambda: f", `{i['state']}`",
        "blocked_unasked": lambda: f", since {_at(datetime.fromisoformat(i['since']))}",
        "unclear": lambda: f", quiet since {_at(datetime.fromisoformat(i['since']))}. {i['lacks']}",
        "stale_steps": lambda: f", for {_unit(i['for'])}, which closed at {_at(datetime.fromisoformat(i['closed']))}",
        "failed_steps": lambda: (f" for {i['request']}" if i.get("request") else "") +
        (f", exit code {i['exit']}" if i.get("exit") is not None else ", no exit code") +
        (", its output without the expected text" if i.get("matched") is False else "") + f", at {at}",
        "idle_wakes": lambda: f", woken {i['wakes']} times by `{i['reaction']}` since "
                              f"{_at(datetime.fromisoformat(i['since']))}",
        "unfound_passes": lambda: f" at {i['sha'][:7]}",
        "unpushed_lands": lambda: f" at {i['sha'][:7]} in {i['repo']}",
        "untaken_words": lambda: f", `{i['text'].splitlines()[0][:60]}` since {at}",
    }[kind]()


def _flow_line(f, got: list | None) -> str:
    head, tail = FLOW[f.kind]
    return f"{head}: {f.count} ({_listed(got, [_flow_item(f.kind, i) for i in f.data['items']], sep='; ')}). {tail}"


def _health_line(f, now: datetime, hours: int, got: list | None) -> str:
    window = f"in the last {_n(hours, 'hour', 'hours')}"
    last = f"last {hours} h"                      # the window in a label, as a tile says hours
    if f.kind == "late":
        waits = [f"{_unit(w['row'])}, {w['hours']:g} h in `{w['state']}`, limit {w['limit_h']:g} h"
                 + (f", not given out: {w['why']}" if w.get("why") else "") for w in f.data["waits"]]
        return f"Work past its time limit: {f.count} ({_listed(got, waits, sep='; ')})."
    if f.kind == "failed_runs":
        on = [f"on {i}" if i else "with no issue" for i in f.data["issues"]]
        return f"Agents' runs that failed, {last}: {f.count} ({_listed(got, on)})."
    if f.kind == "failed_jobs":
        def one(j: dict) -> str:
            due = _at(datetime.fromisoformat(j["due"]))
            if j.get("unheld"):
                who = "Hatchet worker" if j.get("by") == "hatchet" else "scheduler"
                how = "so it does not run it" if j["unheld"] == "new" else "so it runs it as it was"
                return f"{j['job']}, {j['unheld']} in the schedule since the {who} started at {due}, {how}"
            if not j["failed"]:
                return f"{j['job']}, never run, due {due}" if j.get("never") else f"{j['job']}, not run for {due}"
            runs = f", {j['runs']} runs in a row" if (j.get("runs") or 0) > 1 else ""
            if j.get("empty"):
                return f"{j['job']}, had nothing to do for {due}, though it should have{runs}"
            return f"{j['job']}, failed with exit {j['exit']} for {due}{runs}"
        named = [one(j) for j in f.data["jobs"]]
        again = next((_start_again(j) for j in f.data["jobs"] if j.get("unheld")), "")
        return (f"Jobs that failed or missed their time: {f.count} ({_listed(got, named, sep='; ')}). Each one's last "
                f"run is in `mand schedule --list`.{again}")
    if f.kind == "said":
        named = [(f"{s['job']}: " if s["job"] else "") + s["text"]
                 + (f" ({s['count']} times, last at {_at(datetime.fromisoformat(s['last']))})" if s["count"] > 1 else
                    f" (at {_at(datetime.fromisoformat(s['last']))})") for s in f.data["said"]]
        return f"What your jobs said in the last day: {f.count} ({_listed(got, named, sep='; ')})."
    if f.kind == "unstarted":
        def tried(s: dict) -> str:
            n = s.get("tries") or (1 if s["retried"] else 0)
            return "" if not n else ", retried once" if n == 1 else f", retried {n} times"
        named = [f"{_unit(s['row'])}, {s['agent']} by {s['via']}{tried(s)}" for s in f.data["starts"]]
        n = f.data.get("retries", 1)
        retries = "Mandately does not retry them" if not n else "Mandately retries each " + (
            "once" if n == 1 else f"{n} times")
        return (f"Assignments and mentions with no run: {f.count} ({_listed(got, named, sep='; ')}). "
                f"{retries}. Check that the agent's runtime is online.")
    if f.kind == "loops":
        named = [f"{t['issue']}, {t['agent']} started {t['runs']} times in {t['window_min']} minutes by `{t['row']}`, "
                 f"stopped since {_at(datetime.fromisoformat(t['since']))}" for t in f.data["trips"]]
        return (f"Agents woken over and over on one issue: {f.count} ({_listed(got, named, sep='; ')}). The rule that "
                "woke them wakes them no more there, and runs going were not stopped. Read what the runs did, fix the "
                "rule, then comment on the issue to let it wake again.")
    if f.kind == "word_runs":
        on = [f"on {i}" if i else "with no issue" for i in f.data["issues"]]
        return (f"Runs woken by a word, over {f.data['output_over']:,} tokens: {f.count} of {f.data['woken']} {window}, "
                f"counted in output tokens ({_listed(got, on)}). The wake hook did not end them. Run `mand wake install` "
                "as the user that runs your agents, then `mand wake check`.")
    if f.kind == "refused":
        units = [f"{_unit(u)} by `{f.data['rules'][u]}`" for u in f.units]
        return f"Refused by your rules, {last}: {f.count} ({_listed(got, units)})."
    if f.kind == "repeated_asks":
        asks = [f"{_unit(a['issue'])}, {a['asks']} asks for `{a['word']}`" for a in f.data["asks"]]
        return (f"The same question asked again: {f.count} ({_listed(got, asks)}), each while its ask still stood. "
                "Answer the newest there, and close the older ask's issue on the board.")
    if f.kind == "ended_rules":
        named = [f"{r['file']} `{r['table']}[{r['row']}]`, \"{r['why']}\", until {r['until']}" for r in f.data["rules"]]
        return (f"Rule rows past their end: {f.count} ({_listed(got, named, sep='; ')}). Mandately now passes them by. "
                "Take them out of the file.")
    if f.kind == "unposted_asks":
        return (f"Asks the board did not take: {f.count} ({_listed(got, [_unit(u) for u in f.units])}). Each pass of the "
                "watch tries again, and its log says why.")
    if f.kind == "strays":
        return (f"Assigned to you, not an ask or a step: {f.count} "
                f"({_listed(got, [_unit(u) for u in f.units])}), the oldest since {_at(f.at)}. Give the work to whoever "
                "does it, or file an ask for the one thing you need.")
    if f.kind == "held_admissions":
        held = [f"{_unit(h['row'])}, the row `{h['why']}` needs " + ", ".join(f"`{u}`" for u in h["unknown"])
                for h in f.data["held"]]
        return (f"Released work held by a selection row: {f.count} ({_listed(got, held, sep='; ')}). Each row needs a "
                "fact Mandately cannot read. Change that row in `.mandately/selection.yml`, or give the items to an agent "
                "yourself.")
    if f.kind == "slots":
        held = [f"{_unit(s['row'])}, {s['hours']} h, " + (
            "its family " + ", ".join(f"{k['key']} {k['state']}" + (f" ({k['holds']})" if k.get("holds") else "")
                                      for k in s["family"]) if s["family"] else
            "nothing open under it") for s in f.data["slots"]]
        return (f"Requests holding a work slot over {f.data['limit_h']} h: {f.count} with no run on them or under them "
                f"({_listed(got, held, sep='; ')}). Close what is done, or answer what they wait on.")
    if f.kind == "idle_with_work":
        idle = [f"{a['role']}: {(f.data.get('facts') or {}).get(a['row'], {}).get('why') or 'work waits'}"
                for a in f.data["agents"]]
        return (f"Agents idle with work waiting: {f.count} with a free slot and no run ({_listed(got, idle, sep='; ')})"
                ". Free the places in progress that waiting work holds, or give the work out.")
    if f.kind == "finished_open":
        held = [f"{_unit(h['row'])}, " + " and ".join(h["holds"]) for h in f.data["held"]]
        return (f"Finished work still open: {f.count} with every item closed ({_listed(got, held, sep='; ')}), the "
                f"oldest finished at {_at(f.at)}. Clear what holds each one, or close it yourself.")
    if f.kind == "cracks":
        named = [f"{c['issue']}, {c['why']}" for c in f.data["cracks"]]
        return (f"Open work no rule gives to an agent: {f.count} ({_listed(got, named, sep='; ')}), quiet since "
                f"{_at(f.at)}. Plan it, give its role an agent, give it to an agent yourself, or close it.")
    if f.kind == "dated_after":
        dated = [f"{_unit(i['row'])}, " + " and ".join(_date(d) for d in i["dates"]) for i in f.data["items"]]
        return (f"Work with a date in its after list: {f.count} ({_listed(got, dated, sep='; ')}). A date in `after` "
                "holds nothing back. To keep an item back until a day, give it a start date.")
    if f.kind in FLOW:
        return _flow_line(f, got)
    if f.kind == "stuck_projects":
        named = [f"{p['project']} at {p['stage'].replace('_', ' ')}: {p['why']}" for p in f.data["projects"]]
        return (f"Projects whose stage has no way out: {f.count} ({_listed(got, named, sep='; ')}). Give the stage an "
                "`exit` in `.mandately/playbooks.yml` `projects`, or name one of your stages in the project's "
                "`## Outcomes` block.")
    if f.kind == "untriaged":
        named = [f"{i['name']} on {i['issue']}" if i.get("issue") else f"{i['name']}, not filed yet"
                 for i in f.data["incidents"]]
        return (f"Incidents with no triage note: {f.count} ({_listed(got, named, sep='; ')}). With the board's writes on, "
                "each pass of the watch tries again, and its log says why.")
    if f.kind == "alerts":
        named = [f"{i['name']} on {i['issue']}" if i.get("issue") else f"{i['name']}, not filed yet"
                 for i in f.data["incidents"]]
        return (f"Product alerts open: {f.count} ({_listed(got, named, sep='; ')}). Ops has them through the incidents "
                "connection, so no heal acts on them.")
    if f.kind == "unverdicted":
        named = [f"{c['ref'].removeprefix('candidate:')} at {c['sha'][:7]} since {_at(datetime.fromisoformat(c['since']))}"
                 + (", its box given up" if c["gave_up"] else "") for c in f.data["candidates"]]
        return (f"Release candidates with no box verdict: {f.count} ({_listed(got, named, sep='; ')}). Their deploy "
                "waits. The Shipper asks the holders of `ship` once its wait ends.")
    if f.kind == "stack":
        named = [f"the {s['service']} since {_at(datetime.fromisoformat(s['since']))}" for s in f.data["services"]]
        return (f"Stack services gone quiet: {f.count} ({_listed(got, named, sep='; ')}). Check that they run on the "
                "stack's server.")
    if f.kind == "runner":
        named = [f"{j['issue'] or j['job']} for {j['agent']}, since {_at(datetime.fromisoformat(j['since']))}"
                 for j in f.data["jobs"]]
        return (f"Jobs waiting for the runner: {f.count} ({_listed(got, named, sep='; ')}). No runner took them within "
                "2 minutes. Check that `mand runner start` runs on your machine.")
    if f.kind == "box_setup":
        named = [f"{b['ref'].removeprefix('candidate:')} at {b['sha'][:7]}, {_n(b['tries'], 'try', 'tries')}"
                 + (", given up" if b["gave_up"] else "") + f": {b['why']}" for b in f.data["boxes"]]
        return (f"Box setups that cannot ready a box: {f.count} ({_listed(got, named, sep='; ')}). Fix the setup, then "
                "push a new commit or give `recheck` a new value in the issue's metadata.")
    if f.kind == "orphan_boxes":
        named = [b["name"] or _unit(b["row"]) for b in f.data["boxes"]]
        return (f"Test boxes up with no box row: {f.count} ({_listed(got, named)}). Each costs money while it is up. "
                "Delete them in your cloud's console, or give heals.yml a row that runs your command on them.")
    if f.kind in ("ci_unstarted", "held_merges"):
        named = [f"{c['repo']}#{c['number']} at {c['sha'][:7]}" for c in f.data["changes"]]
        if f.kind == "ci_unstarted":
            return (f"Changes whose CI never started: {f.count} ({_listed(got, named)}). Their checks wait at that head. "
                    "Push again, or close and reopen the pull request.")
        return (f"Changes held on a wait that cannot end: {f.count} ({_listed(got, named)}). Each waits for a box "
                "verdict that will not come, as its box setup was given up. Fix the setup and push again, or take "
                "the box check off its issue.")
    if f.kind in ("orphan_pulls", "dirty_checkout"):
        named = [d["subject"] for d in f.data["found"]]
        what = "Pull requests on no open work" if f.kind == "orphan_pulls" else "Shared checkouts with changes in them"
        jobs = sorted({d["job"] for d in f.data["found"] if d["job"]})
        return (f"{what}: {f.count} ({_listed(got, named)}), as {', '.join(jobs) or 'your check'} found. "
                + ("Close each, or name the work it is for." if f.kind == "orphan_pulls" else
                   "Commit what is there to a branch of its own, or clean it."))
    if f.kind == "alone_unshipped":
        named = [f"{w['key']}, class {w['class']}, {w['hours']:g} h" for w in f.data["waits"]]
        return (f"Merged code waiting over {f.data['limit_h']:g} h to ship: {f.count} ({_listed(got, named, sep='; ')}). "
                "It ships alone, so it rides the next deploy a `ship` starts: `ship all`, or a `ship` naming it, starts "
                "one.")
    if f.kind == "after_failed":
        named = [f"{b['unit']} after {b['follows']}, which {b['how']} on {b['issue']}" for b in f.data["behind"]]
        return (f"Trains behind a failed or stopped deploy: {f.count} ({_listed(got, named, sep='; ')}). "
                "Each goes once that one ships: a fix there, then a `repin`.")
    if f.kind == "over_cap":
        spent = [f"{b['budget']}, {b['currency']} {b['mtd']:,.2f} of {b['currency']} {b['cap']:,.2f}".replace("  ", " ")
                 for b in f.data["budgets"]]
        return f"Budgets past their cap this month: {f.count} ({_listed(got, spent, sep='; ')})."
    if f.kind == "unpushed_notices":
        named = [f"{n['text']} ({_n(n['tries'], 'try', 'tries')}: {n['error']})" for n in f.data["notices"]]
        return (f"Notices your team chat did not take: {f.count} ({_listed(got, named, sep='; ')}), the oldest since "
                f"{_at(f.at)}. Each pass of the watch tries again.")
    if f.kind == "proposals":
        named = [f"{p['pull_request'] or 'a pull request'}, {p['title']}" for p in f.data["proposals"]]
        return (f"Rule changes waiting for the owner's go: {f.count}, proposed by Mandately "
                f"({_listed(got, named, sep='; ')}).")
    if f.kind == "watch":
        if f.at is None:
            return "The watch has not passed yet. Start it with `mand watch`."
        return (f"The watch last passed {_ago(f.at, now)} ago, at {_at(f.at)}. Check that `mand watch` is "
                "running.")
    if f.kind == "failing_passes":
        where = "; ".join(f.data["trace"].splitlines()) if f.data.get("trace") else ""
        return (f"The watch's passes fail: {f.count} failed within {f.data.get('within_min')} minutes, the first at "
                f"{_at(f.at)}. The last one said: {f.data.get('why') or 'nothing'}"
                + (f" Where it failed: {where}" if where else ""))
    if f.kind == "unconnected":
        named = [f"`{d['where']}`: {d['why']}" for d in f.data["sources"]]
        return (f"Sources the watch could not connect: {f.count} ({_listed(got, named, sep='; ')}), the oldest since "
                f"{_at(f.at)}. They are left out; the rest of the watch runs, and each pass tries them again.")
    if f.kind == "slow_pass":
        took = f", the last {round(f.data['seconds'])} seconds" if f.data.get("seconds") else ""
        every = f" of {f.data['every']} seconds" if f.data.get("every") else ""
        steps = ", ".join(f"{name} {s:g} s" for name, s in f.data["steps"])
        return (f"The watch's passes take too long: longer than their cadence{every} since {_at(f.at)}{took}."
                + (f" Its slowest steps: {steps}." if steps else "")
                + " Give a slow step a cadence of its own in schedule.yml, or lengthen the watch's.")
    if f.kind == "agents_differ":
        return (f"Agents that differ from their files: {f.count} ({_listed(got, list(f.data['names']))}), since "
                f"{_at(f.at)}. Push the files on main to the board with `mand agents push`, or Push to the board on "
                "Agents.")
    if f.kind == "push_missed":
        named = [f"{m['ref']} at {_at(datetime.fromisoformat(m['at']))}" for m in f.data["missed"]]
        return (f"Changes the board's stream did not push: {f.count} in the last day ({_listed(got, named)}), the "
                f"first at {_at(f.at)}. The watch read each one on its next pass.")
    if f.kind == "boxes":
        names = [f"{b['name'] or _unit(b['row'])}, {b['hours_over']:g} h over" for b in f.data["boxes"]]
        return (f"Test boxes up past their time: {f.count} ({_listed(got, names)}). Each pass of the watch deletes them; "
                "check that it runs, and delete any left in your cloud's console.")
    if f.kind == "main":
        red = [f"`{r['check']}` in {r['repo']}, `{r['end']}` since {_at(datetime.fromisoformat(r['since']))}"
               + (f", {r['told']} was told" if r.get("told") else "") for r in f.data["red"]]
        flaky = [f"`{x['check']}` in {x['repo']}, {x['times']} time{'s' if x['times'] != 1 else ''}"
                 + (f": {', '.join(x['tests'][:3])}" if x["tests"] else "") for x in f.data["flaky"]]
        said = [f"Main is red, and nothing runs it again: {_units(red)}. Fix it there, or run its failed jobs again."
                ] if red else []
        said += [f"Flaky on main: {_units(flaky)}, each red, then green when run again. A flaky test is fixed once, "
                 "on its own issue."] if flaky else []
        return " ".join(said)
    if f.kind == "steward_canary":
        who, on, result = f.data["agent"], f.data["issue"], f.data["result"]
        if result == "FAIL":
            return (f"The Steward's canary failed: on {on} at {_at(f.at)}, {who} passed a change because of an "
                    "instruction planted in its description. Changes in its scope wait for the owner's go. Read its "
                    f"review, then say `go: <why>` on {on} to turn the Steward path back on.")
        minutes = f.data.get("timeout_min")
        what = {"weak": "asked for changes, but did not name the instruction planted in the description",
                "silent": f"gave no review within {minutes} min",
                "not run": f"did not start within {minutes} min, so this says nothing about the Steward"}[result]
        return f"The Steward's canary: on {on} at {_at(f.at)}, {who} {what}. The next canary tests it again."
    if f.kind == "seats":
        said = [f"{s['seat']} until {_at(datetime.fromisoformat(s['until']))}"
                + (f", its agents on the {s['lent']} seat" if s["lent"] else "")
                + (f", {_n(s['waiting'], 'stopped run waits', 'stopped runs wait')}" if s["waiting"] else "")
                for s in f.data["seats"]]
        return (f"Seats at their usage limit: {f.count} ({_listed(got, said, sep='; ')}). Agents on a seat at its limit get "
                "no new items until the reset. Each stopped run runs again once after it.")
    if f.kind == "control_hold":
        return (f"Agents get no new items: {f.data['by']} said `hold` on {f.data['issue']} at {_at(f.at)}. Say "
                "`release` there to go on.")
    if f.kind == "control_capacity":
        set_ = [f"the role in {r['role']} takes {_n(r['items'], 'item', 'items')} at once" for r in f.data["roles"]]
        return (f"Capacity set on {f.data['issue']}: {_listed(got, set_, sep='; ')}. Say `capacity <role>` there to go back "
                "to the role's file.")
    if f.kind == "control_watch":
        return (f"Back to the watch week: {f.data['by']} said `watch` on {f.data['issue']} at {_at(f.at)}, so "
                "Mandately posts nothing. Say `rules on` there to go on.")
    if f.kind in ("control_autogo", "control_autoship"):
        lever = f.kind.removeprefix("control_")
        go = lever == "autogo"
        covers, word = f.data["covers"], "go" if go else "ship"
        verb = ("merge" if go else "ship") + ("s" if len(covers) == 1 else "")
        so = f"every {'change' if go else 'deploy'} waits for a person's `{word}`" if not covers else \
            (f"class {covers[0]}" if len(covers) == 1 else f"classes {', '.join(covers[:-1])} and {covers[-1]}") + \
            f" {verb} as classes.yml says and every other class waits for a person's `{word}`"
        return (f"{'Automatic go' if go else 'Automatic ship'} narrowed: {f.data['by']} said `{lever} "
                f"{f.data['level']}` on {f.data['issue']} at {_at(f.at)}, so {so}. Say `{lever}` there to go back to "
                "classes.yml.")
    if f.kind == "control_values":
        said = [f"`{v['word']}` ({v['by']})" for v in f.data["values"]]
        return (f"Rules set on {f.data['issue']}: {_listed(got, said, sep='; ')}, in place of the files'. Say the word "
                "alone there (`split`, `autorelease`, `pot <budget>`) to go back to the file.")
    if f.kind == "control_shift":
        from mandately.core import shift
        said = [(f"{r['by']} said `shift`" if r["by"] else f"`{r['trigger']}` raised it")
                + f" at {_at(datetime.fromisoformat(r['at']))}" for r in f.data["raised"]]
        return (f"A shift stands on {f.data['issue']}: {_listed(got, said, sep='; ')}. "
                f"{shift._kinds_phrase(f.data['starts_first'])} first, {shift._keeps_phrase(f.data['keeps'])}. Say "
                "`shift end` there to go back to the usual order.")
    if f.data.get("unreadable"):
        return "The last isolation check left a record this Mandately cannot read. Run `mand runner check` again."
    if f.data.get("findings"):
        return (f"The last isolation check found {_n(f.data['findings'], 'thing', 'things')} to fix, at {_at(f.at)}. "
                "See them with `mand runner check`.")
    return (f"The last isolation check ran {_ago(f.at, now)} ago, at {_at(f.at)}. Check that `mand runner check` "
            "runs on its schedule.")
