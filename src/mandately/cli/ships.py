# SPDX-License-Identifier: BUSL-1.1
"""Work > Ships on the stack's page (STK-3712; UI31 in the operating company's docs/operating-company-runbook/11_ui_gaps.md,
the canvas's AppShips): each train from main to users, read from the ledger the watch writes, never counted here.

`data(...)` reads, over the snapshot (core.reads), what the Shipper keeps (core.shipper), as core.ship_reads decides it:

- trains: each train row (`TRAIN`, `mandately:train/<word>`), newest first: its state (lifecycle.yml `ship.states`:
  riding, stopped, failed, shipped), and for a stopped one the rule that stopped it (`stopped_by`: superseded, held,
  or shipped by another deploy), its requests and the changes it carried (the deploy's own `shipped.changes`, else
  the members' merges up to its word and pin, as `_carried` takes them), its own board issue per place where
  selection.yml's train tables file one (`issues`), and per place the steps the board draws: preflight (ship.yml
  `preflight`, `candidate`, the planes), the deploy (`deploy`) and the live check (`smoke`), each with its result, its
  time (the transition that set it) and the rule it reads, from the checks the Shipper keeps on the place (`_checked`:
  `failed` and a live check's `not live` fail a step, `owed` and `not read` leave it waiting), its repository, by
  which the train's pin is kept, and its deploy run's address (`run`, `runs`), which an opened train links to;
- failed: each train that failed while its ask stands (core.shipper `failed`, as Overview reads it), with the ask's own
  replies; one whose failure came before any deploy started is said as a failed preflight;
- departed: each train a pinned departure fixed that has no `ship` yet, so no train row (STK-4015), newest first: the
  departure's ask that waits for its release candidates' pass (core.shipper `ASKING`) or stands open (an ask row with
  `departure` and its `pin`), with when it departed (`when` `departed`; once its ask is posted and the ledger keeps no
  time of the departure, when it was asked, `asked`: never a time read out of its event id, STK-4026), its pin per
  repository, its changes at the pin, its requests, its board issues (selection.yml `train_file`), each place's release
  candidate (checking on its box and the time its result is read by, passed, or failed with what failed: core.shipper
  `_needed`, core.minter `verdict_for`) and its open asks, each with the issue a `ship all` answers it on. Read from
  the ledger as it stands, core.shipper unchanged;
- next: what waits on main for a person's `ship` (core.shipper `waiting`, the departure's own list), only in the
  repositories the git connection deploys (connections.yml `git.deploy_workflows`), each change as a deploy still owes
  it (core.shipper `owed`), read through the watch's git connection (cli/page.py `Page.forge`), as the departure reads
  it; the departure's time (schedule.yml `departure`), its open ask, the deploy workflows and the live check (ship.yml
  `smoke`), and its preflight (ship.yml `preflight`: the required checks, no deploy in flight, its runs, the runs also
  alone, `preflight_runs`, so the page says what is run apart from what must hold); None when
  nothing waits. With a departed train, only what merged after its pin, and no departure's ask of its own: the ask
  that stands is the departed train's;
- this_week: the deploys this week so far (core.metrics `dora`), which the line of numbers says.

Deploys per week over the last five weeks (`deploys`, five reads of core.metrics `dora`, most of the screen's time) is a
part of its own, `/api/ships-deploys`, built behind the page (cli/page.py `Kept.behind`, STK-5474), so the trains draw at
once and the chart fills in.

Every row names the rule that decides it, with its file (`rule`, UI31). `said_on` reads a word the person gave on the
page on top of the stored screen, so it shows at once (core.words `waiting`).

Its calls (cli/page.py): `/api/ships` is Work > Ships (STK-3712): each train with its changes, its checks and its state,
and what waits on main for a `ship`; `/api/ships-deploys` deploys per week, built behind; its words (`rollback`, `rollforward`, `ship`, `hold`, and on a
departed train whose candidate failed `repin`) go through `/api/word`.

For a change here: neither the recorded week nor the made history holds a train (no `ship` is said there, and the made
history's git connection writes nothing), so Work > Ships is held on `make_trains` (tests/test_reads.py), which drives
the Shipper itself through `watch.run_once` to each of the canvas's four AppShips scenarios; the `ships` fixture
(tests/stack_page.py, which Overview's failed ship reads too) serves it. A departed train is held on `make_departed`
(tests/test_reads.py: a pinned departure whose release candidates check, pass or fail), served by tests/screens/
test_ships.py's `departed` fixture. It is stored per control issue, and a person's
own word shows on it through `said_on`. Without the watch's git connection (a fixture that gives the page none, or
the page before the watch's first pass) core.shipper reads every repository the ledger holds merges of as deployed: on
2026-11-21 the page read that way and listed 807 requests on main, from a retired repository and one with no deploy,
where the departure named 1 (STK-3765).
"""
from __future__ import annotations

import functools
from datetime import datetime, timedelta

from mandately.cli import page
from mandately.cli.common import renamed_in
from mandately.core import metrics, ship_reads
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet

