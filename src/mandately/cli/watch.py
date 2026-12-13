# SPDX-License-Identifier: BUSL-1.1
"""`mand watch`: each new event recorded with what the rules say about it, pass after pass at schedule.yml's cadence,
changing nothing until the rules turn writes on; with `--page-reads`, the page told after each pass that moved the
ledger. `mand page`: the stack's page (STK-3068), in a process of its own apart from the watch (STK-4709), so a fault
in the page never slows a pass, and a restart of the page never waits for one. The two share the ledger, where a
person's word given on the page waits for the next pass, read_store, where the watch says its pass moved the ledger and
the page hears it (core.reads `Keeper.passed`, `Keeper.follow`), reading no screen in the pass (STK-4782): each page
then asks again for the screen it shows, which the page reads, and the pass's lock in the state folder (`_PassLock`), which a Propose and a Try again
now on the page take, so neither writes beside a pass. Between passes the watch waits for its cadence, or for word of a
change (core.push, STK-4776): the board's stream, where the board offers one, or a word given on the page, told through
a pipe in the state folder; either starts a pass within seconds, on the rules as last fetched: only a pass the cadence
started fetches them, so a signal's pass waits on no round trip to origin."""
from __future__ import annotations

import contextlib
import os
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from mandately.adapters.base import offers
from mandately.adapters.http import NotConnected
from mandately.cli import admin as admin_cli, agents as agents_cli, local
from mandately.cli import inbox as inbox_cli
from mandately.cli.common import _Pace, _err, _ledger, _out, _root, _rules, _when
from mandately.cli.local import CliError
from mandately.cli.watch_lines import _doing, _done, _not_done, _what, said
from mandately.core import push
from mandately.core import schedule as core_schedule


def _lands(state: Path):
    """The zones' clones MANDATELY_ZONE_CLONES names (runner.clones), read into the Lander's own repositories under the
    state folder's `git`, which the backup leaves out; None when it names none."""
    from mandately.runner import clones
    try:
        folders = clones.folders(os.environ.get(clones.SETTING))
    except ValueError as e:
        raise CliError(f"{e}. Fix it in {local.env_file()}, then start the watch again: on the stack's server, run "
                       "mand up, which carries it into the watch's connections.env.") from e
    if not folders:
        return None
    _out(f"Landing the work the Reviewer passes from the agents' clones in {', '.join(map(str, folders))}.")
    return clones.Clones(folders, state / "git" / "lands")


class _People:
    """Each person's own board, from the token files MANDATELY_INBOX_TOKENS names (core.inboxes, STK-3042 B35): a file
    holds one person's Multica token, which goes to the watch's board server and nowhere else, never printed. Its person
    is the account the board says the token belongs to, never the file's name; an agent's account, or one people.yml
    gives no right, keeps nothing. A file that could not be read, or a token the board refused, is tried again on each
    pass, and said once until it works."""

    def __init__(self) -> None:
        from mandately.core import inboxes
        try:
            self.files = inboxes.files(os.environ.get(inboxes.SETTING))
        except ValueError as e:
            raise CliError(f"{e}. Fix it in {local.env_file()}, then start the watch again: on the stack's server, "
                           "run mand up, which carries it into the watch's connections.env.") from e
        self.board = None
        self.found: dict[Path, tuple[str, object]] = {}    # file -> (its account's id on the board, the board as it)
        self.said: dict[Path, str] = {}
        if self.files:
            _out(f"Keeping the board Inbox of each person whose token is in {', '.join(map(str, self.files))}.")

    def of(self, board, policy) -> dict[str, object]:
        """{person: the board as their own token reads and writes it}, for this pass on the watch's `board`."""
        from mandately.core import inboxes
        if board is not self.board:                 # a new connection: each token is read again on it
            self.board, self.found = board, {}
        if not self.files or not offers(board, "inbox"):
            return {}
        out = {}
        for f in self.files:
            if f not in self.found:
                try:
                    token = f.read_text().strip()
                    if not token:
                        raise ValueError("the file is empty")
                    own = board.with_token(token)
                    self.found[f] = (own.account.id, own)
                except Exception as e:  # noqa: BLE001 - one person's token never stops the watch; named, never shown
                    self._say(f, f"{inboxes.SETTING} names {f}, whose token could not be used ({type(e).__name__}: "
                                 f"{e}), so that person's board Inbox is not kept. The watch tries it again on each "
                                 "pass.")
                    continue
            account, own = self.found[f]
            who = policy.person(account)
            if policy.is_agent(account) or not inboxes.has_right(policy, who):
                self._say(f, f"The token in {f} is {account}'s, who is no person people.yml gives a right, so the "
                             "watch keeps no Inbox with it.")
                continue
            self.said.pop(f, None)
            out[who] = own
        return out

    def _say(self, f: Path, line: str) -> None:
        if self.said.get(f) != line:
            _err(line)
            self.said[f] = line


