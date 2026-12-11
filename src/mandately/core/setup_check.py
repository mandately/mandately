# SPDX-License-Identifier: BUSL-1.1
"""The setup check as one (STK-5028, from cli/integrations.py): from the readings `mand ready` keeps (cli/ready.py
`readings`), each piece's reading that counts, what is missing, the first fix and the words the banner, Overview and
the menu's count beside Integrations say it in; and Claude Code's sign-in as Agents shows it (`signin`, from
cli/agents.py); and Settings > Setup check's pieces in `mand ready`'s order, each with its rule and where it runs, and
how many are in place (`listed`, STK-5394, from cli/settings.py). And `mand ready`'s pieces as rows (`PIECE_LABELS`,
`PIECE_ENDS`, `PIECE_WORDS`, STK-5433): each piece's label and each way it ends, which cli/ready.py `_piece` fills.
"""
from __future__ import annotations

from mandately.core.rerun import NO_DAEMON_SAID, no_daemon
from mandately.core.stands import rule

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


HAVE = ("ok", "note")       # a piece in place: there and working, or there with a note


# The rule each piece of the setup check is decided by (UI31): the rules file and key it reads, or where `mand ready`
# decides it itself (cli/ready.py, the piece's key). A piece a later check adds and this table lacks reads as the latter.
PIECE_RULES = {
    "multica": ("connections.yml", "board"), "account": ("connections.yml", "board"),
    "push": ("connections.yml", "git"), "rules": ("cli/local.py", "merged_rules"),
    "github": ("connections.yml", "git.repos"), "permissions": ("connections.yml", "git"),
    "fetch": ("connections.yml", "git"), "repos": ("connections.yml", "git.repos"),
    "schedule": ("schedule.yml", "jobs"), "blocks": ("playbooks.yml", "projects"), "zones": ("zones.yml", "zones"),
    "statuses": ("connections.yml", "git"), "protection": ("connections.yml", "git.repos"),
    "wake": ("cli/wake.py", "install"), "keys": ("keys.yml", "keys"), "cloud": ("connections.yml", "cloud"),
    "chat": ("connections.yml", "notify"),
}


