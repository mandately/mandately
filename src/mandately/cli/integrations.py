# SPDX-License-Identifier: BUSL-1.1
"""Settings > Integrations on the stack's page (STK-3076, reworked to the canvas's AppIntegrations by STK-3733;
decisions UI2, UI28, UI30, UI31 and UI34 in the operating company's docs/operating-company-runbook/11_ui_gaps.md): every
connection Mandately has, in a gallery by what it does, one status per card, and a short panel; the setup check as the
banner, with its first missing piece and the fix.

A status is proven where something proves it, never only read from the rules. The setup check (`cli/ready.py`) proves
Multica, GitHub, the merge check required on main, Claude Code's sign-in, the team chat and the cloud. Its result is
kept on the ledger by each machine that ran it (`ready.record`): the daemon's machine, through `mand ready`, and the
stack, through the page's Run the check. core.setup_check `setup` reads them as one check: each piece's newest reading
that read it, with when and where. The watch proves the rest from what it keeps: each alerts source's last good read
(its cursor, moved only once the source answered, core.incidents `run`), a source it could not connect, with why
(core.passes `unconnected`), a notice a chat did not take (core.notify `failed`), a spend source's last read (core.spend
`READ`) and the scheduler's beat (core.notify `BEAT`). The watch only builds a chat or the cloud, so the setup check
alone proves them. A team chat's card also reads each notice its marks keep (core.notify `MARK`: pushed, held by a rule,
waiting for quiet hours, or not taken, which `mand health` names as `unpushed_notices`), with the rule that decided it,
and its notice rules in the order the engine reads them, `other` last (connections.yml `notify.rules`, STK-4503). The
words a failed alerts read answered are kept nowhere (core.incidents `run` puts them in the pass's `failed` only), so
the panel shows when the watch last read the source. A connection nothing proves yet is "Not checked yet", and a
connection the rules leave out is "Not used by your rules" (UI28), so one that is needed and missing stands out. Test
builds a connection as the watch does: its settings load and its secret is found.

The Merge check card says who may post the check (STK-4502, section 2's row 2.101, STK-2872): Mandately posts it with
its GitHub App or with the GitHub token (`github_source`), and the setup check's `protection` piece says whether main
requires it from that App, from any account that may write to the repository, or not at all (`poster`, by the piece's
state and reason, never its words). Each alerts card counts its own incidents opened this week (`facts` `opened`) and
says how they open, resolve and close, as core.incidents does.

Every card names the rules that decide it (UI31: connections.yml and its section, the setup check's pieces, the marks).
Its panel holds the keys of its connections.yml entry as settings in place (STK-4072, outcome 2's item 9): each the one
setting pattern (shell.js `setting`, STK-4063) with where its value comes from (UI30), whose change opens as a pull
request; a card the rules leave out connects through the same pattern (UI28), and the page's check refuses a kind this
version has no connection for and a deploy workflow's repository `repos` lacks (`lacking`). `FIELDS` names every key
of connections.yml it draws, `FILES_ONLY` each it draws as no field, with why. The Library's Connections, the editor of
the same keys before it, has no address since mandately d65db2f9 (STK-4288, after outcome 2's parity read, STK-4077):
each panel's Advanced > Edit rules opens connections.yml's page in Settings > Files. The read is stored by
the Keeper (core.reads, UI17): `data` reads the marks and rows once, keeping them as `facts`, and `said_on` reads on
top only what the page's own acts write, the setup check and Use its own token, so Run the check shows at once.

A secret is named, never read back: the page learns whether a variable is set where Mandately runs, never its value.
The GitHub token test (`own_token`) reads each permission Mandately needs with the token, and answers per permission.

Use its own token (STK-3116): the token of Mandately's own is GITHUB_TOKEN in ~/.config/mandately/env on the server.
`mand up` brings it to the stack as OWN_SECRET while the stack uses another (`cli/up.py` `switch_token`), so Test reads
it where the page runs. An owner's Use its own token, once Test is clean, is kept on the ledger as them (`choose`, the
mark core.token_choice `CHOSEN`); the next `mand up` then replaces the stack's GITHUB_TOKEN with it and restarts the watch
and the dashboards on it. Its value goes through the tokens file, the stack's .env and the watch's connections.env (its
keys.yml row, STK-3321) only: never argv, the page or the ledger.

Its calls (cli/page.py): `/api/integrations` (STK-3076) shows the setup check each machine keeps on the ledger
(`ready.record`, a mark per machine, from `mand ready` and the page's Run the check, `/api/ready`) and each connection's
status, never a secret's value; `/api/integrations/test` and `/api/integrations/token` test a connection and the GitHub
token, `/api/integrations/protect` makes main require the merge check, and an owner's Use its own token
(`/api/integrations/own`, STK-3116) is kept on the ledger as them, once the token that waits on the stack tests clean;
the next mand up on the server moves the stack to it. One setup check runs at a time on a page (`api_ready`).
`/api/integrations` also carries what the panels change (`edits`), read beside the stored read while connections.yml
says the same: the stored read is kept by the rules' version, which leaves connections.yml out.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

from mandately.cli import local, page
from mandately.cli import ready as ready_cli
from mandately.cli.local import CliError
from mandately.core import schedule as core_schedule
from mandately.core import setup_check, token_choice

STACK = "stack"                 # where the page's own check runs: the `mandately` service of the stack
GH_SIGNIN, OWN, APP = "gh", "token", "app"      # where Mandately's GitHub token comes from (adapters/github.py)
SECRET_HOME = "~/.config/mandately/env"
SIGNIN_SOURCE = "MANDATELY_GITHUB_SOURCE"      # cli/up.py SOURCE: gh when the stack's GITHUB_TOKEN is the gh sign-in's
OWN_SECRET = "MANDATELY_OWN_GITHUB_TOKEN"     # the stack's copy of the tokens file's GITHUB_TOKEN, until it is used
FINISH = "mand up"                          # what moves the stack to the token, run on the server
# The permissions a token of Mandately's own needs on each repository, as GitHub names them for a fine-grained token:
# (key, name, the access it needs).
PERMISSIONS = (("contents", "Contents", "Read"), ("pull_requests", "Pull requests", "Read and write"),
               ("statuses", "Commit statuses", "Read and write"), ("actions", "Actions", "Read"),
               ("administration", "Administration", "Read"))

# --- the gallery: each category and its connections, as the canvas's AppIntegrations draws them ----------------------
# A card: (key, name, the section of connections.yml and the kind it names, or None, what it reads and does). The
# categories in the canvas's order (UI34: Integrations names the area, and each card is a connection).
CATEGORIES = (
    ("Board", (("multica", "Multica", ("board", "multica"), "Your board: each issue's timeline, the people and "
                "their words. Mandately records from it, and once your rules are on it writes there too."),
               ("control", "Control issue", None, "Where your controls are recorded on the board: hold, pause, "
                "capacity and shifts, from Overview."))),
    ("Code", (("github", "GitHub", ("git", "github"), "Reads your history and pull requests, and posts the merge "
               "check."),
              ("merge_check", "Merge check", None, "Mandately's status on every pull request: it passes when your "
               "rules are met."),
              ("github_app", "GitHub App", None, "Mandately's own name on the merge check, and a rate limit of its "
               "own, apart from the token your agents and CI share."))),
    ("Agents' model", (("claude", "Claude Code", None, "The model your agents run in, on your server."),)),
    ("Scheduler", (("hatchet", "Hatchet", None, "The clock: each job of your schedule, run on time, with its "
                    "history."),)),
    ("Alerts", (("grafana", "Grafana", ("alerts", "grafana"), "Each firing alert rule opens an incident on your board, "
                 "at the severity its labels give. Once it stops firing the incident is resolved, and it closes when "
                 "its issue closes."),
                ("sentry", "Sentry", ("alerts", "sentry"), "New, regressed and escalating issues open incidents on "
                 "your board, at their level. Once Sentry stops reporting one it is resolved, and closing its issue "
                 "as done resolves it in Sentry."),
                ("probe", "Uptime probes", ("alerts", "probe"), "Each public address that stops answering as "
                 "expected opens an incident, with no severity. Once it answers again the incident is resolved, and "
                 "it closes when its issue closes."))),
    ("Spend", (("openrouter", "OpenRouter", ("spend", "openrouter"), "What each key spent this month, and its "
                "budget's cap."),
               ("anthropic", "Anthropic", ("spend", "anthropic"), "What each workspace of your organisation cost "
                "this month."),
               ("openai", "OpenAI", ("spend", "openai"), "What each API key of your organisation cost this month."),
               ("portkey", "Portkey", ("spend", "portkey"), "What each virtual key cost this month, and its "
                "budget's cap."),
               ("litellm", "LiteLLM", ("spend", "litellm"), "What each virtual key spent this month, and its "
                "budget's cap."),
               ("azure_openai", "Azure OpenAI", ("spend", "azure_openai"), "What each Azure OpenAI resource cost "
                "this month."),
               ("azure_costs", "Azure bill", ("spend", "azure_costs"), "What each Azure subscription cost each "
                "day, by service and resource group."),
               ("github_actions", "GitHub Actions", ("spend", "github_actions"), "What your Actions minutes cost "
                "this month."),
               ("aws_costs", "AWS bill", ("spend", "aws_costs"), "What each AWS account cost this month."),
               ("hetzner_costs", "Hetzner bill", ("spend", "hetzner_costs"), "What each Hetzner project cost this "
                "month, estimated from its servers."),
               ("gcp_costs", "Google Cloud bill", ("spend", "gcp_costs"), "What Gemini and the rest of Google Cloud "
                "cost this month, from your billing export."),
               ("postgres_costs", "Your database's costs", ("spend", "postgres_costs"), "What your own database "
                "says each key cost each day, as an estimate."),
               ("github_ci", "CI jobs", ("spend", "github_ci"), "Your CI jobs each day: their hours on your own "
                "runners, their minutes on GitHub's."))),
    ("Team chat", (("slack", "Slack", ("notify", "slack"), "Notices to your team's channel: what needs a person, and "
                    "what changed."),
                   ("googlechat", "Google Chat", ("notify", "googlechat"), "Notices to your team's space: what needs "
                    "a person, and what changed."))),
    ("Cloud for test boxes", (("aws", "AWS", ("cloud", "aws"), "Test boxes as EC2 instances in your account."),
                              ("hetzner", "Hetzner", ("cloud", "hetzner"), "Test boxes as servers in your Hetzner "
                               "project."),
                              ("azure", "Azure", ("cloud", "azure"), "Test boxes as virtual machines in one resource "
                               "group."))),
)
CARDS = {key: (cat, name, named, about) for cat, cards in CATEGORIES for key, name, named, about in cards}
# The variables each connection reads where Mandately runs, by name: the page says whether each is set, never its value.
SECRETS = {
    "multica": ("MULTICA_TOKEN",), "github_app": ("MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY"),
    "grafana": ("GRAFANA_TOKEN",), "sentry": ("SENTRY_AUTH_TOKEN",), "probe": (),
    "slack": ("SLACK_WEBHOOK_URL",), "googlechat": ("GOOGLE_CHAT_WEBHOOK_URL",),
    "openrouter": ("OPENROUTER_PROVISIONING_KEY",), "anthropic": ("ANTHROPIC_ADMIN_KEY",),
    "openai": ("OPENAI_ADMIN_KEY",), "portkey": ("PORTKEY_ADMIN_KEY",), "litellm": ("LITELLM_ADMIN_KEY",),
    "azure_openai": ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"),
    "azure_costs": ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"),
    "github_actions": ("GITHUB_TOKEN",), "aws_costs": ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"),
    "hetzner_costs": ("HCLOUD_TOKEN",), "gcp_costs": ("GCP_BILLING_CREDENTIALS",), "postgres_costs": ("DATABASE_URL",),
    "github_ci": ("GITHUB_TOKEN",),
    "aws": ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"),
    "hetzner": ("HCLOUD_TOKEN",), "azure": ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"),
}
# The setup check's pieces each card shows, the first one deciding its status.
PIECES = {"multica": ("multica", "account", "daemon", "tools", "repos", "blocks"),
          "github": ("github", "permissions", "push", "fetch"), "merge_check": ("protection", "statuses"),
          "claude": ("signin", "path", "wake"), "slack": ("chat",), "googlechat": ("chat",), "aws": ("cloud",),
          "hetzner": ("cloud",), "azure": ("cloud",)}
# One status word per card (the canvas's AppIntegrations), and its tone: ok, warn, bad, or none for a connection the
# rules leave out. "Not checked yet" is a card nothing has proven yet, "Once your rules are on" one the watch week holds.
CONNECTED, PROVEN, ONLINE, REQUIRED, FIX = "Connected", "Proven", "Online", "Required on main", "To fix"
UNUSED, UNCHECKED, LATER = "Not used by your rules", "Not checked yet", "Once your rules are on"
TONE = {CONNECTED: "ok", PROVEN: "ok", ONLINE: "ok", REQUIRED: "ok", FIX: "bad", UNUSED: "", UNCHECKED: "warn",
        LATER: "warn"}
# A piece's state, as a status: the card's own word for a piece that read well (`ok`), else these.
FROM_PIECE = {"missing": FIX, "unread": FIX, "later": LATER, "skipped": UNCHECKED}
# Claude Code's sign-in until a check read it: the stack cannot see the daemon, so only the daemon's machine proves it.
ON_DAEMON = "mand ready on the daemon's machine proves it"
CONNECTIONS = "connections.yml"


# --- the cards ------------------------------------------------------------------------------------------------------
def github_source(environ, env_file: Path | None = None) -> str:
    """Where Mandately's GitHub token comes from, in adapters/github.py's order: its App, its own token, the gh
    sign-in. While a token of its own waits (`waiting`), the one in use is not it: the sign-in's. On the stack, the
    sign-in's token is its GITHUB_TOKEN, which `mand up` marks with MANDATELY_GITHUB_SOURCE=gh (STK-3079)."""
    from mandately.adapters.github import APP_ID
    if environ.get(APP_ID):
        return APP
    if waiting(environ, env_file) or environ.get(SIGNIN_SOURCE) == GH_SIGNIN:
        return GH_SIGNIN
    return OWN if environ.get("GITHUB_TOKEN") or environ.get("GH_TOKEN") else GH_SIGNIN