WEEKS = 5                       # deploys per week: this many, this week last
LISTED = 20                     # trains the list shows, newest first; the rest are counted
rule = page.rule
def data(policy: PolicySet, ledger: Ledger, folder, conns: dict, now: datetime, control: str | None = None,
         forge=None) -> dict:
    """Everything Work > Ships shows (above), from the snapshot `ledger`; `folder` is the rules as merged on main, for
    the schedule, `conns` their connections.yml, `control` the control issue, where `ship all` is said while no
    departure's ask stands, and `forge` the watch's git connection, which says what a deploy owes."""
    rows = ship_reads.trains_of(ledger)
    numbers = {r.id: i + 1 for i, r in enumerate(rows)}       # Train N: its place among the trains the ledger holds
    by_row = metrics._by_row(ledger)          # memoized on a snapshot (core.reads `by_row`)
    listed = [ship_reads.train(r, numbers[r.id], by_row.get(r.id, []), ledger) for r in reversed(rows)]
    for t in listed:
        runs(t, ledger)
    shown = {t["id"]: t for t in listed}
    failed, preflight = [], []
    for card in ship_reads.failed(ledger):
        t = shown[card["id"]]
        (preflight if not t["deployed"] else failed).append({**card, "n": t["n"], "places": t["places"],
                                                              "changes": t["changes"]})
    gone, nxt = ship_reads.ahead(policy, ledger, folder, conns, now, control, forge, rows)
    return {"read": True, "trains": listed[:LISTED], "older": max(0, len(listed) - LISTED), "failed": failed,
            "preflight": preflight, "departed": [{k: v for k, v in d.items() if k != "pins"} for d in gone],
            "next": nxt, "this_week": deploys(policy, ledger, now, 1)["weeks"][0]["n"],
            "rules": {"train": rule(ship_reads.SHIPPER, "shipper.train"), "issue": rule("selection.yml", "train_file"),
                      "ask": rule(ship_reads.SHIPPER, "shipper.told"), "ship": rule("people.yml", "roles.ship")}}


def runs(train: dict, ledger: Ledger) -> dict:
    """The train with each place's deploy run (`run`: its address, as the Shipper keeps it on the place, else the deploy's
    own `ship` row's `url`; None before a deploy started or where the git connection gave none), which an opened train
    on Work > Ships links to (STK-5188), as core.shipper `_proof` reads it for the train issue's last note."""
    row = ledger.get(train["id"])
    spots = (row.data.get("repos") if row is not None else None) or {}
    for p in train["places"]:
        spot = spots.get(p["place"]) or {}
        back = ledger.get(spot["deploy"]) if spot.get("deploy") else None
        p["run"] = spot.get("run") or (back.data.get("url") if back is not None else None)
    return train


def deploys(policy: PolicySet, ledger: Ledger, now: datetime, n: int = WEEKS) -> dict:
    """Deploys per week, the last `n` ISO weeks, this one last (core.metrics `dora`: the deploys that succeeded)."""
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    weeks = []
    for i in range(n - 1, -1, -1):
        since = monday - timedelta(weeks=i)
        until = min(since + timedelta(weeks=1), now)
        weeks.append({"week": f"W{since.isocalendar().week}", "since": since.isoformat(),
                      "n": metrics.dora(policy, ledger, since, until).get("deploys") or 0})
    return {"weeks": weeks, "rule": rule("core/metrics.py", "dora")}


# Ships as stored (`data`), with each word the person gave on a failed train's card or a departed train's ask that
# waits for the next pass (`said_at`), and each person by name where the board gives one (cli/common.py `renamed_in`):
# who said a train's `ship`, `rollback` or `rollforward`.
said_on = page.said_at("failed.[].words.[]", "preflight.[].words.[]", "departed.[].asks.[]", "departed.[].words.[]")
renamed = functools.partial(renamed_in, keys=("by", "said_by"))


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def counted(call, ledger) -> dict:
    """The number beside Ships in the menu (/api/counts, cli/page.py `Screen.counted`): the failed trains and failed
    preflights (overview `failed`, one card each), the departed trains and what waits on main, one, through `ahead`
    alone, never the trains' list or the deploys per week (STK-4782)."""
    pg = call.page
    gone, nxt = ship_reads.ahead(page.count_on(call, ledger), ledger, pg.folder, pg.connections(), pg.keeper.clock(),
                      pg.control(ledger), pg.forge())
    return {"area:ships": (len(ship_reads.failed(ledger)) + len(gone) + (1 if nxt else 0)) or None}


# /api/ships: Work > Ships, each train with its changes, checks and words (`data`), with the control issue and the
# watch's git connection, the person's own words that wait for the next pass read on top (`said_on`); deploys per week
# its own part, built behind.
SCREEN = page.Screen("ships", counted=counted, paths={"area:ships": "/work/ships"}, views=("area:ships",),
                     kept=(page.Kept(route="/api/ships", key="ships", control=True, said=said_on, renamed=renamed,
                                     known=True, refused=page.on_stack("Ships"),
                                     compute=lambda pg, policy, snap, now: data(policy, snap, pg.folder,
                                                                                pg.connections(), now,
                                                                                pg.control(snap), pg.forge()),
                                     reads=("*", "mark:asking:", "mark:control:", "mark:ship:", "mark:ui:word:")),
                           page.Kept(route="/api/ships-deploys", key="ships-deploys", behind=True, reads=("*",),
                                     refused=page.on_stack("Ships"),
                                     compute=lambda pg, policy, snap, now: deploys(policy, snap, now))),
                     words={w: "area:ships" for w in ("ship", "hold", "rollback", "rollforward", "repin")})