# Each piece of `mand ready` as rows (STK-5433, from cli/ready.py `check` and its pieces): its label, and each way it
# ends, `<piece>:<end>`, as (its state, its detail, the command its fix runs, its reason). The detail and the command
# are lines of the lines table's shape (core.lines `say`), which cli/ready.py `_piece` fills with what the check read;
# the fix is the row of core.lines `READY` by the same name. The reason is the stable word a reader of the record
# branches on (cli/ready.py REASONS). What a probe reads, and which end it comes to, stays code. `PIECE_WORDS` holds the
# parts of a detail a probe picks (where it read, what holds the credential) and the clauses one piece joins.
PIECE_LABELS = {
    "multica": "Multica", "account": "The Mandately account", "daemon": "The daemon", "signin": "Claude Code's sign-in",
    "path": "mand on the daemon's PATH", "wake": "The wake hook", "push": "Git push access", "rules": "Your rules",
    "github": "The GitHub token", "permissions": "The GitHub permissions", "fetch": "git fetch",
    "stack": "Mandately's stack", "tools": "Mandately's tools on each agent", "repos": "Your repositories in Multica",
    "schedule": "The schedule", "blocks": "Project blocks", "chat": "The team chat", "cloud": "The test boxes' cloud",
    "keys": "The stack's keys", "zones": "Zones", "statuses": "Commit statuses", "protection": "Branch protection",
}
PIECE_ENDS = {
    "multica:no_board": ("skipped", "your rules name no board, so Mandately reads git alone"),
    "multica:no_workspace": ("missing", "no workspace to check: your rules name none yet, and no multica sign-in names "
                                        "one"),
    "multica:hidden": ("note", "workspace {ws} on {host}, signed in as {me} with {source}, not the token your jobs read"),
    "multica:ok": ("ok", "workspace {ws} on {host}, signed in as {me} with {source}"),
    "multica:unanswered": ("unread", "the board did not answer ({why})", "multica workspace list"),
    "multica:refused": ("missing", "the board refused the token ({why})"),
    "multica:closed": ("missing", "this account cannot open the workspace {workspace} ({why})"),
    "multica:unconnected": ("missing", "could not read the board ({why})"),
    "account:skipped": ("skipped", "needs Multica"),
    "account:owner": ("ok", "the owner of the workspace"),
    "account:admin": ("ok", "an admin of the workspace"),
    "account:member": ("note", "a member of the workspace: mand agents push cannot make agents or add Mandately's "
                               "server, and who holds a skill waits for an admin's push"),
    "account:unread": ("unread", "its role could not be read ({why})", "multica workspace member list"),
    "daemon:skipped": ("skipped", "needs Multica"),
    "daemon:unread": ("unread", "the runtimes could not be read ({why})", "multica runtime list"),
    "daemon:other": ("note", "{n} Claude Code runtime{s} online: {names}, on Multica {other}"),
    "daemon:ok": ("ok", "{n} Claude Code runtime{s} online: {names}"),
    "daemon:no_claude": ("missing", "online, with no runtime for Claude Code"),
    "daemon:offline": ("missing", "no runtime of the workspace is online", "multica daemon start"),
    "signin:no_daemon": ("unread", NO_DAEMON_SAID, "", "no_daemon"),
    "signin:no_environ": ("unread", "the daemon's environment could not be read"),
    "signin:token_is_key": ("missing", "CLAUDE_CODE_OAUTH_TOKEN holds an API key, not a sign-in token, so your agents' "
                                       "runs fail"),
    "signin:browser_code": ("missing", "CLAUDE_CODE_OAUTH_TOKEN holds the code your browser showed, not the token claude "
                                       "setup-token printed after it, so your agents' runs fail"),
    "signin:no_token": ("missing", "CLAUDE_CODE_OAUTH_TOKEN holds no sign-in token: a token starts sk-ant-oat01-, so "
                                   "your agents' runs fail"),
    "signin:key_is_token": ("missing", "ANTHROPIC_API_KEY holds a sign-in token, not an API key, so your agents' runs "
                                       "fail"),
    "signin:no_answer": ("unread", "claude auth status gave no answer in the daemon's environment"),
    "signin:signed_out": ("missing", "not signed in for the daemon's user, so your agents' runs cannot start"),
    "signin:ok": ("ok", "signed in for the daemon's user, and Claude answered one short turn"),
    "signin:refused": ("missing", "Claude refused the daemon's sign-in ({why}), so your agents' runs fail", "",
                       "refused"),
    "signin:no_turn": ("unread", "Claude Code gave no answer to one short turn in the daemon's environment ({why})"),
    "path:no_daemon": ("unread", NO_DAEMON_SAID, "", "no_daemon"),
    "path:no_environ": ("unread", "the daemon's environment could not be read", "command -v mand"),
    "path:ok": ("ok", "{found}"),
    "path:missing": ("missing", "the daemon finds no mand, so your agents' runs cannot start Mandately's tools"),
    "wake:no_daemon": ("unread", NO_DAEMON_SAID, "", "no_daemon"),
    "wake:broken": ("missing", "{why}"),
    "wake:idle": ("missing", "in {path}, and does nothing: {idle}", "mand wake install"),
    "wake:ok": ("ok", "in {path}"),
    "wake:managed": ("missing", "not in {path}, which allows managed hooks only, so no other hook loads"),
    "wake:later": ("later", "not in {path} yet; it ends a run a person's word woke once your rules are on",
                   "mand wake install"),
    "wake:missing": ("missing", "not in {path}, so a run a person's word wakes spends a turn on it", "mand wake install"),
    "push:no_origin": ("missing", "this checkout has no origin"),
    "push:ok": ("ok", "git may push to origin"),
    "push:refused": ("missing", "git could not push to origin ({last})"),
    "rules:not_on": ("missing", "not on {main} yet"),
    "rules:mistake": ("missing", "{error}"),
    "rules:ok": ("ok", {"line": "on {main}, version {version}", "then": {"writes": "; {writes}"}}),
    "github:no_rules": ("skipped", "needs your rules, which name the repositories"),
    "github:no_repos": ("skipped", "your rules name no repositories"),
    "github:watch_lacks": ("missing", "{what}, so every pass fails on GitHub", "{command}"),
    "github:unconnected": ("missing", "{why}"),
    "github:app_unconnected": ("missing", "{why}"),
    "github:not_installed": ("missing", "Mandately's GitHub App is not installed on {repo}, so the watch cannot read "
                                        "{it}"),
    "github:refused": ("missing", "GitHub refused {source} (HTTP 401)"),
    "github:cannot_read": ("missing", "{source} cannot read {repo} (HTTP {status})"),
    "github:unanswered": ("unread", "GitHub did not answer for {repo} ({why})", "gh api repos/{repo} --jq .full_name"),
    "github:hidden": ("note", "reads {repos:commas} with {source}, not the token your jobs read"),
    "github:ok": ("ok", "reads {repos:commas} with {source}"),
    "permissions:skipped": ("skipped", "needs the GitHub token"),
    "permissions:app_unshown": ("unread", "GitHub gave the App's token without its permissions"),
    "permissions:app_lacks": ("missing", "Mandately's GitHub App lacks {labels:list}, which the git connection uses, so "
                                         "each read or write that needs {it} fails"),
    "permissions:app_ok": ("ok", "the App holds each permission the git connection uses: {labels:list}"),
    "permissions:repo_scope": ("ok", "a classic token with the repo scope, which holds each permission the git "
                                     "connection uses"),
    "permissions:token_lacks": ("missing", "the token lacks {labels:list}, which the git connection uses: GitHub "
                                           "refused a read of {each} in {where}, so each pass that needs {it} fails"),
    "permissions:token_unread": ("unread", {"line": "GitHub did not answer a read of {read}", "then": {"why": " for {why}"}}),
    "permissions:token_ok": ("ok", "the token reads with each permission the git connection uses: {labels:list}"),
    "permissions:scopes": ("unread", "the token reads with each permission the git connection uses: {labels:list}; "
                                     "GitHub shows this token's scopes, {scopes}, and not the repo scope"),
    "permissions:fine_grained": ("unread", "the token reads with each permission the git connection uses: "
                                           "{labels:list}; GitHub does not show a fine-grained token's write access"),
    "fetch:ok": ("ok", "fetches origin without a prompt"),
    "fetch:refused": ("missing", "git could not fetch origin ({last})"),
    "fetch:no_origin": ("skipped", "this checkout has no origin"),
    "tools:skipped": ("skipped", "needs your rules and Multica"),
    "tools:mistake": ("missing", "the agent files have a mistake ({why})"),
    "tools:none": ("note", "your rules define no agents in .mandately/agents/"),
    "tools:unread": ("unread", "the agents could not be read ({why})"),
    "tools:lacking": ("missing", "{lacking:commas}", "mand agents push"),
    "tools:by_hand": ("missing", "{lacking:commas}"),
    "tools:no_library": ("unread", "this Multica shows no MCP library"),
    "tools:ok": ("ok", "{names:commas} {have} them"),
    "repos:skipped": ("skipped", "needs your rules and Multica"),
    "repos:no_repos": ("skipped", "your rules name no repositories"),
    "repos:unread": ("unread", "the workspace's repositories could not be read ({why})", "multica repo list"),
    "repos:lacking": ("missing", "{repos:commas} {are} not registered with the workspace, so your agents' runs start "
                                 "without a checkout", "mand agents push"),
    "repos:by_hand": ("missing", "{repos:commas} {are} not registered with the workspace, so your agents' runs start "
                                 "without a checkout", "multica repo add {urls}"),
    "repos:ok": ("ok", "{repos:commas} registered with the workspace"),
    "schedule:systemd": ("ok", "systemd timers for this checkout, running{watch}"),
    "schedule:hatchet": ("ok", "the Hatchet worker's systemd service for this checkout, running{watch}"),
    "schedule:tmux": ("ok", "mand schedule in the tmux session mandately, for this checkout{watch}"),
    "schedule:problem": ("missing", "{problem}", "{command}"),
    "schedule:ledger_ok": ("ok", "{said}{watch}"),
    "schedule:ledger_late": ("missing", "{said}{watch}"),
    "schedule:stack": ("missing", "nothing runs your other jobs on this machine{ran}{watch}", "mand schedule install"),
    "schedule:watch_ran": ("ok", "the watch ran at {last:%H:%M}"),
    "schedule:none": ("missing", {"line": "nothing runs your jobs on this machine",
                                  "then": {"last": ": the watch last ran {last:%d %B %H:%M}", "ran": "{ran}"}},
                      "mand schedule install"),
    "blocks:old": ("note", "{old} {heads} block ## Initiative, the heading before projects. It reads the same as ## "
                           "Outcomes"),
    "chat:watch_lacks": ("missing", "the stack's watch lacks {rows}, so it pushes nothing to your chat"),
    "chat:mistake": ("missing", "{why}"),
    "chat:no_webhook": ("missing", "{why}"),
    "chat:later": ("later", "{where}; it pushes once its `writes` is true"),
    "chat:ok": ("ok", "{where}"),
    "cloud:lacks": ("missing", "{kind}: {where} lacks {rows}, so the watch starts no test box",
                    {"line": "", "then": {"alone": "ssh-keygen -t ed25519 -N '' -f {key}"}}),
    "cloud:later": ("later", "{kind}, with its keys and the box key on {where}; it starts boxes once its `writes` is "
                             "true"),
    "cloud:ok": ("ok", "{kind}, with its keys and the box key on {where}"),
    "keys:missing": ("missing", "{said:semi}", "{command}"),
    "keys:ok": ("ok", "each service of the stack holds the keys keys.yml gives it"),
    "zones:skipped": ("skipped", "needs your rules"),
    "zones:mistake": ("missing", "zones.yml has a mistake ({why})"),
    "zones:ok": ("ok", "{n} zone{s}: {names:commas}"),
    "zones:none": ("note", "your rules name no zones, so the isolation check has nothing to check yet"),
    "statuses:skipped": ("skipped", "needs the GitHub token"),
    "statuses:later": ("later", "needed once your rules are on, to post the merge check"),
    "statuses:app_may_not": ("missing", "the App may not post check runs in {repo}, which is how it posts the merge "
                                        "check"),
    "statuses:may_not": ("missing", "the token may not post them in {repo}"),
    "statuses:app_unshown": ("unread", "GitHub shows no permissions for a GitHub App, which posts the merge check as a "
                                       "check run"),
    "statuses:unshown": ("unread", "GitHub shows no permissions for this kind of token"),
    "statuses:app_ok": ("ok", "the App may post the merge check as a check run"),
    "statuses:ok": ("ok", "the token may post the merge check"),
    "protection:skipped": ("skipped", "needs the GitHub token"),
    "protection:later": ("later", "needed once your rules are on: main requires {check}"),
    "protection:unprotected": ("missing", "{repo} lets a change merge to {branch} without {check}", "", "unprotected"),
    "protection:app_unpinned": ("missing", "main in {repo} requires {check} from any account that may write to it, so "
                                           "an agent's push account can post it", "", "unpinned"),
    "protection:unread": ("unread", "the token may not read the branch protection of {repo}",
                          "gh api repos/{repo}/branches/{branch}/protection --jq .required_status_checks.contexts"),
    "protection:blind": ("missing", "main in {repo} requires {names:commas} besides {check}, and the token may not read "
                                    "{it}"),
    "protection:unseen": ("note", "main in {repo} requires {names:commas}, which the token finds in no commit status and "
                                  "no GitHub Actions job: the merge check never sees {it} red"),
    "protection:unpinned": ("note", "main requires {check}, and any account that may write to your repository can post "
                                    "it, an agent's push account too", "", "unpinned"),
    "protection:ok": ("ok", {"line": "main requires {check} from Mandately's GitHub App",
                             "then": {"also": ", and the token reads {also:commas}"}}),
}
PIECE_WORDS = {
    "source:multica": "the multica sign-in", "source:gh": "the gh sign-in", "source:file": "the token in {home}",
    "source:shell": "{key} of this shell", "source:app": "Mandately's GitHub App",
    "source:watch_app": "Mandately's GitHub App, as the stack's watch has it",
    "source:watch_gh": "the gh sign-in's token the stack's watch has", "source:watch": "the token the stack's watch has",
    "schedule:stack_ok": "; the stack runs the watch",
    "schedule:stack_lacks": "; the watch is the stack's, and the line Mandately's stack says what it lacks",
    "tools:absent": "{name} is not on the board", "tools:no_server": "{name} has none",
    "chat:where": {"line": "{name}", "then": {"variable": ", with the webhook's address in {variable}"}},
    "cloud:here": "this machine", "cloud:watch": "the stack's watch",
    "keys:watch": "the stack's watch", "keys:service": "the stack's {service}",
    "keys:lacks": "{who} lacks {rows}", "keys:neither": "{who} has neither {rows:nor}",
    "keys:row": "keys.yml: {name} held_by {held}: missing from {where}",
    "keys:file": "keys.yml: {name} held_by {held}: {shown} is not a file on this machine",
    "keys:made_row": "keys.yml: {name} held_by {held}: missing from .env",
    "keys:unmade": "the stack's .env lacks {rows:list}",
    "account:unsaid": "the board did not say", "writes:all": "the board's writes are on",
    "writes:none": "the board's writes are off, the watch week",
    "writes:some": "the board's writes on: {on:list}; off: {off:list}",
    "protection:app": ", with Mandately's GitHub App as its source",
}