def waiting(environ, env_file: Path | None = None) -> str:
    """The token of Mandately's own that waits to be used: OWN_SECRET where Mandately runs, else GITHUB_TOKEN in its
    tokens file; "" when there is none, or it is the token in use already."""
    filed = local.read_env_file(env_file or local.env_file())
    own = (environ.get(OWN_SECRET) or filed.get("GITHUB_TOKEN") or "").strip()
    used = (environ.get("GITHUB_TOKEN") or environ.get("GH_TOKEN") or "").strip()
    return own if own != used else ""


def _entry(conns: dict, section: str, kind: str) -> tuple[str, dict] | None:
    """(where connections.yml gives the connection `kind` in `section`, its settings): `alerts`, `alerts[1]`, `spend`,
    `notify`...; None when the section names another kind or none."""
    if section in ("spend", "alerts"):          # one source or a list of them (STK-3042 M1 for alerts)
        if section not in conns:
            return None
        entries = local.spend_entries if section == "spend" else local.alerts_entries
        return next(((w, cfg) for w, cfg in entries(conns[section]) if cfg["kind"] == kind), None)
    cfg = conns.get(section)
    return (section, cfg) if isinstance(cfg, dict) and cfg.get("kind") == kind else None


def _named(conns: dict, section: str, kind: str) -> dict | None:
    """The settings connections.yml gives the connection `kind` in `section`, or None when it names another or none."""
    found = _entry(conns, section, kind)
    return found[1] if found else None


def _secrets(key: str, cfg: dict | None, environ, keys=None) -> list[dict]:
    """Each variable the connection reads, by name: whether it is set where Mandately runs, never its value, and who
    keys.yml says holds it (`held`, evidence.rotation: `stack:mandately`), [] where keys.yml names no holder."""
    names = SECRETS.get(key, ())
    if key in ("slack", "googlechat") and cfg and cfg.get("webhook"):
        names = (str(cfg["webhook"]),)          # the variable the section names (adapters/webhook.py)
    out = []
    for n in names:
        row = keys.row(n) if keys is not None else None
        out.append({"name": n, "found": bool(environ.get(n)), "held": list(row.held_by) if row else []})
    return out