def cmd_watch(args) -> int:
    held: dict = {}                                  # what closes the board's stream and the page's pipe (core.push)
    try:
        return _watch(args, held)
    finally:
        for close in held.values():
            close()


def _watch(args, held: dict) -> int:
    from mandately.core import control, inboxes, passes, reads, seats, watch

    root = _root(args)
    ledger, state = _ledger(args, root, copy=_out)
    start = _when(args.since) if args.since else None
    version, conns_text, board, forge, alerts = None, None, None, None, []
    cloud, box_cfg, spenders = None, None, []
    sources, left_said = None, {}                    # the sources beyond the board and git, and what was said left out
    first = True
    fetch_failing = [False]
    woken, polled = False, None                      # word of a change started this pass; when the cadence's last did
    lock = _PassLock(state)                         # a Propose or a Try again now on the page waits for the pass's end
    # the page apart from the watch, told the pass moved the ledger; when the board's agents were last kept for it
    moved, board_kept = _Moved() if args.page_reads else None, float("-inf")
    if not args.once:                                # the stack's healthcheck counts from it until the first pass
        state.mkdir(parents=True, exist_ok=True)
        (state / local.WATCH_STARTED).write_text(f"{datetime.now(timezone.utc).isoformat()}\n")
    chats, notice = [], None                         # the team chat connections.yml's `notify` names, and its rules
    lands = _lands(state)                            # the zones' clones, whose reviewed work the pass lands (B23)
    people = _People()                               # each person's own board token, for their Inbox (B35)
    seat_keys = seats.files(os.environ.get(seats.SETTING))   # the files of the seats' keys a lend moves agents with (B38)
    pace = _Pace("watch", keep=not args.once, kept=state / local.WATCH_EVERY)  # schedule.yml's, each pass (STK-3309)
    shared = None                                    # the pass's one read of the ledger, kept from pass to pass
    wake = push.Wake() if not args.once else None   # what ends the wait between passes: the cadence, or word of a change
    stop = _Stop(wake) if not args.once else None   # SIGTERM: the pass in hand ends first (STK-3350)
    _words(state, wake, held)                        # a word given on the page wakes the watch
    jobs = ()                                        # schedule.yml's jobs and `limits`, as the last rules read say

    def fetch_state(msg: str | None) -> None:        # say it when fetching starts failing and when it recovers
        if msg and not fetch_failing[0]:
            _err(msg)
        elif not msg and fetch_failing[0]:
            _out("Fetching origin works again. The rules are current.")
        fetch_failing[0] = bool(msg)
    while True:
        now = datetime.now(timezone.utc)
        began = time.monotonic()                         # the next pass starts one cadence after the cadence's last
        if not woken:                                    # the cadence's pass fetches the rules; one a change started
            polled = began                               # reads them as last fetched, with no round trip to origin
        try:
            if getattr(ledger.db, "closed", False):     # a Postgres ledger whose server went away: open it again
                ledger, _ = _ledger(args, root)
            policy, rules = _rules(args, root, fetch=not woken, warn=fetch_state)
            pace.read(rules)
            jobs = core_schedule.jobs_watched(rules) or ()
            if shared is None or shared.live is not ledger:
                shared = reads.Shared(ledger)
            text = (rules / local.CONNECTIONS).read_text() if (rules / local.CONNECTIONS).is_file() else ""
            if text != conns_text:
                conns = local.load_connections(rules)
                board, forge = local.connect(conns, local.git_access(root, state), watch=True)
                _stream(board, wake, held)              # the board's stream, on the new connection
                sources = local.Sources(conns)          # each on its own: one that cannot connect is left out
                conns_text, left_said = text, {}
                _out(f"Watching {_what(conns)}. Recording, {_doing(conns)}. The ledger is {local.ledger_name(state)}.")
            elif sources is not None and sources.left:
                sources.connect()                       # what was left out, again
            for where, why in sources.left.items():
                if left_said.get(where) != why:
                    _err(f"{now:%H:%M} The watch runs without `{where}`: {why} The rest runs, and each pass tries "
                         "it again.")
            for where in left_said.keys() - sources.left.keys():
                _out(f"{now:%H:%M} `{where}` is connected again.")
            left_said = dict(sources.left)
            passes.keep_unconnected(ledger, sources.left, now)
            chats, notice, alerts = sources.chats, sources.notice, sources.alerts
            cloud, box_cfg, spenders = sources.cloud, sources.box_cfg, sources.spend
            if policy.version != version:
                where = "the files in .mandately/ (not merged)" if args.unmerged else "main"
                _out(f"{'Rules' if version is None else 'Your rules changed. Now'} from {where}, "
                     f"version {policy.version[:8]}.")
                version = policy.version
            names = [n for n, s in (("board", board), ("git", forge)) if s]
            fresh = all(ledger.cursor(f"watch:{n}") is None for n in names)
            if fresh and start is None:
                start = now
                _out("No baseline yet, so watching starts now. Run mand baseline to measure what came before.")
            rules_repo = None if args.unmerged else local.github_repo(root)
            ctl = control.resolve((conns.get("board") or {}).get("control"), ledger, board)
            keep = inboxes.Keep(people.of(board, policy),
                                lambda p, policy=policy, ledger=shared, ctl=ctl, now=now:
                                inbox_cli.shown(policy, ledger, person=p, control_issue=ctl, now=now))
            with lock:
                res = watch.run_once(policy, shared, board, forge, start=start, now=now, alerts=alerts,
                                     roles=local.roles(root, args.unmerged), cloud=cloud,
                                     box_settings=box_cfg,
                                     chats=chats, notice=notice, jobs=jobs,
                                     rules_repo=rules_repo,
                                     control_issue=ctl,
                                     keys=local.load_keys(rules, policy), writes=local.board_writes(conns),
                                     spending=spenders, lands=lands, inbox=keep, adopt=local.board_adopt(conns),
                                     cadence=pace.every or None, began=began, seat_keys=seat_keys,
                                     pushed=wake if "stream" in held else None)
            _out(f"{now:%H:%M} {said(res)}" + _done(res) + "".join(f" {line}" for line in (*res.levers, *res.shift)))
            for line in _not_done(res):
                _err(f"{now:%H:%M} {line}")
            if moved is not None:                        # the board's agents for the page, then the word it moved
                board_kept = agents_cli.keep_board(board, ledger, board_kept, lambda e: _err(f"{now:%H:%M} {e}"))
                moved.passed(ledger, policy.version)     # the page asks again for what it shows: no screen read here
            reads.prune(ledger)                          # the read side's change feed, read up to here
            b = res.boxes
            if b and (b.passed or b.failed or b.created or b.started or b.deleted or b.setup or b.errors):
                _out(f"{now:%H:%M} test boxes: {b.passed} passed, {b.failed} failed, {len(b.setup)} could not run, "
                     f"{b.started} checks started, {len(b.running)} running, {b.created} boxes started, "
                     f"{b.deleted} deleted." + "".join(f"\n  {x}" for x in b.setup + b.errors))
        except (CliError, NotConnected) as e:
            if first or args.once:
                raise CliError(str(e)) from e
            _err(f"{now:%H:%M} {e} The next pass tries again.")
            _pass_failed(ledger, now, str(e), e, jobs)
        except Exception as e:  # noqa: BLE001 - a network or source error must not stop a week-long watch
            lacks = _lacks(e, forge)
            if args.once:
                raise CliError(f"The pass failed: {lacks or e}") from e
            _err(f"{now:%H:%M} " + (f"The pass failed: {lacks} The next pass tries again." if lacks else
                                    f"The pass failed ({e}). The next pass tries again."))
            _pass_failed(ledger, now, lacks or str(e), e, jobs)
        else:
            _pass_failed(ledger, now, None, None, jobs)
        first = False
        if args.once:
            return 0
        reads.settle()                                   # the read kept for the next pass, out of its collections
        try:
            left = pace.left(time.monotonic() - began)     # said when this pass alone ran past the cadence
            left = min(left, pace.every - (time.monotonic() - polled))     # a pass a change started keeps its time
            woken = stop.sleep(left)
            if woken is not None:
                continue
            _out("Stopped between passes. Everything recorded so far stays on the ledger.")
        except KeyboardInterrupt:
            _out("\nStopped. Everything recorded so far stays on the ledger.")
        stop.close()
        return 0