# The pieces that run on another machine than the stack (STK-4498): where, and the command that puts each in place
# there, as `mand ready` names it (cli/ready.py `_wake`, `_tools`). The wake hook runs on the machine that runs the
# agents' daemon; Mandately's tools are `mand mcp`, which the agents' runtime starts for each run.
RUNS_ON = {"wake": {"on": "daemon", "command": "mand wake install"},
           "tools": {"on": "runtime", "command": "mand agents push", "runs": "mand mcp"}}


def listed(readings: list[dict]) -> dict:
    """Settings > Setup check (STK-5394, from cli/settings.py `setup_check`): each piece in the order of the newest
    whole check, with when and where it was read, its rule, "N of M" in place and the first one missing, else the first
    it could not read where the machine could have (`unread`, as `mand ready` ends, core.setup_check `unread`: A
    connection down's silent board reads "Nothing is missing" no more). `readings` is `ready.readings` (a snapshot's
    marks on the stack)."""
    s = setup(readings)
    whole = next((r for r in readings if not r.get("part")), None)
    order = {p.get("key"): i for i, p in enumerate((whole or {}).get("pieces") or [])}
    pieces = sorted(s["pieces"], key=lambda p: order.get(p["key"], len(order)))       # mand ready's order
    out = [{"key": p["key"], "label": p["label"], "state": p["state"], "detail": p.get("detail") or "",
            "fix": p.get("fix") or "", "command": p.get("command") or "", "at": p["at"], "where": p["where"],
            "rule": rule(*PIECE_RULES.get(p["key"], ("cli/ready.py", p["key"]))),
            "runs_on": RUNS_ON.get(p["key"])} for p in pieces]
    first = next((p for p in out if p["state"] == "missing"), None)
    silent = {p["key"] for p in unread(pieces)}
    missed = None if first else next((p for p in out if p["key"] in silent), None)
    return {"at": s["at"], "where": s["where"], "pieces": out, "have": sum(1 for p in out if p["state"] in HAVE),
            "of": len(out), "missing": s["missing"], "first": first, "unread": missed, "says": s["says"],
            "rules": {"order": rule("cli/ready.py", "check"), "kept": rule("cli/ready.py", "record")}}