def facts(ledger, now: datetime) -> dict:
    """What the watch keeps on the ledger that the cards read, read once for the stored screen: when it last read the
    board or git (`watched`, None before its first pass), each alerts source's last good read (`alerts`, by kind: its
    cursor, core.incidents `run`, which moves it only once both reads answered, so a source that fails every pass stays
    behind `watched`), the incidents opened this week and the test boxes up, the sources it could not connect with
    why (core.passes `unconnected`), each chat's newest notice it did not take (core.notify `failed`) and each notice
    it keeps (`notices`), each spend source's last read (core.spend `READ`), and the scheduler's beat (core.notify
    `BEAT`). The watch only builds a chat or the cloud, so nothing here proves them: the setup check does."""
    out = {"watched": None, "alerts": {}, "incidents": 0, "opened": {}, "boxes": 0, "unconnected": {}, "unpushed": {},
           "spend": {}, "beat": None, "notices": {}}
    if ledger is None:
        return out
    from mandately.core import incidents, notify, passes, spend
    seen = [c for c in (ledger.cursor("watch:board"), ledger.cursor("watch:git")) if c is not None]
    out["watched"] = max(seen).isoformat() if seen else None
    for _, cards in CATEGORIES:
        for key, _, named, _ in cards:
            if named and named[0] == "alerts":
                read = ledger.cursor(f"{incidents.CURSOR}:{key}")
                out["alerts"][key] = read.isoformat() if read else None
    out["incidents"] = sum(1 for _ in ledger.rows(kind="incident", since=now - timedelta(days=7)))
    for r in incidents.incidents(ledger):       # each source's incidents opened this week, smoke tests left out
        if r.opened >= now - timedelta(days=7) and not r.data.get("smoke"):
            src = str(r.data.get("source") or "")
            out["opened"][src] = out["opened"].get(src, 0) + 1
    out["boxes"] = sum(1 for r in ledger.rows(kind="box", open_only=True) if r.closed is None)
    out["unconnected"] = {u["where"]: {"since": u["since"], "why": u.get("why") or ""} for u in passes.unconnected(ledger)}
    for m in notify.failed(ledger):             # oldest first: the newest of each chat stays
        out["unpushed"][m["chat"]] = {"since": m.get("at"), "last": m.get("last"), "why": m.get("error") or ""}
    out["notices"] = notices(ledger)
    for name, raw in ledger.marks(spend.READ).items():
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if isinstance(d, dict):
            out["spend"][name.removeprefix(spend.READ)] = {"ok": d.get("ok"), "tried": d.get("tried")}
    try:
        beat = json.loads(ledger.marks(notify.BEAT).get(notify.BEAT) or "null")
    except ValueError:
        beat = None
    out["beat"] = beat if isinstance(beat, dict) and beat.get("beat") else None
    return out


NOTICE = ("kind", "text", "ref", "state", "rule", "why", "at", "last", "tries", "error", "until", "said")


def notices(ledger) -> dict[str, list[dict]]:
    """Each chat's notices as core.notify keeps them, one mark per notice and chat (`notify:<chat>:<key>`), while its
    fact holds: pushed, held by a rule, waiting for quiet hours (`quiet`, `until` their end) or not taken (`failed`,
    tried again on each pass, as core.health `unpushed_notices` names it), with the rule that decided it and its why.
    Not taken first, oldest first, as `mand health` lists them; then the rest, newest first. Never whom an ask is for."""
    from mandately.core import notify
    out: dict[str, list[dict]] = {}
    for name, raw in ledger.marks(notify.MARK).items():
        try:
            mark = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(mark, dict) or ":" not in name.removeprefix(notify.MARK):
            continue
        chat, key = name.removeprefix(notify.MARK).split(":", 1)
        out.setdefault(chat, []).append({"key": key, **{k: mark.get(k) for k in NOTICE}})
    for items in out.values():
        items.sort(key=lambda m: (str(m["at"]), m["key"]))
        failed = [m for m in items if m["state"] == "failed"]
        items[:] = failed + sorted((m for m in items if m["state"] != "failed"), key=lambda m: str(m["at"]),
                                   reverse=True)
    return out


def notice_rules(conns: dict) -> dict:
    """A team chat's notice rules as core.notify reads them (`settings`): each row of connections.yml `notify.rules`
    in order, its `when`, `match`, `then` and `why`, with its place in the file; then `other`, the row the engine reads
    last, which pushes (core.notify `other_rule`). A section with a mistake gives no rows and the mistake in words."""
    from mandately.core import notify
    section = conns.get("notify") if isinstance(conns.get("notify"), dict) else {}
    try:
        conf = notify.settings(section)
    except ValueError as e:
        return {"rows": [], "error": str(e)}
    last = notify.other_rule(conf.other_every_h)
    return {"rows": [{"id": r.id, "when": list(r.when), "match": r.match.pattern if r.match is not None else None,
                      "then": r.route, "why": r.why, "quiet": r.quiet, "every_h": r.every_h,
                      "rule": {"file": CONNECTIONS, "key": f"notify.rules[{n}]"}} for n, r in enumerate(conf.rules)] +
            [{"id": last.id, "when": [], "match": None, "then": last.route, "why": last.why, "quiet": last.quiet,
              "every_h": last.every_h, "rule": {"file": "core/notify.py", "key": "other_rule"}}], "error": None}


def cards(conns: dict, s: dict, *, environ, links: dict, control_issue: str | None, ledger=None,
          now: datetime | None = None, kept: dict | None = None, keys=None) -> list[dict]:
    """Each category with its cards: the status in words and its tone, the line under it, the last error in words
    (`error`: {why, since}), the rules that decide it (`rules`: [{file, key}], UI31), and each secret by name. Its
    settings, each with where its value comes from (UI30), are `edits`', read beside the stored read. `kept` is `facts`,
    else read from `ledger`."""
    by_key = {p["key"]: p for p in s["pieces"]}
    f = kept if kept is not None else facts(ledger, now or datetime.now(timezone.utc))
    source = github_source(environ)
    git = conns.get("git") or {}
    repos = [str(r) for r in git.get("repos") or []]
    out = []
    for cat, items in CATEGORIES:
        row = []
        for key, name, named, about in items:
            found = _entry(conns, *named) if named else None
            where, cfg = found if found else (None, None)
            pieces = [by_key[k] for k in PIECES.get(key, ()) if k in by_key]
            status, sub, error = _status(key, cfg, pieces[0] if pieces else None, conns, source=source, repos=repos,
                                         environ=environ, links=links, control_issue=control_issue, facts=f,
                                         where=where)
            rules = ([{"file": CONNECTIONS, "key": where or named[0]}] if named else []) + \
                _rules(key, conns, control_issue) + [{"file": setup_check.READY, "key": k} for k in PIECES.get(key, ())]
            if key == "merge_check":
                rules.append({"file": "adapters/github.py", "key": "required_sources"})
            row.append({"key": key, "name": name, "cat": cat, "about": about, "status": status,
                        "tone": TONE.get(status, "ok"),          # the control issue's "On WX-1"
                        "sub": sub, "error": error, "named": cfg is not None, "used": status != UNUSED,
                        "panel": PANEL.get(key, "connection"), "pieces": pieces, "rules": rules, "where": where,
                        "secrets": _secrets(key, cfg, environ, keys) if key in SECRETS else [],
                        "test": named is not None and named[0] != "board",
                        "section": named[0] if named else None,
                        **({"notice_rules": notice_rules(conns)} if key in CHATS and cfg is not None else {}),
                        **({"poster": poster(conns, pieces[0] if pieces else None, source)}
                           if key == "merge_check" else {})})
        out.append({"name": cat, "items": row})
    return out


def poster(conns: dict, first: dict | None, source: str) -> dict:
    """Who may post the merge check (2.101): its name on a pull request (connections.yml `git.check_context`, else
    adapters/github.py `CHECK_CONTEXT`), who posts it (`posts`: `app`, Mandately's GitHub App, else `token`, the GitHub
    token's account) and whom main requires it from, as the setup check's `protection` piece read it (`required`: `app`
    when it is required from Mandately's App alone, `any` from any account that may write to the repository, `none`
    where main merges without it, None before a check read it)."""
    from mandately.adapters.github import CHECK_CONTEXT
    state, reason = (first.get("state"), first.get("reason")) if first is not None else (None, None)
    required = "none" if reason == "unprotected" else "any" if reason == "unpinned" else \
        "app" if state == "ok" else None
    return {"context": str((conns.get("git") or {}).get("check_context") or CHECK_CONTEXT),
            "posts": "app" if source == APP else "token", "required": required}


CHATS = ("slack", "googlechat")       # the team chat's cards: each reads its notices and the notice rules
PANEL = {"github": "github", "merge_check": "check", "claude": "claude", "control": "control", "hatchet": "stack",
         "multica": "board"}