def _stream(board, wake, held: dict) -> None:
    """The board's stream (adapters/base.py `Stream`, core.push) on a new board connection, in `held` as `stream`,
    the one before closed; none for a board without one or a single pass."""
    held.pop("stream", lambda: None)()
    if wake is None or not offers(board, "stream"):
        return

    def down(why: str | None) -> None:
        if not wake.down(why):
            return
        if why is None:
            _out(f"{datetime.now(timezone.utc):%H:%M} The board's stream is open: a change on the board starts a pass "
                 "within seconds.")
        else:
            _err(f"{datetime.now(timezone.utc):%H:%M} The board's stream is down ({why}). The watch reads the board at "
                 "its cadence meanwhile, and opens the stream again.")
    held["stream"] = board.stream(wake.heard, down)


def _words(state: Path, wake, held: dict) -> None:
    """The pipe a word given on the page is told through (core.push `Words`), in `held` as `words`; none for a single
    pass, or where the state folder cannot hold a pipe: there a word waits for the next pass, as before."""
    if wake is None:
        return
    try:
        held["words"] = push.Words(state, wake).close
    except OSError as e:
        _err(f"A word given on the page waits for the watch's next pass: the state folder holds no pipe to tell it "
             f"through ({e.strerror or e}).")


def _lacks(e: BaseException, forge) -> str | None:
    """A pass GitHub refused for a permission the git connection declares (adapters/github.py `refused`, NEEDS): the
    permission and where to add it, for the App or the token the watch reads with; None for any other failure
    (STK-5447: a token without Deployments failed every pass on the raw GraphQL error)."""
    from mandately.adapters import github, needs
    try:
        call = github.refused(e)
        got = needs.refusal("github", call) if call else None
    except Exception:  # noqa: BLE001 - naming it never stops the watch: the raw error is said instead
        return None
    if got is None:
        return None
    app = forge is not None and forge.app is not None
    return (f"{'the GitHub App' if app else 'the GitHub token'} lacks {needs.label(*got)}, so GitHub refused {call}. "
            + needs.fix(dict([got]), app))