def _rules(key: str, conns: dict, control_issue: str | None) -> list[dict]:
    """The rules beyond its connections.yml section and the setup check's pieces that decide a card (UI31)."""
    named = (conns.get("board") or {}).get("control")
    section = (CARDS[key][2] or (None,))[0]
    return {
        "control": [{"file": CONNECTIONS, "key": "board.control"} if named or not control_issue else
                    {"file": "core/control.py", "key": "at_issue"}],
        "merge_check": [{"file": CONNECTIONS, "key": "git.check_context"}],
        "github_app": [{"file": "keys.yml", "key": "keys.MANDATELY_GITHUB_APP_ID"}],
        "hatchet": [{"file": "schedule.yml", "key": "jobs"}, {"file": "core/notify.py", "key": "beat"}],
    }.get(key, []) + ([{"file": "core/passes.py", "key": "unconnected"}]
                      if section in ("alerts", "spend", "notify", "cloud") else []) + \
        ([{"file": "core/incidents.py", "key": "run"}] if section == "alerts" else []) + \
        ([{"file": "core/spend.py", "key": "READ"}] if section == "spend" else []) + \
        ([{"file": "core/notify.py", "key": "failed"}] if section == "notify" else [])


def _from_check(first: dict | None, ok: str = CONNECTED) -> tuple[str, dict | None] | None:
    """(the status the deciding piece of the setup check gives, the last error in words), or None before a check read
    it."""
    if first is None:
        return None
    state = first["state"]
    status = ok if state in ("ok", "note") else FROM_PIECE[state]
    return status, ({"why": first.get("detail") or "", "since": first.get("at"), "by": first.get("where")}
                    if status == FIX else None)


def _down(f: dict, *where: str) -> dict | None:
    """The watch's last error in words for a source it could not connect (core.passes `unconnected`), by where."""
    for w in where:
        u = f["unconnected"].get(w)
        if u:
            return {"why": u["why"], "since": u["since"], "by": "watch"}
    return None


def _status(key: str, cfg: dict | None, first: dict | None, conns: dict, *, source: str, repos: list[str], environ,
            links: dict, control_issue: str | None, facts: dict | None = None, where: str | None = None,
            incidents: int | None = None, boxes: int | None = None) -> tuple:
    """(the status in words, the line under it, the last error in words or None). `facts` is `facts`'s."""
    f = facts or {"watched": None, "alerts": {}, "incidents": incidents or 0, "opened": {}, "boxes": boxes or 0,
                  "unconnected": {}, "unpushed": {}, "spend": {}, "beat": None}
    checked = _from_check(first)
    if key == "multica":
        if cfg is None:
            return FIX, "your rules name no board", None
        st, err = checked or (UNCHECKED, None)
        return st, f"workspace {cfg.get('workspace') or ''}".strip(), err
    if key == "control":
        how = "named in connections.yml" if (conns.get("board") or {}).get("control") else "found by its tag"
        return (f"On {control_issue}", f"{control_issue}, {how}", None) if control_issue else \
            (FIX, "no control works until one is made", None)
    if key == "github":
        if cfg is None:
            return FIX, "your rules name no repositories", None
        n = f"{len(repos)} {'repository' if len(repos) == 1 else 'repositories'}"
        on = {GH_SIGNIN: "on your gh sign-in", OWN: "on its own token", APP: "on its GitHub App"}[source]
        st, err = checked or (UNCHECKED, None)
        return st, f"{n}, {on}", err
    if key == "merge_check":
        context = str((conns.get("git") or {}).get("check_context") or "mandately/merge-check")
        if not conns.get("git"):
            return FIX, "needs GitHub", None
        st, err = _from_check(first, REQUIRED) or (UNCHECKED, None)
        unset = first is not None and first.get("reason") == "unprotected"           # ready.REASONS
        return st, "main merges without it" if st == FIX and unset else context, err
    if key == "github_app":
        from mandately.adapters.github import APP_ID
        return (CONNECTED, "Mandately's own name on the merge check", None) if environ.get(APP_ID) else \
            (UNUSED, "Mandately posts with the GitHub token", None)
    if key == "claude":
        if first is None or first["state"] in ("unread", "skipped"):
            return UNCHECKED, ON_DAEMON, None
        st, err = _from_check(first, PROVEN)
        return st, "Claude refused the sign-in" if first.get("reason") == "refused" else "", err   # ready.REASONS
    if key == "hatchet":
        beat = f["beat"]
        jobs = links.get("hatchet") or ""
        if beat and beat.get("gap") and not beat["gap"].get("resumed"):
            return FIX, jobs, {"why": "no job of your schedule started since then", "since": beat["gap"]["since"],
                               "by": "watch"}
        return (ONLINE if beat else UNCHECKED), jobs, None
    if cfg is None:
        return UNUSED, "", None
    section = CARDS[key][2][0]
    if key in ("slack", "googlechat"):
        pushed = f["unpushed"].get(key)
        err = _down(f, "notify") or ({"why": pushed["why"], "since": pushed["last"] or pushed["since"], "by": "watch"}
                                     if pushed else None)
        st, from_check = checked or (UNCHECKED, None)       # the watch only builds it: the setup check proves it
        return (FIX if err else st), f"the webhook's address in {_secrets(key, cfg, environ)[0]['name']}", \
            err or from_check
    if section == "cloud":
        err = _down(f, "cloud")
        st, from_check = checked or (UNCHECKED, None)       # the same: built by the watch, proven by the check
        boxes = f["boxes"]
        return (FIX if err else st), f"{boxes} {'box' if boxes == 1 else 'boxes'} up", err or from_check
    err = _down(f, where, f"{where}.server")
    if section == "spend":
        read = f["spend"].get(key) or f["spend"].get(where) or {}
        if err is None and read.get("tried") and not read.get("ok"):
            err = {"why": "no bill was read yet", "since": read["tried"], "by": "watch"}
        if err:
            return FIX, "", err
        return (CONNECTED, "", None) if read.get("ok") else (UNCHECKED, "", None)
    n = (f.get("opened") or {}).get(key, 0)    # this source's own incidents opened this week (`facts`)
    sub = f"{n} {'incident' if n == 1 else 'incidents'} this week"
    if err:
        return FIX, sub, err
    st, err = _alerts_read(CARDS[key][1], (f.get("alerts") or {}).get(key), f["watched"])
    return st, sub, err


def _alerts_read(name: str, read: str | None, watched: str | None) -> tuple[str, dict | None]:
    """(an alerts source's status, its error) from its last good read and the watch's last pass:
    Connected while the source was read in the watch's last pass, To fix once it falls behind ("The watch has not read
    Sentry since ..."), Not checked yet before the watch's first pass. A failed read's own words are kept nowhere, so
    the error says when the source was last read."""
    if watched is None:
        return UNCHECKED, None
    if read is not None and datetime.fromisoformat(read) >= datetime.fromisoformat(watched):
        return CONNECTED, None
    why = f"the watch has not read {name} since {_day(datetime.fromisoformat(read))}" if read else \
        f"the watch has not read {name} yet"
    return FIX, {"why": why, "since": read, "by": "watch", "unread": True, "passed": watched}


def _day(d: datetime) -> str:
    """A time as the cards say it: "18 November 2026, 06:10 UTC" (core.incidents `_when`)."""
    d = d.astimezone(timezone.utc)
    return f"{d.day} {d:%B %Y}, {d:%H:%M} UTC"


# --- what a card's panel changes (STK-4072) ---------------------------------------------------------------------------
# Each card's panel holds the keys of its connections.yml entry as settings in place (shell.js `setting`, STK-4063): the
# kind and the keys its connection takes (the adapter's `SETTINGS`), then, under Advanced, the keys the core reads of
# its section (`CORE_KEYS`). A key is one setting, a map's every entry one (a step mark, a budget, a repository's deploy
# workflows) with Add for a new one, a list of rows each row one (a notice rule) with Add after its last, and the
# board's writes one switch each. A key no field fits (a cloud's machine type) shows its value with Files to change it,
# only where the file sets it. An alerts or spend source is its own card: its keys are `alerts.<n>.<key>` in a list, or
# `alerts.<key>` for the one source, so a change to it changes that source alone. A card the rules leave out (UI28)
# connects through the same pattern: one setting of its new entry, which the change puts in the list or in the section.
VIEW, ROW, ANY = "area:integrations", "[]", "*"
CORE_KEYS = {"board": ("control", "adopt"),           # cli/local.py CORE: never the connection's
             "alerts": ("project", "triage", "resolve_after", "metadata", "down_after", "reask_min", "reopen_min",
                        "refire_new_h", "max_open", "server"),     # core.incidents SETTINGS
             "notify": ("link", "quiet", "rules", "other_every_h"),            # core.notify SETTINGS
             "cloud": ("compose", "web", "env_file", "idle_hours", "max_hours", "max_boxes", "cost", "setup", "folder",
                       "setup_timeout", "merged", "carry", "reruns", "hold_hours", "grace_hours", "look", "repos",
                       "parts", "unboxed", "before", "tokens", "grid")}  # core.boxes
WRITES = ("asks", "intake", "dispatch", "timeouts", "shipping")      # connections.yml board.writes, each write
# A new entry of a map, by its key: the button that adds it.
ADDS = {"steps": "Add a step mark", "metadata": "Add a field", "budgets": "Add a budget", "tokens": "Add a project",
        "databases": "Add a database", "runners": "Add a runner", "services": "Add a service", "parts": "Add a part",
        "deploy_workflows": "Add a repository", "rules": "Add a rule", "reruns": "Add a check"}
LISTED = ("alerts", "spend")            # a section of one source or a list of them: each source its own card

# Every key of connections.yml a card's panel draws as a setting, a row of a list as `[]` and an entry of a map as `*`
# (cli/admin.py `FIELDS`, guard 5.4), and each it draws as no field, with why (`FILES_ONLY`).
_SOURCE = (ROW,)
FIELDS = tuple(page.Field(CONNECTIONS, k, VIEW, part="drawer") for k in (     # each in its connection's drawer
    *(("board", k) for k in ("kind", "workspace", "server", "project", "profile", "control", "adopt", "writes")),
    *(("board", "writes", w) for w in WRITES), ("board", "steps", ANY),
    *(("git", k) for k in ("kind", "repos", "issue_prefix", "api", "agent_markers", "deploys", "environments",
                           "workflows", "writes", "check_context", "merges")), ("git", "deploy_workflows", ANY),
    *(("alerts", *_SOURCE, k) for k in ("kind", "url", "key_labels", "org", "environment", "projects", "since", "tries",
                                        "timeout", *CORE_KEYS["alerts"]) if k != "metadata"),
    ("alerts", *_SOURCE, "metadata", ANY),
    *(("notify", k) for k in ("kind", "webhook", "writes", "link", "quiet", "other_every_h")), ("notify", "rules", ROW),
    *(("cloud", k) for k in ("kind", "writes", "disk_gb", *CORE_KEYS["cloud"]) if k not in ("reruns", "parts")),
    ("cloud", "reruns", ROW), ("cloud", "parts", ROW),
    *(("spend", *_SOURCE, k) for k in ("kind", "url", "writes", "workspace", "subscription", "currency", "count",
                                       "max_requests_month", "query", "leave_out", "repos", "table", "streak")),
    *(("spend", *_SOURCE, k, ANY) for k in ("budgets", "tokens", "databases", "runners", "services", "parts"))))
_CLOUD_NAMES = "a cloud's own name for it, one or a list of them, the first that has room used"
FILES_ONLY = {
    (CONNECTIONS, "git.deploy_workflows.*.[].inputs"): "a deploy workflow's inputs: a table inside the workflow's row",
    (CONNECTIONS, "alerts.[].probes"): "the addresses an uptime probe checks, each an address or an address and its "
                                       "answer: a list of two shapes",
    (CONNECTIONS, "alerts.[].control"): "the address a probe reads to know your network is up, an address or an "
                                        "address and its answer",
    (CONNECTIONS, "cloud.reruns.[].times"): "how often a check runs again, a number or `every`",
    **{(CONNECTIONS, f"cloud.{k}"): _CLOUD_NAMES for k in ("type", "location", "subnet", "security_group", "firewall",
                                                           "network", "subscription", "resource_group", "size")},
    (CONNECTIONS, "cloud.image"): "the image a box starts from: a name, a list of names or a selector",
    (CONNECTIONS, "cloud.region"): "the cloud's region, a name or a number",
    (CONNECTIONS, "cloud.address"): "how Mandately reaches a box, a name or a number",
}


def own_keys(section: str, kind: str) -> list[str]:
    """The keys a connection of `kind` takes in its section, in its adapter's order (its `SETTINGS`), after `kind`; the
    keys the schema names only (a GitHub `identities` is no rules key yet)."""
    import importlib
    from mandately.core import schema as core_schema
    try:
        took = getattr(importlib.import_module(f"mandately.adapters.{kind}"), "SETTINGS", None) or ()
    except ModuleNotFoundError:
        took = ()
    where = [section, ROW] if section in LISTED else [section]
    return ["kind", *(k for k in took if k not in CORE_KEYS.get(section, ())
                      and core_schema.at_path(CONNECTIONS, [*where, k]) is not None)]


def _shape(at: list[str], key: str, cfg: dict) -> dict:
    """How the panel draws one key of an entry at `at`: one setting (`one`), each entry of a map (`map`, with the
    entries the file holds and the button that adds one), each row of a list (`rows`, with the row after its last, which
    Add a row is), or the board's writes, one switch each (`writes`)."""
    from mandately.core import schema as core_schema
    node = core_schema.at_path(CONNECTIONS, [*at, key]) or {}
    key_at, given = [*at, key], cfg.get(key) if isinstance(cfg, dict) else None
    title = str(node.get("title") or key)
    if at == ["board"] and key == "writes":
        return {"writes": key_at, "each": [[*key_at, w] for w in WRITES], "title": title}
    if node.get("x-map") or isinstance(node.get("additionalProperties"), dict):
        return {"map": key_at, "entries": [[*key_at, str(n)] for n in (given if isinstance(given, dict) else {})],
                "add": ADDS.get(key, "Add one"), "title": title}
    if node.get("type") == "array" and (node.get("items") or {}).get("type") == "object":
        n = len(given) if isinstance(given, list) else 0
        return {"rows": key_at, "entries": [[*key_at, str(i)] for i in range(n)], "next": [*key_at, str(n)],
                "add": ADDS.get(key, "Add a row"), "list": isinstance(given, list), "title": title}
    return {"one": key_at, "set": key in (cfg or {})}


def entry_at(doc: dict, section: str, kind: str) -> tuple[list[str], dict] | None:
    """Where the file as written holds the connection `kind` of `section` ([section], or [section, n] in a list of
    sources) and its keys there; None where it holds another kind or none."""
    value = doc.get(section)
    if isinstance(value, list):
        return next((([section, str(i)], e) for i, e in enumerate(value) if isinstance(e, dict) and e.get("kind") == kind),
                    None)
    return ([section], value) if isinstance(value, dict) and value.get("kind") == kind else None


def panels(doc: dict) -> dict:
    """Each card's settings, by its key: for a connection the file holds, `at` (its entry's place) and each key the
    panel draws (`own`, then the core's under Advanced, `core`; `_shape`); for one it leaves out (UI28), `connect`: the
    place of its new entry, the keys it takes, the sources the list holds now (`rows`) and, where the section names one
    connection (a team chat, a cloud), the one it replaces and that one's own keys, which go with it (`drops`); the keys
    Mandately itself reads there stay (the notice rules stay when Slack replaces Google Chat)."""
    out = {}
    for key, (_, name, named, _) in CARDS.items():
        if named is None:
            continue
        section, kind = named
        found = entry_at(doc, section, kind)
        if found is not None:
            at, cfg = found
            out[key] = {"at": at, "own": [_shape(at, k, cfg) for k in own_keys(section, kind)],
                        "core": [_shape(at, k, cfg) for k in CORE_KEYS.get(section, ())]}
            continue
        value = doc.get(section)
        many = section in LISTED
        rows = value if isinstance(value, list) else [value] if isinstance(value, dict) else []
        now = value.get("kind") if isinstance(value, dict) and not many else None
        drops = [str(k) for k in value if k != "kind" and k not in CORE_KEYS.get(section, ())] if now else []
        out[key] = {"connect": {"at": [section, str(len(rows))] if many else [section], "kind": kind,
                                "keys": [k for k in own_keys(section, kind) if k != "kind"], "rows": page.plain(rows),
                                "list": isinstance(value, list), "replaces": _name_of(section, now), "drops": drops}}
    return out


def _name_of(section: str, kind: str | None) -> str | None:
    """A card's name by its section and kind: "Google Chat" for the team chat named googlechat."""
    return next((n for _, n, named, _ in CARDS.values() if named == (section, kind)), kind) if kind else None


def drawn(doc: dict) -> list[list[str]]:
    """Each key the panels draw as a setting: every `one`, each entry of a map, each row of a list and the row after its
    last, the board's writes as a whole and each write."""
    out: list[list[str]] = []
    for p in panels(doc).values():
        for s in [*p.get("own", ()), *p.get("core", ())]:
            if "one" in s:
                out.append(s["one"])
            elif "writes" in s:
                out += [s["writes"], *s["each"]]
            else:
                out += [*s["entries"], *([s["next"]] if "next" in s else [])]
    return out