def _pass_failed(ledger, now: datetime, why: str | None, err: BaseException | None, jobs) -> None:
    """Keep that a pass failed whole (`why`, and where `err` raised), or that one ended (None), for the notice failed
    passes within schedule.yml `limits.watch_failing` make (core.passes, core.notify `watch.failing`). The ledger may be
    what failed: then nothing is kept, and the watch's silence is told from outside it."""
    from mandately.core import passes
    from mandately.core.schedule import limits_of
    try:
        if why is None:
            passes.passed(ledger, now, limits_of(jobs))
        else:
            passes.failed(ledger, now, why, passes.trace(err) if err is not None else "", limits_of(jobs))
    except Exception:  # noqa: BLE001 - never the reason a week-long watch stops
        pass


class _Stop:
    """SIGTERM, as docker compose stops or recreates the stack's watch (STK-3350): the pass in hand ends first, so a
    recreate never cuts a land or a merge in half, and between passes the watch stops at once. compose.yml's
    `stop_grace_period` gives a pass at most 15 minutes, which covers a pass while the watch's cadence is 5 minutes or
    less (the healthcheck's three intervals); a slower watch can have a longer pass that a stop or a recreate cuts off.
    As the container's first process, the watch ignored a SIGTERM without a handler, so docker killed it 10 seconds
    later, wherever its pass was. The wait is `wake`'s (core.push), which a SIGTERM ends as a change does."""

    def __init__(self, wake):
        self.asked, self.wake, self.before = False, wake, None
        try:
            self.before = signal.signal(signal.SIGTERM, self._term)
        except ValueError:                          # not the main thread: nothing sends it one
            pass

    def close(self) -> None:
        if self.before is not None:
            signal.signal(signal.SIGTERM, self.before)

    def _term(self, *_) -> None:
        self.asked = True
        self.wake.poke()

    def sleep(self, seconds: float) -> bool | None:
        """Wait for the next pass, its cadence's end or word of a change: True when word of a change ended the wait,
        False when the cadence did, None when SIGTERM came, during the pass before or now."""
        if self.asked:
            return None
        woken = seconds > 0 and self.wake.wait(seconds)   # a pass longer than the cadence: the next starts at once
        return None if self.asked else woken