def connect_where(admin, c: dict) -> dict:
    """The setting that connects a card the rules leave out (UI28): its new entry as one row of the keys its connection
    takes (`control`'s field for each), at its place, set nowhere yet; the screen's change puts it in the list of
    sources, or as the section (replacing the kind the section names now)."""
    from mandately.cli import admin as admin_cli
    from mandately.core import schema as core_schema
    w = admin.where(CONNECTIONS, list(c["at"]))
    columns = []
    for k in c["keys"]:
        node = core_schema.at_path(CONNECTIONS, [*c["at"], k])
        drawn_ = admin_cli.control(CONNECTIONS, [*c["at"], k], node)
        if drawn_ is not None and drawn_["kind"] not in ("row", "rows"):
            columns.append({"key": k, "title": str((node or {}).get("title") or k),
                            "help": str((node or {}).get("description") or ""), **drawn_})
    return {**w, "value": None, "counts": None, "own_default": None, "line": "not set",
            "layers": [{**x, "set": False, "value": None, "counts": False} for x in w["layers"]],
            "control": {"kind": "row", "columns": columns}}           # none: the kind alone (anthropic)


_EDITS: dict = {}


def edits(admin, folder: Path) -> dict:
    """What the panels change, read for the whole screen once while connections.yml says the same: each card's settings
    (`panels`), what `/api/where` (cli/admin.py `Admin.where`) answers for each key they draw, by `key_of`, and for
    each card the rules leave out the setting that connects it (`connect`); the credential names a secret's name is
    picked from (sensitive.yml `keys.names`, with the names each card reads, `SECRETS`); and the kinds of each section,
    the picks a kind's field offers."""
    text = page.text_of(folder, CONNECTIONS)
    if _EDITS.get("text") != (id(admin), text, page.text_of(folder, "sensitive.yml")):
        doc = page.yaml_of(text) or {}
        cards_ = panels(doc)
        settings = {key_of(k): admin.where(CONNECTIONS, list(k)) for k in drawn(doc)}
        connect = {key: connect_where(admin, p["connect"]) for key, p in cards_.items() if "connect" in p}
        kinds: dict[str, list[str]] = {}
        for _, _, named, _ in CARDS.values():
            if named:
                kinds.setdefault(named[0], []).append(named[1])
        sensitive = (page.yaml_of(page.text_of(folder, "sensitive.yml")) or {}).get("keys")
        names = (sensitive or {}).get("names") if isinstance(sensitive, dict) else None
        secrets = list(dict.fromkeys([*(str(n) for n in names or ()), *(n for v in SECRETS.values() for n in v)]))
        _EDITS.clear()
        _EDITS.update(text=(id(admin), text, page.text_of(folder, "sensitive.yml")),
                      out={"cards": cards_, "settings": settings, "connect": connect, "kinds": kinds,
                           "secrets": secrets})
    return _EDITS["out"]


def key_of(key) -> str:
    """A setting's place in `settings`, as the page names it: `JSON.stringify([file, ...key])`."""
    return json.dumps([CONNECTIONS, *key], separators=(",", ":"))


def lacking(folder: Path, paths: list[str] | None = None) -> str | None:
    """The page's own check of connections.yml (`page.Screen.checks`), run once every loader passed: a kind this
    version of Mandately does not connect to in its section (a board kind the adapters lack), and a GitHub repository's
    deploy workflows that name no repository of `repos` or break the rules the GitHub connection checks as it is made
    (adapters/github.py `_flows`); None where neither. The watch finds both only when it connects."""
    from mandately.adapters.github import _flows, _ship_workflows
    from mandately.adapters.http import NotConnected
    doc = page.yaml_of(page.text_of(folder, CONNECTIONS)) or {}
    kinds: dict[str, list[str]] = {}
    for _, _, named, _ in CARDS.values():
        if named:
            kinds.setdefault(named[0], []).append(named[1])
    for section, have in kinds.items():
        value = doc.get(section)
        for i, e in enumerate(value if isinstance(value, list) else [value] if isinstance(value, dict) else []):
            kind = e.get("kind") if isinstance(e, dict) else None
            if isinstance(kind, str) and kind not in have:
                at = f"{section}[{i}]" if isinstance(value, list) else section
                these = f"{', '.join(have[:-1])} or {have[-1]}" if len(have) > 1 else have[0]
                return (f"{CONNECTIONS}: `{at}.kind` is {kind}, which this version of Mandately does not connect to as "
                        f"{SAID[section]}. It connects to {these}")
    git = doc.get("git")
    if isinstance(git, dict) and git.get("kind") == "github":
        try:
            flows = _flows(git["deploy_workflows"], [str(r) for r in git.get("repos") or ()]) \
                if git.get("deploy_workflows") is not None else {}
        except NotConnected as e:
            said = str(e).removeprefix("github: ").rstrip(".").replace("deploy_workflows", "git.deploy_workflows", 1)
            return f"{CONNECTIONS}: {said}"
        # `workflows` beside a `deploys` other than workflow, or `deploys: workflow` with none named: the GitHub
        # connection refuses both as it is made (adapters/github.py `_ship_workflows`); today's Library dropped
        # `workflows` with any other deploys (STK-4287's parity row of lib:connections)
        try:
            _ship_workflows(git.get("workflows"), str(git.get("deploys", "deployments")), flows)
        except NotConnected as e:
            said = str(e).removeprefix("github: ").rstrip(".")
            for key in ("workflows", "deploys"):
                said = said.replace(f"`{key}", f"`git.{key}")
            return f"{CONNECTIONS}: {said}"
    return None


SAID = {"board": "a board", "git": "a git provider", "alerts": "an alerts source", "spend": "a spend source",
        "notify": "a team chat", "cloud": "a cloud for test boxes"}


# --- Test: a connection built as the watch builds it --------------------------------------------------------------
def test(conns: dict, key: str, build=None) -> dict:
    """Build the connection `key` names as the watch does, through the watch's own constructors (local.connect and
    connect_*), so the core's keys of its section are taken out first: its settings load, and the variables it reads
    are found where Mandately runs. It reads nothing from the source itself; the watch's next pass does. Never returns
    a secret."""
    card = CARDS.get(key)
    if card is None or card[2] is None or card[2][0] == "board":
        raise ValueError("That connection has no Test here: the setup check proves it.")
    section, kind = card[2]
    cfg = _named(conns, section, kind)
    if cfg is None:
        return {"key": key, "state": "missing", "text": f"Your rules name no {card[1]} yet. Name it in "
                                                         "connections.yml by pull request, then test it."}
    build = build or local.build_adapter
    try:
        if section == "spend":                  # this entry only: another source's mistake is that source's Test
            local.spend_source(next(w for w, c in local.spend_entries(conns["spend"]) if c is cfg), cfg, build)
        else:
            {"alerts": local.connect_alerts, "cloud": local.connect_cloud, "notify": local.connect_notify,
             "git": lambda c, b: local.connect(c, build=b)}[section]({section: cfg}, build)
    except Exception as e:  # noqa: BLE001 - every adapter says what is missing in its own words
        why = str(e).strip().rstrip(".") or type(e).__name__
        return {"key": key, "state": "missing", "text": f"{why}."}
    return {"key": key, "state": "ok", "text": f"Its settings load, and Mandately finds what {card[1]} needs where it "
                                               "runs. The watch reads it on its next pass."}