class _PassLock:
    """The lock around the watch's pass, which a Propose and a Try again now on the page take too (STK-3074,
    STK-3112), across processes: a file lock on PASS_LOCK in the state folder the watch and the page share, so a write
    on the page waits for the pass's end, never runs beside it. A process that ends lets it go with its file."""

    def __init__(self, state: Path):
        self.path, self.inner, self.fd = state / PASS_LOCK, threading.Lock(), None

    def __enter__(self):
        import fcntl
        self.inner.acquire()                        # one thread of this process at a time holds the file's lock
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(self.fd, fcntl.LOCK_EX)
        except BaseException:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            self.inner.release()
            raise
        return self

    def __exit__(self, *_) -> None:
        import fcntl
        fd, self.fd = self.fd, None
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
            self.inner.release()


PASS_LOCK = "pass.lock"         # in the state folder: held by the watch's pass and by the page's writes


class _Moved:
    """The watch says after each pass that moved the ledger that it did (`--page-reads`, STK-4782), in read_store, where
    the page apart from it hears it (core.reads `Keeper.passed`, `Keeper.follow`): it reads no screen. Said once when it
    fails, and tried again after the next pass; the page then serves each screen as stored until it is asked again."""

    def __init__(self):
        from mandately.core import reads
        self.keeper = reads.Keeper()
        self._not_said = _once("The page was not told that the pass moved the ledger ({why}). Each screen shows what it "
                               "last read, with its time, and is read again when it is next opened.")

    def passed(self, ledger, rules: str) -> None:
        try:
            self.keeper.passed(ledger, rules)
            self._not_said(None)
        except Exception as e:  # noqa: BLE001 - the page serves each screen as stored, and reads it when it is opened
            self._not_said(str(e) or type(e).__name__)


def _once(line: str):
    """`say(why)`: `line` with `why`, on stderr with the time, said once until another why comes; None ends one."""
    last = [None]

    def say(why: str | None) -> None:
        if why is not None and why != last[0]:
            _err(f"{datetime.now(timezone.utc):%H:%M} " + line.format(why=why))
        last[0] = why
    return say