# --- a GitHub token of Mandately's own: each permission it needs, tested -------------------------------------------
def own_token(conns: dict, environ, env_file: Path | None = None, transport=None) -> dict:
    """Test the GitHub token named GITHUB_TOKEN against each permission Mandately needs, on each repository your rules
    name: one row per permission, ok, missing or unread. The token of its own that waits to be used (`waiting`) when
    there is one (`waiting` true), else the one in use. Reads only; write access is proven by the first write. Never
    returns the token."""
    from mandately.adapters.github import API, GitHubForge
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    git = conns.get("git") or {}
    filed = local.read_env_file(env_file or local.env_file())
    own = waiting(environ, env_file)
    token = (own or environ.get("GITHUB_TOKEN") or filed.get("GITHUB_TOKEN") or "").strip()
    out = {"secret": "GITHUB_TOKEN", "found": bool(token), "waiting": bool(own), "login": None, "rows": []}
    if not token:
        out["text"] = (f"No GITHUB_TOKEN where Mandately runs. Put the token in {SECRET_HOME} on your server and run "
                       f"{FINISH} there, then test it.")
        return out
    if not git.get("repos"):
        out["text"] = "Your rules name no repositories to test it on. Name them in connections.yml, `git.repos`."
        return out
    try:
        forge = GitHubForge([str(r) for r in git["repos"]], api=str(git.get("api") or API), token=token,
                            transport=transport)
    except NotConnected as e:
        out["text"] = f"{str(e).rstrip('.')}."
        return out
    rows = {k: {"key": k, "name": n, "needs": w, "state": "ok", "text": ""} for k, n, w in PERMISSIONS}

    def fail(k: str, state: str, text: str) -> None:
        if rows[k]["state"] == "ok" or (rows[k]["state"] == "unread" and state == "missing"):
            rows[k].update(state=state, text=text)

    def read(k: str, repo: str, path: str) -> bool:
        try:
            forge.http.get(path)
            return True
        except HttpError as e:
            if e.status in (401, 403, 404):
                fail(k, "missing", f"the token may not read it in {repo} (HTTP {e.status})")
            else:
                fail(k, "unread", f"GitHub did not answer for {repo} (HTTP {e.status})")
        except TransportError as e:
            fail(k, "unread", f"GitHub did not answer for {repo} ({e})")
        return False

    for repo in forge.repos:
        try:
            access = forge.access(repo)
        except HttpError as e:
            text = "GitHub refused the token (HTTP 401)" if e.status == 401 else \
                f"the token may not read {repo} (HTTP {e.status})"
            for k in rows:
                fail(k, "missing" if e.status in (401, 403, 404) else "unread", text)
            continue
        except TransportError as e:
            for k in rows:
                fail(k, "unread", f"GitHub did not answer for {repo} ({e})")
            continue
        branch = access["branch"]
        read("contents", repo, f"/repos/{repo}/commits?per_page=1")
        read("pull_requests", repo, f"/repos/{repo}/pulls?per_page=1&state=all")
        if access["statuses"] is False:
            fail("statuses", "missing", f"the token may not post a commit status in {repo}")
        else:
            read("statuses", repo, f"/repos/{repo}/commits/{branch}/statuses?per_page=1")
        read("actions", repo, f"/repos/{repo}/actions/runs?per_page=1")
        try:
            if forge.required_checks(repo, branch) is None:
                fail("administration", "missing", f"the token may not read the branch protection of {repo}")
        except (HttpError, TransportError) as e:
            fail("administration", "unread", f"GitHub did not answer for {repo} ({e})")
    for k, r in rows.items():
        if r["state"] == "ok":
            r["text"] = "read works; write is proven by the first merge check" if r["needs"] != "Read" else "read works"
    try:
        me = forge.http.get("/user")
        out["login"] = me.get("login") if isinstance(me, dict) else None
    except (HttpError, TransportError):
        pass
    out["rows"] = list(rows.values())
    bad = [r for r in out["rows"] if r["state"] != "ok"]
    out["text"] = ("The token has every permission Mandately reads with." if not bad else
                   f"{len(bad)} of {len(PERMISSIONS)} permissions {'is' if len(bad) == 1 else 'are'} short or unread.")
    return out


def clean(tested: dict) -> bool:
    """Whether a token test read every permission."""
    return bool(tested.get("found") and tested.get("rows")) and all(r["state"] == "ok" for r in tested["rows"])


# --- the screen ------------------------------------------------------------------------------------------------------
def data(folder: Path, ledger, *, environ=None, links: dict | None = None, control_issue: str | None = None,
         can_run: bool = False, may_switch: str = "", may_protect: str = "", now: datetime | None = None,
         kept: dict | None = None) -> dict:
    """Everything Integrations shows: the setup check and the gallery, with the card a panel opens on first (`first`:
    the first to fix, else GitHub). `links` are the stack's addresses (signin.Team.links); `ledger` holds the setup
    check's readings, the last Use its own token and the marks the watch keeps (`facts`, or `kept` when given: a stored
    read's). `can_run`, `may_switch` and `may_protect` are the person's (`person`)."""
    environ = os.environ if environ is None else environ
    now = now or datetime.now(timezone.utc)
    try:
        conns, problem = local.load_connections(folder), None
    except CliError as e:
        conns, problem = {}, str(e)
    s = setup_check.setup(ready_cli.readings(ledger) if ledger is not None else [])
    try:
        jobs = core_schedule.jobs_watched(folder)
    except Exception:  # noqa: BLE001 - a schedule with a mistake: Overview names it; here the card says so
        jobs = None
    have = dict(links or {})
    hatchet = "the schedule has a mistake: mand schedule names it" if jobs is None else \
        f"{len(jobs)} {'job' if len(jobs) == 1 else 'jobs'} · the clock"
    f = kept if kept is not None else facts(ledger, now)
    out = {"at": now.isoformat(), "setup": s, "count": setup_check.count(s), "problem": problem, "facts": f,
           "control": control_issue,
           "control_how": "file" if (conns.get("board") or {}).get("control") else "tag",
           "source": github_source(environ), "secret_home": SECRET_HOME,
           "own": {"waiting": bool(waiting(environ)), "chosen": token_choice.chosen(ledger) if ledger is not None else None,
                   "finish": FINISH},
           "permissions": [{"key": k, "name": n, "needs": w} for k, n, w in PERMISSIONS],
           "links": {k: have[k] for k in ("board", "hatchet", "grafana") if have.get(k)}}
    out["cats"] = cards(conns, s, environ=environ, links={"hatchet": hatchet, "hatchet_url": have.get("hatchet")},
                        control_issue=control_issue, kept=f, keys=_keys(folder))
    every = [i for c in out["cats"] for i in c["items"]]
    out["first"] = next((i["key"] for i in every if i["status"] == FIX), "github")
    out["next_check"] = next_check(jobs, now)
    return person(out, can_run, may_switch, may_protect)


def person(out: dict, can_run: bool, may_switch: str, may_protect: str) -> dict:
    """The screen for one person: whether they may run the check, and why they may not choose Use its own token or
    Require it on main ("" when they may). Never stored: the stored read is everyone's."""
    out["can_run"] = can_run
    out["own"] = {**out["own"], "may": not may_switch, "why": may_switch}
    out["protect"] = {"may": not may_protect, "why": may_protect}
    return out


def said_on(v: dict, ledger, folder: Path, *, environ=None, links: dict | None = None,
            control_issue: str | None = None, now: datetime | None = None) -> dict:
    """The stored screen `v` with what the page's own acts wrote since it was read on top: the setup check (Run the
    check, Check again, Require it on main) and Use its own token, read from their marks alone; the watch's marks and
    the rows stay as stored (`facts`)."""
    return {**data(folder, ledger, environ=environ, links=links, control_issue=control_issue, now=now,
                   kept=v.get("facts")), "at": v["at"]}


def _keys(folder: Path):
    """The keys' registry (evidence.rotation: the team's keys.yml over the default pack's rows), or None when it has a
    mistake: `mand check` names it."""
    from mandately.core.policy import PolicyError
    from mandately.evidence import rotation
    try:
        return rotation.load(folder)
    except (PolicyError, OSError, ValueError):
        return None


def next_check(jobs, now: datetime, tz=None) -> str:
    """When the schedule proves Claude Code's sign-in again (STK-3115): its job that runs `mand ready --signin`, every
    hour in the default schedule, read in `tz` (the machine's by default, as cron reads it), and before every run that
    follows a failure (core.rerun), the job `rerun`'s."""
    from mandately.core import schedule
    if jobs is None:
        return "The schedule has a mistake, so the next check is not known: mand schedule names it."

    def runs(flag: str):
        return next((j for j in jobs if j.runnable and schedule.is_mand(j.run) and j.run.split()[1:2] == ["ready"]
                     and flag in j.run.split()), None)
    hourly, before = runs("--signin"), runs("--rerun")
    then = ", and before every run that follows a failure." if before else \
        ". A run that follows a failure waits for it."
    if hourly is None:
        return ("Checked before every run that follows a failure. " if before else "") + \
            "Your schedule has no job that runs mand ready --signin, so it is not checked on a clock."
    unit, n = schedule._cadence(hourly.every)
    step = {"seconds": timedelta(seconds=n), "minute": timedelta(minutes=1), "minutes": timedelta(minutes=n), "hour": timedelta(hours=1),
            "hours": timedelta(hours=n), "day": timedelta(days=1), "week": timedelta(weeks=1)}.get(unit)
    if step is None:
        return f"Next check on the first of the month{then}"
    return f"Next check in {_in(schedule.last_due(hourly, now + step, tz) - now)}{then}"