class _Conns:
    """The page's own git and board connections (`mand page`), from its copy of the rules' connections.yml and made
    again when that changes: what a Propose and a Try again now write through, under the pass's lock. None while they
    cannot be made, said once."""

    def __init__(self, root: Path, state: Path, folder: Path, lock: _PassLock):
        self.root, self.state, self.folder, self.lock = root, state, folder, lock
        self.text, self.said, self.made = None, None, threading.Lock()
        self.forge, self.board, self.writes, self.repo = None, None, None, None

    def _now(self) -> None:
        with self.made:
            f = self.folder / local.CONNECTIONS
            text = f.read_text() if f.is_file() else None
            if text is None or text == self.text:
                return
            try:
                conns = local.load_connections(self.folder)
                self.board, self.forge = local.connect(conns, local.git_access(self.root, self.state), watch=True)
                self.writes, self.repo, self.text = local.board_writes(conns), local.github_repo(self.root), text
                self.said = None
            except Exception as e:  # noqa: BLE001 - a connection that cannot be made never fails the page's request
                if str(e) != self.said:
                    _err(f"The page has no git or board connection: {e} A Propose and a Try again now wait for it.")
                    self.said = str(e)

    def git(self):
        self._now()
        return self.forge, self.repo, self.lock

    def board_conn(self):
        self._now()
        return self.board, self.writes, self.lock


AGAIN = 30.0                    # seconds before `mand page` tries again to start
WAITING_PAGE = "waiting-page"   # in the state folder while `mand page` cannot start: deploy/compose.yml's healthcheck


def cmd_page(args) -> int:
    """`mand page HOST:PORT`: the stack's page alone, apart from the watch (the stack's `page` service, STK-4709),
    over the watch's clone of the rules and its state folder. Until it can start (the rules not merged on main yet, a
    board that is no Multica), it says why once and tries again every AGAIN seconds. It stops at once on SIGTERM: it
    holds no pass."""
    root = _root(args)
    state = local.state_dir(root, args.state)
    lock = _PassLock(state)
    conns = _Conns(root, state, state / "ui-rules", lock)
    srv, said = None, None
    while srv is None:
        try:
            srv = admin_cli.serve_team(root, state / "ui-rules", args.address, dict(os.environ), announce=_out,
                                       ledger=lambda: local.open_ledger(state), git=conns.git, state=state,
                                       board=conns.board_conn)
        except (CliError, NotConnected, OSError) as e:
            why = getattr(e, "strerror", None) or str(e)
            if why != said:
                _err(f"The page could not start at {args.address}: {why} It tries again every {int(AGAIN)} seconds.")
                said = why
            with contextlib.suppress(OSError):
                state.mkdir(parents=True, exist_ok=True)
                (state / WAITING_PAGE).touch()
            time.sleep(AGAIN)
    (state / WAITING_PAGE).unlink(missing_ok=True)
    srv.keeper.failed = _once("A screen the page queued was not read again ({why}). It shows what it last read, with "
                              "its time, and is read again when it is next opened.")
    heard = _once("The page cannot hear that the watch's pass moved the ledger ({why}). Each screen shows what it last "
                  "read, with its time; the page tries again every second.")
    threading.Thread(target=_follow, args=(srv.keeper, lambda: local.open_ledger(state), heard),
                     name="mand-follow", daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        _out("\nStopped.")
    finally:
        srv.server_close()
    return 0


def _follow(keeper, opened, failed) -> None:
    """Tell the page's streams each time the watch said its pass moved the ledger (core.reads `Keeper.follow`), every
    POLL seconds, on one ledger connection of its own, opened again after a failure. First the page's snapshot is read
    whole (`Keeper.advance`), as it starts, so the first person after a restart does not wait for it (STK-5468: 5.4 s on
    a working team's ledger of 38,500 rows)."""
    from mandately.core import reads
    led = None
    while True:
        try:
            led = led or opened()
            if keeper.snap is None:
                keeper.advance(led)
            keeper.follow(led)
            failed(None)
        except Exception as e:  # noqa: BLE001 - the page serves each screen as stored meanwhile
            failed(str(e) or type(e).__name__)
            with contextlib.suppress(Exception):     # its own close, else its database's; none, nothing to close
                (getattr(led, "close", None) or led.db.close)()
            led = None
        time.sleep(reads.POLL)


COMMANDS = {"watch": cmd_watch, "page": cmd_page}