def _in(gap: timedelta) -> str:
    """A wait in words, rounded up to the minute: "40 min", "1 hour", "6 hours", "2 days"."""
    minutes = max(1, -(-int(gap.total_seconds()) // 60))
    if minutes < 60:
        return f"{minutes} min"
    hours = round(minutes / 60)
    if hours < 48:
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{round(hours / 24)} days"


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
OWNER_SWITCHES = "Only an owner in people.yml moves Mandately to a token of its own."
OWNER_PROTECTS = "Only an owner in people.yml makes main require the merge check."


def kept(pg, policy):
    """Settings > Integrations as the page keeps it (core.reads), with the control issue: everyone's, never a person's
    rights (`person`)."""
    links = pg.team.links if pg.team is not None else {}
    return "integrations", lambda snap, now: data(pg.folder, snap, links=links, control_issue=pg.control(snap), now=now)


def api_integrations(call) -> dict:
    """GET /api/integrations: every connection with its status, and the setup check (`data`), as stored, with the setup
    check and Use its own token read on top (`said_on`), for the signed-in person (`person`)."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Integrations reads your setup check, on your stack's page, where you sign in with Multica. "
                           "Here, mand admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    owner = call.who(policy) in policy.owner
    mine = kept(pg, policy)
    with pg.opened() as led:
        ci = pg.control(led)
        out, at = call.screen(led, mine, page.read_with(policy, ci),
                              said=lambda v, led_, _: said_on(v, led_, pg.folder, links=pg.team.links, control_issue=ci))
    out = person(out, not call.person.read_only, "" if owner else OWNER_SWITCHES, "" if owner else OWNER_PROTECTS)
    return {**out, "as_of": at, "reading": pg.keeper.reading(mine[0]), "edits": edits(pg.admin, pg.folder)}


def api_ready(call, body: dict) -> dict:
    """POST /api/ready: run the setup check here, on the stack, and keep it on the ledger as the stack's last, with who
    ran it; then Integrations as it reads now. It holds the watch's lock, so it never fetches the rules while a pass
    does, and one check runs at a time: a second waits and is answered by the first."""
    import threading
    pg = call.page
    if pg.team is None:
        raise page.Refused("The setup check runs on your stack's page, or as mand ready in a terminal.",
                           HTTPStatus.FORBIDDEN)
    call.read_only()
    asked = datetime.now(timezone.utc)
    with pg.kept.setdefault("integrations.checking", threading.Lock()):
        with pg.opened() as led:
            last = next((r for r in ready_cli.readings(led) if r["where"] == STACK), None)
        if last is None or datetime.fromisoformat(last["at"]) < asked:
            _, _, lock = pg.git() if pg.git else (None, None, None)
            with lock or threading.Lock():
                pieces = pg.ready()
            with pg.opened() as led:
                ready_cli.record(led, pieces, STACK, datetime.now(timezone.utc), call.person.id)
    from mandately.cli import settings as settings_cli
    if body.get("screen") == settings_cli.KEY:          # Settings > Setup check: its read after the run
        now = datetime.now(timezone.utc)
        with pg.opened() as led:
            out = settings_cli.after_run(pg, led)
        return {**out, "can_run": True, "as_of": now.isoformat(), "reading": False}
    return api_integrations(call)


def api_test(call, body: dict) -> dict:
    """POST /api/integrations/test {key}: build the connection as the watch does (`test`)."""
    if call.team is None:
        raise page.Refused("A connection is tested on your stack's page.", HTTPStatus.FORBIDDEN)
    key = body.get("key")
    if not isinstance(key, str):
        raise page.Refused("Send the connection.")
    try:
        return test(local.load_connections(call.page.folder), key)
    except (ValueError, CliError) as e:
        raise page.Refused(str(e)) from e


def api_token(call, body: dict) -> dict:
    """POST /api/integrations/token: each permission of the GitHub token named GITHUB_TOKEN, read with it
    (`own_token`). Never its value."""
    if call.team is None:
        raise page.Refused("A token is tested on your stack's page.", HTTPStatus.FORBIDDEN)
    try:
        conns = local.load_connections(call.page.folder)
    except CliError as e:
        raise page.Refused(str(e)) from e
    return own_token(conns, os.environ)


def api_own(call, body: dict) -> dict:
    """POST /api/integrations/own: an owner's Use its own token, kept on the ledger as them (`choose`), once the token
    of Mandately's own that waits on the stack tests clean here again. Nothing moves here: the next mand up on the
    server replaces the stack's GITHUB_TOKEN with it. Then Integrations as it reads now."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Mandately's token is switched on your stack's page.", HTTPStatus.FORBIDDEN)
    policy, actor = pg.team.rules(), call.actor
    if policy.person(actor) not in policy.owner:
        raise page.Refused(OWNER_SWITCHES, HTTPStatus.FORBIDDEN)
    try:
        conns = local.load_connections(pg.folder)
    except CliError as e:
        raise page.Refused(str(e)) from e
    tested = own_token(conns, os.environ)
    if not tested["waiting"]:
        raise page.Refused(f"No token of Mandately's own waits on your stack. Put it in {SECRET_HOME} on your server "
                           f"as GITHUB_TOKEN and run {FINISH} there, then test it. Nothing was recorded.",
                           HTTPStatus.CONFLICT)
    if not clean(tested):
        raise page.Refused(f"The token did not test clean: {tested['text']} Nothing was recorded.",
                           HTTPStatus.CONFLICT)
    with pg.opened() as led:
        token_choice.choose(led, actor, call.person.name, tested.get("login"), datetime.now(timezone.utc))
    return api_integrations(call)


def api_protect(call, body: dict) -> dict:
    """POST /api/integrations/protect: an owner's Require it on main. For each repository of the watch's git connection
    that does not require the merge check, its own ruleset requiring it (adapters/github.py `protect`); nothing else in
    main's protection changes. It holds the watch's lock, and needs the rules on: the check is posted only then. Then
    Integrations as it reads now."""
    import threading
    from mandately.adapters import base as adapters_base
    from mandately.adapters.base import WritesOff
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    pg = call.page
    if pg.team is None:
        raise page.Refused("Main is protected from your stack's page.", HTTPStatus.FORBIDDEN)
    policy = pg.team.rules()
    if call.who(policy) not in policy.owner:
        raise page.Refused(OWNER_PROTECTS, HTTPStatus.FORBIDDEN)
    forge, _, lock = pg.git() if pg.git else (None, None, threading.Lock())
    if forge is None:
        raise page.Refused("The watch has not reached GitHub yet, so nothing was changed. Try again after its next "
                           "pass.", HTTPStatus.SERVICE_UNAVAILABLE)
    done: list[str] = []
    with lock:
        for repo in forge.repos:
            try:
                if forge.protect(repo)["made"]:
                    done.append(repo)
            except WritesOff as e:
                raise page.Refused(f"Your rules are not on yet, so the merge check is not posted and requiring it "
                                   f"would block every merge. {e}. Nothing was changed.", HTTPStatus.CONFLICT) from e
            except (PermissionError, adapters_base.Refused) as e:
                raise page.Refused(f"{e} " + (f"Changed so far: {', '.join(done)}." if done
                                              else "Nothing was changed."), HTTPStatus.CONFLICT) from e
            except (HttpError, TransportError, NotConnected) as e:
                raise page.Refused(f"GitHub did not take it: {e}", HTTPStatus.BAD_GATEWAY) from e
    return api_integrations(call)


def counted(call, ledger) -> dict:
    """The word beside Integrations in the menu (/api/counts, cli/page.py `Screen.counted`): the setup check alone, as
    the screen says it (`count`, `setup`), never the cards or the watch's marks (STK-4782)."""
    page.count_on(call, ledger)
    return {"area:integrations": setup_check.count(setup_check.setup(ready_cli.readings(ledger))) or None}


SCREEN = page.Screen("integrations", counted=counted, paths={"area:integrations": "/settings/integrations",
                                                         "area:integrations:<key>": "/settings/integrations/<key>"},
                     views=("area:integrations",), get={"/api/integrations": api_integrations},
                     post={"/api/ready": api_ready, "/api/integrations/test": api_test,
                           "/api/integrations/token": api_token, "/api/integrations/own": api_own,
                           "/api/integrations/protect": api_protect},
                     kept=(page.Kept(kept, "/api/integrations", control=True),),
                     fields=FIELDS, files_only=FILES_ONLY, checks={CONNECTIONS: lacking})
