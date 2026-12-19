# SPDX-License-Identifier: BUSL-1.1
"""What needs a person now, read from the ledger alone: `mand health` and the health dashboard show it.

`check(policy, ledger, now, since)` returns one Finding per kind of thing that needs a person, in this order, and an
empty list when nothing does. Runs and refusals are read over [since, now); late work, open asks and the two checks at
`now`:

- late: open work past its state's `timeout_h` (core.timeouts.late), and work still in a state whose `limits` all
  acted, with no `timeout_h` there to ask a person after them (core.reactions `spent`, `limit_h` the minutes its last
  limit acted at, in hours), longest wait first: no clock ends in silence. Work the `stalled` table asked about after
  its limits (core.timeouts `stalled`) is late work of the first kind, named once.
- failed_runs: agents' runs that ended failed in the window: a closed `run` row whose outcome is `failed` or
  `timed_out`, or whose state is the one lifecycle.yml gives a failed run. A run woken by a person's word is not
  counted, nor one a usage limit stopped (core.seats `stopped`): that is deferred work, which `seats` reports.
- failed_jobs: the schedule's jobs (core.schedule) whose last run failed, or ended with the exit code its row names
  under `empty` (it had nothing to do though it should have), or whose latest due time passed `job_after` ago with no
  run for it, read from their `schedule:<job>` marks (core.queue), in the schedule's order; `at` is the oldest one's
  failure or missed due time. Given no schedule, the failed runs of every mark. A job that never ran is counted once a
  due time has passed since it joined the schedule (core.queue `seen`, kept by the watch's pass); before any pass saw
  it, nothing says the schedule runs on this ledger. A job the running scheduler does not hold as the schedule has it
  (core.queue `unheld`: new since it started, or with another cron or command) is named for that, at once, in place of
  its missed or never run: it read the schedule when it started (STK-4126). The caller leaves out the jobs the stack
  runs, the watch among them, whose silence `watch` reports.
- said: what the team's jobs said in the last day with `mand notice` (core.said), oldest first, each with how often
  and when last; `at` is the oldest one's first time. Whether each was pushed to the team chat is the rules'
  (connections.yml `notify`); here is every one, the held ones too. One stands no more once its job ran again without
  saying it.
- unstarted: assignments and mentions that started no run (core.starts): an item dispatch gave to an agent, or an
  agent's comment that mentions another, with no run of that agent on the issue since, oldest first; `at` is the oldest
  one's. Each line says how many of lifecycle.yml `run.starts` `retries` were made. It goes once a run starts or the
  issue closes.
- loops: the breaker's trips that stand (core.reactions `trips`): an agent started more than selection.yml
  `params.loop.runs` times on one item within `window_min` minutes, so the row that woke it wakes nobody more there
  until a person speaks on the item or something else happens to it. Each names the item, the agent by its board name,
  the row, the runs it counted and since when, oldest first; `at` is the oldest trip's. It goes once its trip resets or
  the item closes. Nothing stopped the runs going: a person decides what runs again (STK-3356).
- word_runs: agents' runs in the window woken only by a person's word (core.metrics `counted_runs` leaves them out)
  that still spent more than WORD_RUN_OUTPUT output tokens: the run read its brief instead of ending, so the wake hook
  (`mand wake`) is missing on the machine that runs the agents, or does not load there.
- refused: units with a transition in the window that the rules refused (verdict `refuse`), each unit once. A word's
  copies on the rows it was said for, and retention's erasure records, are not counted, nor a land the git connection
  may not push (core.lander `lander.unpermitted`): that is `unpushed_lands`, below, whose heal lands it. A unit leaves
  once the same rule went through on its row since (`proceed`, a copy said elsewhere included), or its row closed since.
- repeated_asks: issues asked the same question again while an earlier asking of it still stands: open `ask` rows by
  issue, word and question (`shape.what` and the change it waits on, `merges`), a timeout's included, more than one,
  most first; `at` is when the first was asked again. Asks that ask different things (a go per held change, two
  decisions) are not one asked again, nor the same question asked after the earlier one closed (a new merge's ask, a
  new diff's go): STK-4118, where 7 of Overview's 11 findings were such asks. The rounds of one late wait
  (core.timeouts: its repeat and its ask to `escalate_to`) count as one ask, as do the asks of one incident
  (core.incidents `reask_min`); timeout asks for different waits count apart. Answering, or closing the older ask's
  issue, clears it. The control plane keyed an ask by what it is about and never asked one key twice (tools/shipper.py
  :511 `ask_key`).
- unposted_asks: asks the board did not take, still open (`unposted`, core.asks): each pass tries them again.
- strays: issues still assigned to the owner that intake recorded as neither an ask nor a step (core.intake
  `open_strays`), oldest assignment first; `at` is the oldest one's.
- held_admissions: open requests the live admission holds because a selection row needs a fact Mandately cannot read
  (core.dispatch keeps the latest decision on the row, `data.admission`, verdict `not_compared`), oldest first; `at` is
  the oldest one's.
- slots: open requests that have held their admission slot (core.dispatch `holds_slot`: admitted or taken back, never
  freed since) for longer than selection.yml `params.slot_limit_h` with no agent's run on them or on any open issue
  under them, longest held first, each with how long and what its family is in (each open issue under it, a person's
  step included, with its state and what named holds it); `at` is the longest held one's admission. Without the key
  nothing is said. On 2026-11-14 at 12:26Z all six slots were held and every agent was idle (STK-3356). A request is
  left out while its family waits on something named: each open issue under it, at every level, held in turn by a
  `waits.holds` or `waits.merge` row (core.waits), a person's step, changes waiting for what selection.yml
  `params.waits_on_no_agent.changes` names (core.selection `change_wait`: a box check, running checks), or a change
  waiting for a look or a go whose ask is open; an issue's own wait counts only when nothing is open under it, so it never hides an idle issue below
  (STK-4507: two such requests were named, one waiting for its `land_after` day, one for a person's look). So is a
  family whose next move Mandately still owes: a `change.waits` row's wake still to come or kept by a hold
  (core.reactions `owed`), or a run of an agent it woke or gave the work to (`expected`); so is a change whose next
  move is Mandately's own or a person's own change's (NO_AGENT_MOVES), work on hold, and a change that waits for a
  person's consent or a round past the cap with its ask open; the wake of the one left idle names Mandately's last
  move on it (`moved`, STK-5802).
- idle_with_work: agents of the register with a free slot and no live run while there is work they could take that
  nothing a person set holds (core.idle `read`): an item that may be given now, or whose request waits for a place in
  progress, while one is free or while another request holds one with work that waits on no agent; never one dispatch
  holds back from every agent, read from dispatch's own rules (core.dispatch `held_back`, STK-5745). One unit per agent
  (`agent:<id>`), each with its work, the places held by work that waits on no agent (`facts.slots`, which each pass's
  admission frees by its A6 row, core.dispatch `admit`) and why, in words (`facts.why`, the digest's). Work a `hold`, `pause` or `stop`, a seat's limit, the admission windows, a quiet
  time, a spend cap, a park or a full WIP of agents' work holds is named by `mand health` from core.idle's measure, never
  here. Read only with the team's `register`: without it, nothing is said (2026-12-02: six of six places held while
  every agent was idle, STK-4628).
- finished_open: released requests whose items are all closed, one done or more, and whose close something still
  holds (core.closing `holds`, the lifecycle.yml `landing.holds` rows, a phase's exit rows among them), each with what
  holds it, oldest last item first; `at` is the oldest one's last close. Named whether or not the request has a change
  of its own, which alone gets a `close.held` record (core.closing `settle`). Work a person closes is left out (host
  work, a park, work not released, standing work), as is a request whose holds pass by themselves (its quiet time, an
  agent's run) or ask a person already (an open ask: its person has it in their Inbox, and its own limits remind them;
  STK-4766: STK-4531 and STK-4417 were named for hours with an ask on each open, STK-4651, STK-4663 and STK-4695,
  their quiet time beside it). Before it, STK-3191's only sign was its slot held over 6 hours (2026-12-01). New: the control plane
  asked its owner 120 minutes into `merged` (its policy/lifecycle.yml:563), which a request with no change of its own
  never reached.
- cracks: open work no rule moves that no finding above names (core.cracks `OWN`): a released item under a parent that
  never gets a plan, and released work dispatch gives to no agent, each with why, oldest quiet first; `at` is the
  oldest one's last event. Read only with the team's `register`: without it, nothing is said. The other cracks are
  `late`, `unstarted` and `held_admissions` here.
- dated_after: open requests whose `after` names a date (core.checks `dates_of`), in the order they were filed, each
  with its dates. Nothing waits on a date, so the item waits on nothing for it; a start date is what keeps work back.
- from own_item_waits to agents_differ: whether the work flows (`_flow`, STK-4541), each over the open work now, each
  item a unit, in the ledger's order. The first ten are the cases of 2026-12-01 that nothing named (STK-4538):
  own_item_waits, a person's wait (core.waits `person_words`) that names an open issue under its own work (STK-2286
  on STK-4488), other than an open ask its `after` holds (STK-5206); stale_waits, one whose reason ended while its
  words stand: every issue it names closed while its words name no reason of their own, a person, an agent or a day
  to come, ISO or in prose (core.waits `_ended`, `reason`:
  STK-5060, a wait for an agent's seat to reset on 10 Dec that cited a closed issue), or a person it names acted on
  the work after it was written (STK-3670, STK-4472): a word of theirs that took effect, or, where no `wait.replied`
  reaction wakes the owner to read a reply, any comment, after `wait_since` and every issue its words name
  (`_written`, STK-5803: a wait that named an issue filed after it, STK-4418, was one dated too early), read only on a
  request, an item or host-session work, as core.waits `replied_on` reads a wait (an ask's issue waits on the
  person it names until they answer: STK-4648); dated_waits, one whose words hold a day to come, ISO or in prose, read
  as a wait on a person (STK-4235), while no open work holds it: an open issue it names, its `after`, an open ask on it
  (core.waits `dated`, STK-5145, where an ask's expiry was found); freed_waits, a request that gave its slot up
  (core.dispatch `freed`) whose wait ended with work an agent can take, and that took no slot back past SETTLE, as the
  pass recorded it (`data.freed.back`; STK-4407 on Overview's "Waits on a person", STK-4745: one whose wait ended
  with no work for an agent, such as a close held for a note, holds no slot by right and is not named), while no
  admission row holds it back (HELD_BACK: a full WIP, a higher class waiting, a closed window or the harness share is
  the rules' own wait, not a crack: STK-5037); asked_again,
  an open ask whose question a person answered before on the same issue (STK-4522), a time limit's and an incident's
  asks left out, which ask again by design (`_one_ask`); ask_issues, an ask and its own issue out of step past
  SETTLE, the ask over and its issue open with no other ask on it (STK-4343), or the reverse; stale_asks, an open
  ask to a person whose reason ended past SETTLE: the work it is about closed after it was raised (core.asks
  `closed_with_work`, here once it missed), the change it waits on (`merges`) merged or closed, the commit it asks a
  person to land (core.lander's key) is carried by a change that is open or merged, or every place of a departure's
  `ship` ask has nothing left to ship: each request its own train issue names was reverted, or shipped by a deploy of
  that place's workflow (`_left_to_ship`); an ask of several places is left alone while the ledger cannot tell which
  of them a request needs, so cd-prod shipping first never ends the eas-release train's ask. An ask whose own issue
  closed is `ask_issues`', an answered one is over. Its facts give why, which the default pack's `close ask` heal says
  as it ends the ask by rule (core.heals `_ended`), never with a person's word: STK-4613's ask to land e2a5c71 by hand
  stood after #1824 carried it, and a `hold` given to clear it held the whole request (STK-4648). The control plane
  ended a timeout ask whose rule no longer held, and a land's once its row closed, with a note saying why (cp/steps/
  timeouts.py:736-829 `expire_asks`, `land_ask_over`); it had no answer for a commit carried elsewhere or a train with
  nothing left; stale_steps, a
  person's step filed while its work was open and still
  open past SETTLE after it closed (STK-4484; a step filed after is a later check, STK-3364); failed_steps, an open
  step whose last run on its person's machine did not work, by the runner's word (core.steps FAILED, `failures`:
  its command exited other than 0, or its output lacked the expected text) while its command is still the one that
  ran, each with its request, the exit and when, and in its facts (TEXT_FACTS) the step, its request, the command,
  the exit and what it expected, which the default pack's `failed_steps` heal tells the agent that filed it (heals.yml
  `wake filer`), never its output, which stays on the person's machine (the owner's decision of 2026-12-06). It
  outlives the runner's 24-hour word on the step (core.steps RAN_KEEP): its mark goes once a run of it works or it
  closes. Before it, nothing acted on a failed run (STK-4909, STK-4984, 2026-12-05); idle_wakes, a reaction
  that acted on one fact again (core.reactions FACT, the note that a hold keeps a wake left out) on open work where
  nothing but Mandately recorded anything since its first act (two `look` reminders on one change, 2026-12-01);
  unfound_passes, a passed commit the Lander found on no agent branch, looked up on each pass (core.lander
  `_unlanded`, STK-2024, STK-4486); untaken_words, a word given on the stack's page that a pass since has not taken
  (core.words, STK-4518; one its pass refused is `refused`'s). The other cases of that day are `finished_open`
  (STK-4536), `slots` (STK-4507) and `held_admissions` above.
  The last two name what the owner did by hand on 2026-12-02, which the doctor may do under a grant (STK-4996):
  unpushed_lands, a passed commit of open work the git connection may not push (core.lander UNPERMITTED), whose land
  a person was asked for, counted here only and never also as `refused` (STK-5387; the control plane's App held
  `workflows: write` and pushed such a land itself, tools/create_github_app.py:36); agents_differ, the agents on the
  board that differ from their files on main, as lifecycle.yml's `agents_differ` row last read them (core.reactions
  DIFFER), else nothing (the control plane's hygiene compared them each run and asked a person once an episode to push
  them, tools/hygiene.py:86, :203).
  The rest port the control plane's checks that STK-2582 deleted with cp-invariants (its cp/steps/invariants.py at
  1f1b912d^, the line numbers below), each with what it does otherwise and why:
  - stuck, an open request or item that would not close if every wait it names ended (STK-5240), each with what
    blocks it (`blocks`, in its facts, which the default pack's `stuck` heal tells the Conductor in the pass it is
    kept): a wait or an `after` that names the work itself or work above it, open while it is, so it never ends
    (core.waits `on_itself`, which reads it as nothing; its `after` half was the control plane's :1045-1062
    `after_ancestor`, and cp/intake.py:84-86 dropped such an entry, as core.waits does), never an item's `after` on its
    own request planned onto itself, which waits for that request's own land (core.dispatch `_after_met`, STK-5391);
    work whose own change landed, whose close nothing holds (core.closing `settle`'s record, `data.held`, read as it
    stands: a phase's exit rows took 3 s a row to read again) and no rule of core.closing reaches, from the end of its
    quiet time (STK-5143 stood merged a day after it shipped, its plan itself and a cancelled duplicate), with what
    core.closing `due` found (a missing pass only when no merged change carries one, `_own_change`); and
    machine_held's work that nothing it names holds, which that finding named "No rule names what holds it." and no
    heal read for 18.7 hours (`other_kinds`). What holds work back from dispatch is read from dispatch's own gate
    (core.dispatch `why_held`: `shut_why` of its request, `held_back` of its plan's item), never a list of its own here:
    a reason whose end comes from a person (not released by people who may release it, a `pause`, the ask about the
    outcome item it serves, a paid step not approved), another issue (its plan line's `after`), Mandately's own pass
    (not admitted) or the agent given it to plan (being planned) is a wait something named holds (`_named_wait`); a
    reason only an agent's fix ends (its plan names no role for it, a paid step declined, work no one may release)
    stays `stuck`, with dispatch's reason in `blocks` (`_held_back`), so the Conductor's wake says what to fix.
    STK-5838: STK-5243 waited for a person's `release` and STK-5767 for the `after` on its plan comment, which
    core.waits reads only from metadata; each was found and its heal woke the Conductor, who found it held. The
    control plane's dispatch (cp/steps/dispatch.py:722, :894), its timers (cp/steps/timeouts.py:850) and its over-6-h
    view (cp/projection.py:173 `wait_of`, :400-403 `view_rows`) read one `lineage.held` (cp/lineage.py:222) for what
    holds a row. Never a request held open for its
    class's quiet days (core.repeats `held_quiet`), which core.repeats closes (STK-5303 was found from 12-09 while it
    waited out its 7 days). New: the control plane had no check of whether open work could close.
  - unreleased_work, a request or an item nobody released (core.intake `released`) that an agent or the squad holds,
    or that nobody holds in the state the board's `todo` means, once quiet for SETTLE, unless a `draft` gave it to the
    Planner or it is a standing issue (:1116-1137 `todo_leak` with tools/release_guard.py:438-443, STK-938, and
    :1177-1219 `running_leak`). The control plane waited LEAK_GRACE_MIN (5 minutes) after the newest assignment, for
    its intake to read a person's assignment as a release; a row keeps no time of its assignment, so its last event
    stands in, and SETTLE is the pass's own follow-up. Its todo_leak moved the work back to backlog; here it is named.
    running_leak's runs on unreleased work are left out: a mention, a word's reply and the consent fix wake an agent
    on such work by design.
  - twins, two open requests core.twins said read alike at an admission, both still open and still not told apart
    (:713-724 `duplicates`, which read `told_apart` on each pass: a signature set or read since clears it).
  - standing_closed, a standing issue that closed: selection.yml `params.standing`, and each classes.yml `standing`
    row that names an issue, the control plane's policy/pickup.yml `standing` (:741-746 `standing_open`, which opened
    it again; here it is named).
  - blocked_unasked, work an agent or the squad holds in the state the board's `blocked` means (where `board_status`
    maps no `blocked`, the engine keeps the word as the state: core.engine `_next_state`) for BLOCKED_AFTER, with no
    open ask in its lineage (its top issue and every issue under that) or in the lineage of an issue its `after`
    names, and no day, park or person's wait holding it (:680-706 `blocked_no_ask`); an open `after` holds nothing,
    as there. The control plane counted from the board's last activity, which no row keeps: here from entering the
    state. Its finding was a report that told the agent to ask or unblock it (:702-704, the paused Conductor sweep's
    case), and nothing woke anyone on it: the default pack's heals.yml `blocked_unasked` row wakes the assignee with
    those ways out (STK-4929: three items blocked after a `to: Conductor` ask the Conductor answered within minutes).
    No heal moves the work out of the state: the mirror never did (cp/intake.py:2618-2621, STK-879).
  - machine_held, open work in a state no person moves, MACHINE_AFTER past its `timeout_h` there or past the time it
    last moved (the Grafana rule `cp-row-over-6h`, dashboards/provisioning/alerting/ledger-rules.yml:15-70 at
    ec376dc5, over cp/projection.py `view_rows` `machine`: a state a role owns that waits on no person). Here such a
    state is a request's or an item's whose `owner` is `assignee` while an agent, the squad or nobody holds it, or
    `reviewer`; the state `merged` moves it to, which the close on landing ends; and a deploy's `riding`. A deploy's
    `stopped` and `failed` wait for a person's word, and every other owner word names people, as the rule left out a
    state that waits on a person. The state the board's `blocked` means is blocked_unasked's. It counts from the
    latest of entering the state, a run on it ending, an issue or a person's step under it closing and a hold of its
    time limit lifting, as `view_rows` counted from the end of the newest wait that held the row. A person's step open
    under it holds it, as an open issue does: the control plane's family was every board issue under the row, steps
    included (cp/closing.py:239 `anything_open`), as `slots` reads it here. Work that landed is read for what holds
    its close (core.closing `holds`): a person's step or ask leaves it out, as `view_rows` (cp/projection.py:388) left
    out a wait on a person; held by its quiet time alone (lifecycle.yml `landing.quiet_min`, its cp/closing.py:46
    `QUIET`), it counts from the time that ends, as `view_rows` counted a row past its wait's `due`, since a clock that
    ends by itself has nobody to wake; and any other hold, such as a phase's exit rows (`exit_check`), is named on its
    item (`holds`) and in its facts, which the default pack's `machine_held` heal says when it wakes the Conductor
    about work that landed (its `held in [...]`, the holds the close records; other work it finds, its state's own
    limits and rules wake about, so a wake of its own would come twice) (STK-4936: STK-4709 waited on a step, STK-4769
    on its quiet time, STK-4746 on its `## Watch` list, each found 25 minutes after its last run with no word of why).
    Work dispatch holds back for a reason that is no agent's fix is held by it, as `stuck` reads it (`_named_wait`):
    so work that waits for its own release, with people who may give it, whether their Inbox lists it yet or the
    delegation carries it, as `view_rows` (cp/projection.py:390) counted no wait for a person's release (STK-5676:
    STK-5617 and STK-5619 were found the pass their `after` lifted).
    Each other kind of row is left out: a
    change waits on its merge check and the reactions that wake its builder, which `idle_wakes` and the change kinds
    name; an agent's run ends by its state's `timeout_h` and `close_to`, which `late` names; a step, a budget, an
    incident, main and a key's rotation are owned by people (`untriaged` names an incident's wait, `main`
    main's).
    It also ports in review with no open row (:923-928, "nothing moves it to done"): a request's row is its board
    issue, so no row lags behind the board as the control plane's mirror did, and its intent is review work an agent
    or the squad holds in the state the board's `in_review` means, with no open change naming it, quiet for
    lifecycle.yml `cracks.after_min` (its NA_GRACE_MIN, 25 minutes).
  - Its `idle_lineage` (:636-664) is `slots` above, from the admission and only with `params.slot_limit_h`, and
    machine_held, from the time the work last moved: 6 hours, not its IDLE_MIN of 4, as one clock for work no person
    moves. Its `old_asks` (:764-789) is `unposted_asks` and `ask_issues`. Its `repeat_ask` (:797-819) is
    `repeated_asks`, the same ask asked again on one issue, and `asked_again`, the same word and question open on two
    issues at once, at any age: an open ask stands until it is answered, where the control plane read the asks
    logged in the last day. Its cracks and late dues (:894-934) are `late` and `cracks`.
  - Its board against the ledger (cp/agree.py:91-129) has no check here, as nothing can differ: a row keeps the
    board's own marks (core.engine BOARD_MARKS), so the class, `after`, wait and host-session fields it compared are
    the board's. Its status compare: the row's state is the board's status, through `board_status` or as its own word
    (core.engine `_next_state`). Its `rides` compare: a deploy is the shipper's row (core.shipper), which no board mark
    parks.
- unclear: open work nothing names a mover for (STK-5011), read after every other kind, so one another kind names is
  left to it. An open request, item or host-session issue intake routed (one it never routed is the `cracks` case
  `unrouted`) is clear when an agent's run on it is live, someone holds it
  (an agent, the squad or a person), an open ask is in its lineage, a person's step is open on it, it was released and
  is no host-session work (dispatch gives it out, and `cracks` names it where nobody would), it waits for a person's
  release (route `release` or `review`), host-session work nobody took yet waits on the owner (core.needs_you
  `hosts`), an open change names it (core.needs_you `changing`), the host session that took it holds it, for
  lifecycle.yml `cracks.session_min` after its last event (core.needs_you `held`), it waits on a named day, an open
  issue or a person (core.checks `wait_of`), or it is standing, the control issue, an ask's own issue or a step.
  Anything else, quiet for lifecycle.yml `cracks.after_min`, is unclear, with what it lacks: on 2026-12-06 three
  host-session issues a session took and left, with nobody on them (STK-3187, STK-3388, STK-3765), which no other kind
  named, since host-session work waits on a person. On 2026-12-07 it named a live session 26 minutes after its take
  note (STK-5188) and work whose change was open (STK-5135), which the session length and the open change now hold
  (STK-5191). Host work it names goes back to the owner's Inbox (the default pack's `unclear_host` heal, core.heals
  `put back`); other work wakes the Conductor. New: the control plane had no such read. Its needs-you list kept every
  host item with no wait on the owner's list, "start a host session", taken or not (cp/steps/needs_you.py:433-436
  at ec376dc5, tools/request_state.py:293-301 `host_queued`), which `put back` ports for work a session left; it had
  no session length.
- stuck_projects: projects with an outcome list whose stage has no way out (core.playbooks `Playbooks.stuck`): one
  playbooks.yml's `projects.stages` does not name, or one before the last with no `exit`, so no word moves it on
  (STK-3055). In name order, each with why.
- ended_rules: rows of selection.yml's tables whose end came (`until`, core.ends): a day gone by, or an issue closed on
  the ledger, in the file's order, each with its table, place, `why` and end; `at` is the first end. The watch passes
  them by from then on; a person takes them out of the file (STK-4118: a rule set "until STK-3281 closes" in a comment
  held work for days after it closed).
- untriaged: open incidents with no triage note on their issue yet (core.incidents): writes are off, or the board did not
  take the issue or the note, and each pass tries again.
- alerts: the product's alerts that stand, each open incident (core.incidents), oldest first. They are Ops', through
  the incidents connection, which filed each issue and gave it to Ops: a finding row of one says so (`owner: ops`,
  OPS), and no heal acts on it (the rules refuse a heals.yml row or command that names it, core.policy `_heal`). The
  control plane kept product alerts apart the same way: Grafana's and Sentry's became incidents for Ops
  (cp/watch/grafana.py:1-19, cp/watch/sentry.py:1-25), never its own hygiene's work.
- alone_unshipped: work whose class ships alone (classes.yml `ship: alone`) with merged code no deploy has carried
  for longer than ship.yml `alone_wait_h` hours (core.shipper `alone_waits`), oldest first, each with its class, its
  repositories and how long; `at` is the oldest one's merge. It rides only a deploy a `ship` starts, so with nothing
  else waiting it would wait unnamed (STK-4180: nothing shipped from 2026-11-15 to 11-19). Without the key
  nothing is said. It goes once a deploy carries it.
- after_failed: trains a departure's ask waits on behind one whose deploy failed or stopped after its `ship`
  (core.shipper `behind`): each with the train it goes after and that one's issue, oldest first; `at` is the oldest
  end. It goes after a fix there and a `repin`, or the next departure. The control plane stopped the app's leg there (its
  tools/shipper.py:715-727 `web_leg`).
- unverdicted: release candidates with no box verdict (core.minter `candidates`), the Minter given up on their box or
  their own check past the time its box gives it (core.minter `late`: from its last start, the box's `job_seconds`),
  oldest first (`_unverdicted`). Only the steps of the candidate's own check count, never the box rows of the trains
  before it, which share its ref (STK-4939).
- over_cap: budgets whose spend this month has reached their cap (core.spend), as the day's reading found it; never a
  pot, whose steps past a cap the owner was asked about one by one.
- unpushed_notices: notices a team chat did not take (core.notify `failed`), oldest first, each pass trying again; `at`
  is the oldest one's first try.
- proposals: rule changes the watch proposed (core.proposals) whose pull requests wait for the owner's go, oldest
  first.
- watch: the watch's last pass (its cursors), when there is none, or when it is older than `watch_after`
  (schedule.yml's `limits.watch` unless given).
- failing_passes: the watch's passes fail whole, schedule.yml `limits.watch_failing`'s number within its window, good
  passes between them or not (core.passes `failing`): how many within the window, since when, why and where (the last
  frames of its traceback); `at` is the first.
- unconnected: sources of the watch that could not be connected and are left out of its passes (core.passes), each
  with where connections.yml names it and why, oldest first.
- slow_pass: the watch's passes have taken longer than its cadence for schedule.yml's `limits.slow` (core.passes): how
  long the last one took and its slowest steps; `at` is the first such pass.
- broken_chain: the last pass's check of the ledger's hash chain does not hold (core.passes `pass:last`'s `chain`): the
  seq where it breaks and why (evidence.chain `first_break`); `at` is that pass. It stands on every pass until the chain
  holds, as each checks again from the last link that held, and core.notify tells it once a break (`chain.broken`).
  While it stands, the signed export refuses the ledger (evidence.export `write`). Before it (STK-5810) the watch kept
  `holds: false` on every pass from 2026-12-11 18:54 UTC and no finding read it, so nobody was told for three days and
  the daily export failed. Ported from the control plane's hygiene check (tools/hygiene.py:1858-1883
  `check_delegation`): a decision log's broken chain was an urgent finding, pushed to the chat once, when new
  (:2085-2093).
- push_missed: the board's changes within core.push WINDOW that a pass read while the board's stream was open, and no
  signal of the stream named (core.push `keep`): how many, the latest few, `at` the first. How reliable the push is.
- stack: the stack's own services gone quiet: the scheduler (core.notify's beat, an open gap) and `mand dashboards`
  with no write for DASHBOARDS_AFTER, each once it ran here (`_stack`).
- isolation: the runner's last isolation check (the mark ISOLATION, `mand runner check` keeps it), when it found
  something, or when it is older than `isolation_after`. With no check on the ledger there is nothing to say: a team
  without zones runs none. What it found is named by zone and kind, from the mark's `seen` (core.lines
  `isolation_seen`), in its line and in its facts' `found`, which the doctor's wake says (core.heals `raised`).
- runner: jobs on the runner's queue that no runner took within RUNNER_AFTER, oldest first (`_runner`).
- boxes: test boxes still up past the time they were started for (core.minter, `until` on a `box` row), longest over
  first: each costs money until the Minter's next pass deletes it, or a person does.
- box_setup and orphan_boxes: box checks whose setup cannot ready a box, and boxes up with no open box row of their
  own, the Minter's or reported by a team's check (`_boxes_unready`).
- main: the checks the default branch requires that are red on it now with nobody left to run them again (a `main`
  row in `red`, core.mainline), oldest first, and those that flaked in the window: red, then green when their failed
  jobs ran again, each check with how often and the tests that failed. `at` is the oldest red's.
- ci_unstarted and held_merges: open changes whose CI never started at their head, and those whose merge waits for a
  box verdict that will not come (`_changes`).
- orphan_pulls and dirty_checkout: what a team's own check reports (core.said `found`, `mand notice --found`): pull
  requests on no open work and shared checkouts with changes in them, each subject `found:<name>` (`_reported`).
  Each of the three kinds REPORTED names is a team check's unit; orphan_boxes takes the Minter's too.
- steward_canary: the Steward's last canary (core.steward), when its result is anything but a pass: `weak`, `silent`
  and `not run` until the next canary passes, and `FAIL` until the owner says `go` on its issue after it, which turns
  the Steward path back on. `at` is when it got its result.
- seats: the seats at their usage limit now (core.seats), soonest reset first, each with the seat lent to it, if any,
  and the runs the limit stopped that wait to run again. `at` is the soonest reset.
- control_hold, control_capacity, control_watch, control_autogo, control_autoship, control_values: each lever a word on
  the control issue set (core.control), one finding per lever, from the issue the watch keeps as its mark: a `hold`
  that stands, the roles a `capacity` word set (by their role file), a `watch` that stands, an `autogo` or `autoship`
  with a level that stands (the level, and the classes it covers), and the values a `split`, `autorelease` or `pot`
  set in place of the files' (each word as it stands, and who said it). `at` is when it was said, the latest for
  values.
- control_shift: a shift that stands on the control issue (core.shift `standing`): a person's `shift`, and each
  occurrence the rules raised whose exit has not come and no `shift end` said after it, each with who said it or the
  trigger that raised it and when, and the kinds of work it starts first and the classes that keep their place. `at`
  is when the first of them raised it.

Callers format; `check` only reads. A new kind needs its row in core/lines.py `HEALTH` too: a kind it does
not know falls through to the isolation check's line, which fails on a finding with no time.

`keep(policy, ledger, now)` keeps what `check` finds on the ledger, as finding rows (STK-4539), once in each pass of the
watch (core.watch `run_once`), never from a reader: one `finding` row per kind and subject (a unit of the finding, or
the kind itself when it names none), its id `finding:<kind>` or `finding:<kind>:<subject>`. Its `opened` is when it
was first seen; its data holds `kind`, `subject`, `since` (when the spell it is in began), `spell` (how many spells it
has had, this one included), `attempts` (the heals tried in that spell) and, once resolved, `last_seen`. Its state is
one of STATES: `open` when a pass finds it, and `resolved`
on the first pass that finds it no more, which closes the row. A finding seen again later opens the same row for a new
spell, `since` and `attempts` set anew. A row of a kind in RUN_KEEPS that a heal acted on in its spell and that a pass
finds no more only because a run goes on its work stays as it is, kept as RUN_ON (`_run_keeps`, STK-4887): the run's end
starts no new spell. Each opening and each resolving is a transition (SEEN, CLEARED). A pass that
finds the same things writes no row, so it moves no screen of the stack's page (core.reads): an open row was last seen
by the last pass that kept the findings, the cursor SEEN_AT (`last_seen`). A finding may name what a heal reads of each
subject, `data.facts` by unit (FACTS), kept on its row as `facts` and kept again, with no transition, when it changes.
`healing` and `verifying` are set by heals.yml's rows (core.heals `healed`), `open` again by a heal that did not
hold and `escalated` by one that was its row's last (core.heals `verify`, which keeps `failing_since` and `streak`, the
job model's), and a finding found no more resolves from each of them; a new spell sets SPELL_KEYS anew.
`standing(ledger)` reads the open rows, as `mand health` shows them. The control plane kept its
hygiene findings so, each by its key with the day it was first seen until a run found it no more (tools/hygiene.py:936
`merge`); the spell's heals and the states past `open` it had no answer for.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Sequence

from mandately.core import (asks, checks, control, cracks, ends, engine, incidents, intake, metrics, passes,
                            proposals, push, queue, reactions, said, schedule, seats, selection, shift, shipper, spend,
                            stack_reads, starts, steward, timeouts, waits)
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition, forwarded
from mandately.core.lines import and_list, isolation_seen
from mandately.core.policy import RULES, PolicySet
from mandately.core.reads import peek
from mandately.core.review import unpassed as left_unpassed
from mandately.core.roles import MANDATELY, Role
from mandately.evidence import chain

KINDS = ("late", "failed_runs", "failed_jobs", "said", "unstarted", "loops", "word_runs", "refused", "repeated_asks", "unposted_asks",
         "strays", "held_admissions", "slots", "idle_with_work", "finished_open",
         "cracks", "dated_after", "own_item_waits", "stale_waits", "dated_waits", "freed_waits", "stuck",
         "unreleased_work", "twins", "standing_closed", "blocked_unasked", "machine_held", "asked_again", "ask_issues",
         "stale_asks", "stale_steps", "failed_steps", "idle_wakes", "unfound_passes", "untaken_words", "unpushed_lands",
         "agents_differ", "unclear",
         "stuck_projects", "ended_rules", "untriaged", "alerts", "alone_unshipped", "after_failed", "unverdicted",
         "over_cap", "unpushed_notices",
         "proposals", "watch", "failing_passes", "unconnected", "slow_pass", "broken_chain", "push_missed", "stack",
         "isolation",
         "runner", "boxes",
         "box_setup", "orphan_boxes", "main", "ci_unstarted", "held_merges", "orphan_pulls", "dirty_checkout",
         "steward_canary", "seats", "control_hold",
         "control_capacity", "control_watch", "control_autogo", "control_autoship", "control_values",
         "control_shift")
OPS = ("alerts",)                       # the product's alerts, Ops' through the incidents connection: a finding row of
#                                         one says so (`owner: ops`), and no heal acts on it (core.policy `_heal`)
TOLD = {"said": "job.said", "failed_jobs": "job.failed", "watch": "watch.silent", "failing_passes": "watch.failing",
        "unconnected": "source.silent", "slow_pass": "pass.slow", "broken_chain": "chain.broken",
        "over_cap": "budget.over_cap", "loops": "run.loop",
        "main": "incident.opened"}     # the kinds a notice of their own tells a person (core.notify), by that notice:
#                                         heals.yml's `finding is other` passes them by (core.policy `_heals`)
LEVERS = ("control_hold", "control_capacity", "control_watch", "control_autogo", "control_autoship", "control_values",
          "control_shift")              # a word a person said that stands (`_levers`, `_shift`): theirs, so
#                                         `finding is other` passes it by too
REPORTED = said.REPORTED               # what a team's own checks report (core.said `found`, `mand notice --found`)
RUNNER_JOBS = "runner-job:"             # runner/jobs.py MARK: the runner's queue, runner-job:<when put>:<id> -> its job
RUNNER_AFTER = timedelta(seconds=120)   # a job queued this long with no runner taking it: the control plane named it
#                                         stuck at 120 s (tools/runner_view.py:1-35)
DASHBOARDS_AFTER = timedelta(minutes=45)    # three of `mand dashboards`' 15-minute writes missed
ISOLATION = "runner:isolation"          # the mark: {"at", "zones", "containers", "findings", "seen"}, as JSON
WATCH_AFTER = timedelta(minutes=15)     # the stack's healthcheck's floor (core/stack_reads.py WATCH_PASSED)
ISOLATION_AFTER = timedelta(minutes=30)     # three runs of the default schedule's isolation job (every 10 minutes)
FAILED_OUTCOMES = metrics.FAILED_OUTCOMES
# A run woken by a word that the wake hook ended spends one short answer. Above this many output tokens it read its
# brief instead (STK-2833: the Planner's run on STK-2506's one-word reply spent 13,624).
WORD_RUN_OUTPUT = 2000
# A finding on the ledger (`keep`): its row's id, its states and the rules its transitions are recorded under
FINDING = "finding:"
OPEN, HEALING, VERIFYING, ESCALATED, RESOLVED = "open", "healing", "verifying", "escalated", "resolved"
STATES = (OPEN, HEALING, VERIFYING, ESCALATED, RESOLVED)
SEEN, CLEARED = f"{metrics.FINDINGS}seen", f"{metrics.FINDINGS}cleared"
SEEN_AT = "findings"                    # the cursor of the last pass that kept the findings: an open row's last seen
FACTS = "facts"                         # a Finding's data and a finding row's: what a heal reads of each subject
CAUSE = "cause"                         # a Finding's data, by subject, and a spell's `seen` transition's: what caused
#                                         it, where its kind names one (`refused`, `late`, `machine_held`, `main`,
#                                         `failed_jobs`): core.repeats counts by it, a part's path its class (`class_of`)
WHAT = "what"                           # a Finding's data, by subject, and a spell's `seen` transition's: what it found on
#                                         its subject where its kind can say (`stale_waits`: the wait's words;
#                                         `agents_differ`: the files' `name@version`), so a heal whose finding is
#                                         found again on another thing held (core.metrics `heal_holds`)
SPELL_KEYS = ("heal", "verify_at", "escalate", "tries", "healed_at",    # a spell's heals (core.heals), and how they
              "streak", "failing_since", "escalated", "run_on")         # failed and went on: set anew in each spell
RUN_ON = "run_on"                       # a finding row's data: since when a run on its work keeps its spell (RUN_KEEPS)
WINDOW = timedelta(hours=24)            # the runs, refusals and asks a pass reads for `keep`: `mand health`'s window
BOT = Actor(MANDATELY, "Mandately", "bot")
# The flow's own checks (the control plane's cp-invariants, module doc): how long each waits before it names a thing
SETTLE = WATCH_AFTER                    # a pass's own follow-up (an ask's issue closed, a step's cancel) comes by then
BLOCKED_AFTER = timedelta(hours=2)      # blocked with no open ask (cp/steps/invariants.py BLOCKED_MIN)
BLOCKED_HOLDS = ("date", "parked", "person")    # the waits.holds that hold blocked work instead of an ask: a day, a
#                                                 park, a person's wait (its `dated_until`, `parked`, a board park)
MACHINE_AFTER = timedelta(hours=6)      # past its state's limit in a state no person owns (ledger-rules.yml cp-row-over-6h)


@dataclass(frozen=True)
class Finding:
    kind: str                   # one of KINDS
    count: int                  # how many units; for the watch 1, for the isolation check what it found, else 1
    units: list[str] = field(default_factory=list)      # row ids, oldest or longest first
    at: datetime | None = None  # watch and isolation: when they last ran, None if never
    data: dict = field(default_factory=dict)            # per kind: late waits, asks per issue and word, the check


def check(policy: PolicySet, ledger: Ledger, now: datetime, since: datetime,
          watch_after: timedelta | None = None, isolation_after: timedelta = ISOLATION_AFTER,
          jobs: Sequence[schedule.Job] | None = None, job_after: timedelta | None = None,
          register: list[Role] | None = None, idle_now: list | None = None) -> list[Finding]:
    """Everything that needs a person, in KINDS order; [] when nothing does. `jobs` is the schedule this ledger's jobs
    run by, None when it is not known, with its `limits` (a missed run after `limits.silent`, unless `job_after` is
    given); `register` the team's roles, None when not read; `idle_now` core.idle `read`'s answer, when the caller
    read it already."""
    limits = schedule.limits_of(jobs)
    job_after = limits.silent if job_after is None else job_after
    watch_after = limits.watch if watch_after is None else watch_after
    head = [f for f in (_late(policy, ledger, now), _failed_runs(policy, ledger, since, now),
                        failed_jobs(ledger, now, jobs, job_after, policy.tz), _said(ledger, now),
                        _unstarted(policy, ledger), _loops(policy, ledger),
                        _word_runs(ledger, since, now), _refused(ledger, since, now),
                        _repeated_asks(ledger), _unposted(ledger), strays(policy, ledger),
                        _held_admissions(ledger), _slots(policy, ledger, now),
                        _idle_with_work(policy, ledger, now, register, idle_now), _finished_open(policy, ledger, now),
                        _cracks(policy, ledger, now, register), _dated_after(policy, ledger)) if f]
    named = {u for f in head if f.kind in ("late", "held_admissions", "slots", "finished_open", "cracks")
             for u in f.units}              # the work a finding above names already: `machine_held` leaves it out
    out = head + [f for f in (*_flow(policy, ledger, now, since, named, register), _stuck(policy, ledger),
                              _ended_rules(policy, ledger, now), _untriaged(ledger), _alerts(ledger),
                              _alone_unshipped(policy, ledger, now), _after_failed(ledger), _unverdicted(ledger, now),
                              _over_cap(policy, ledger, now), _unpushed(ledger), _proposals(ledger),
                              _watch(ledger, now, watch_after), _failing_passes(ledger, now, limits),
                              _unconnected(ledger), _slow_pass(ledger, now, limits.slow), broken_chain(ledger),
                              _push_missed(ledger, now),
                              _stack(ledger, now),
                              _isolation(ledger, now, isolation_after), _runner(ledger, now), _boxes(ledger, now),
                              *_boxes_unready(policy, ledger, now), _main(ledger, since, now),
                              *_changes(policy, ledger, now), *_reported(ledger, now, ("orphan_pulls", "dirty_checkout")),
                              _canary(policy, ledger), _seats(ledger, now)) if f]
    out += [f for f in [_unclear(policy, ledger, now, {u for f in out for u in f.units})] if f]
    order = {k: i for i, k in enumerate(KINDS)}
    return sorted(out, key=lambda f: order[f.kind]) + _levers(policy, ledger)


def finding_id(kind: str, subject: str) -> str:
    """The id of the finding row of `kind` about `subject` ("" for the kind itself)."""
    return f"{FINDING}{kind}:{subject}" if subject else f"{FINDING}{kind}"


def keep(policy: PolicySet, ledger: Ledger, now: datetime, jobs: Sequence[schedule.Job] | None = None,
         register: list[Role] | None = None) -> tuple[int, int]:
    """Keep what `check` finds now, over the last WINDOW, as finding rows (module doc): each opens its row, or moves its
    last seen, and each open row it finds no more is resolved. Returns how many it opened and how many it resolved."""
    from mandately.core import idle            # it reads core.dispatch, which reaches this module: read at the call
    idle_now = idle.read(policy, ledger, now, register) if register is not None else []
    idle.record(ledger, now, idle_now, ledger.cursor(SEEN_AT))     # the minutes idle with work, and held, a day
    found: dict[str, tuple[str, str, dict, dict]] = {}
    for f in check(policy, ledger, now, now - WINDOW, jobs=jobs, register=register, idle_now=idle_now):
        for subject in f.units or [""]:
            found.setdefault(finding_id(f.kind, subject), (f.kind, subject, (f.data.get(FACTS) or {}).get(subject) or {},
                                                           {k: v for k in (CAUSE, WHAT)
                                                            if (v := str((f.data.get(k) or {}).get(subject) or ""))}))
    rows = {r.id: r for r in ledger.rows(kind="finding")}
    last = ledger.cursor(SEEN_AT)
    opened = resolved = 0
    for rid, (kind, subject, facts, said) in found.items():
        row = rows.get(rid)
        if row is not None and row.closed is None:
            if (row.data.get(FACTS) or {}) != facts:    # what a heal reads of it changed: kept, with no transition
                row.data[FACTS] = facts
                ledger.put(row)
            continue
        was = None if row is None else row.state
        if row is None:
            row = Row(id=rid, kind="finding", state=OPEN, opened=now, updated=now)
        row.state, row.updated, row.closed, row.outcome = OPEN, now, None, None
        row.data.update(kind=kind, subject=subject, since=now.isoformat(), attempts=0,
                        spell=int(row.data.get("spell") or (0 if was is None else 1)) + 1,
                        **({FACTS: facts} if facts else {}), **({"owner": "ops"} if kind in OPS else {}))
        for key in ("last_seen", *SPELL_KEYS, *(() if facts else (FACTS,))):
            row.data.pop(key, None)                     # the spell before's: a new spell heals anew (core.heals)
        ledger.put(row)
        ledger.record(Transition(rid, now, OPEN, BOT.id, BOT.type, from_state=was, event=f"{rid}#seen@{now.isoformat()}",
                                 rule=SEEN, reason=f"The watch's pass finds {kind}" +
                                 (f" on {subject}." if subject else ".") +
                                 (" A product alert: Ops has it, through the incidents connection." if kind in OPS
                                  else ""), data=said))
        opened += 1
    kept = _run_keeps(policy, ledger, now, rows, found)
    for rid, row in rows.items():
        if row.closed is None and rid in found and row.data.get(RUN_ON):
            row.data.pop(RUN_ON)                        # found again once the run ended: its heal is verified
            ledger.put(row)
        elif row.closed is None and rid in kept:
            if not row.data.get(RUN_ON):
                row.data[RUN_ON] = now.isoformat()
                ledger.put(row)
        elif row.closed is None and rid not in found:
            was = row.state
            row.state, row.updated, row.closed, row.outcome = RESOLVED, now, now, RESOLVED
            row.data["last_seen"] = (last or now).isoformat()
            ledger.put(row)
            ledger.record(Transition(rid, now, RESOLVED, BOT.id, BOT.type, from_state=was,
                                     event=f"{rid}#cleared@{now.isoformat()}", rule=CLEARED,
                                     reason="The watch's pass finds it no more."))
            resolved += 1
    ledger.set_cursor(SEEN_AT, now)
    return opened, resolved


def _run_keeps(policy: PolicySet, ledger: Ledger, now: datetime, rows: dict[str, Row], found: dict) -> set[str]:
    """The open finding rows not found now only because a run goes on their work, in a spell a heal acted on (its
    `healed_at`): `keep` leaves each as it is, kept as RUN_ON, instead of resolving it (STK-4887). The run is most often
    the one the heal woke, and its end is no new spell: the heal row's `verify_min` counts on, and core.heals `verify`
    reads the finding once no run keeps it (`waits`). Else STK-4865's `slots` row woke the Conductor a few minutes after
    each of its runs on the wake ended, three times in 6 minutes on 2026-12-04. Read only for the kinds of RUN_KEEPS
    with such a row open."""
    kinds = {r.data.get("kind") for rid, r in rows.items()
             if r.closed is None and rid not in found and r.data.get("healed_at") and r.data.get("kind") in RUN_KEEPS}
    return {finding_id(k, subject) for k in kinds for subject in RUN_KEEPS[k](policy, ledger, now)}


def last_seen(row: Row, ledger: Ledger) -> datetime:
    """When finding row `row` was last seen: its `last_seen` once resolved, else the last pass that kept the findings."""
    seen = row.data.get("last_seen") if row.closed is not None else None
    return datetime.fromisoformat(seen) if seen else ledger.cursor(SEEN_AT) or row.updated


def standing(ledger: Ledger) -> list[Row]:
    """The finding rows still open, by kind in KINDS order, then the longest open first."""
    order = {k: i for i, k in enumerate(KINDS)}
    return sorted((r for r in ledger.rows(kind="finding", open_only=True) if r.closed is None),
                  key=lambda r: (order.get(r.data.get("kind"), len(order)), str(r.data.get("since")), r.id))


def _late(policy: PolicySet, ledger: Ledger, now: datetime) -> Finding | None:
    late = timeouts.late(policy, ledger, now)
    asked = {w.row.id for w in late}            # work the `stalled` table asked about is named once, as late
    waits = sorted([(w.since, w.row, round(w.hours(now), 1), w.limit) for w in late] +
                   [(since, row, round((now - since).total_seconds() / 3600, 1), round(minutes / 60, 1))
                    for row, since, minutes in reactions.spent(policy, ledger) if row.id not in asked],
                   key=lambda w: (w[0], w[1].id))
    if not waits:
        return None
    return Finding("late", len(waits), [row.id for _, row, _, _ in waits],
                   data={"waits": [{"row": row.id, "kind": row.kind, "state": row.state, "hours": hours,
                                    "limit_h": limit, **({"why": row.data["passed_over"]["why"]}     # why a pass
                                                         if row.data.get("passed_over") else {})}   # gave it to nobody
                                   for _, row, hours, limit in waits],
                         CAUSE: {row.id: f"{row.kind} {row.state}, {limit:g} h" for _, row, _, limit in waits}})


def _failed_runs(policy: PolicySet, ledger: Ledger, since: datetime, now: datetime) -> Finding | None:
    rows = [r for r in metrics.counted_runs(ledger) if r.closed is not None and since <= r.closed < now
            and metrics.run_failed(policy, r)]
    if not rows:
        return None
    rows.sort(key=lambda r: (r.closed, r.id))
    return Finding("failed_runs", len(rows), [r.id for r in rows],
                   data={"issues": [timeouts.issue_of(r) for r in rows]})


def failed_jobs(ledger: Ledger, now: datetime, jobs: Sequence[schedule.Job] | None, after: timedelta,
                tz=None) -> Finding | None:
    """The jobs whose last run failed or had nothing to do, or whose latest due time passed `after` ago with no run for
    it, in `tz` (people.yml's): one never run once a due time passed since it joined the schedule (core.queue `seen`).
    `mand health` and the setup check's schedule (cli/ready.py `_ledger_runs`, STK-3765) read this one rule. A job the
    running scheduler lacks, or holds with another cron or command (core.queue `unheld`), is named for that instead.
    Each job's cause (CAUSE) is its name, so core.repeats counts each job apart; how it failed stays in its facts
    (STK-5636: STK-5258 came back on three jobs with three causes)."""
    last = queue.runs(ledger)
    named = {n: None for n in sorted(last)} if jobs is None else {j.name: j for j in jobs if j.runnable}
    joined = queue.first_seen(ledger) if jobs is not None else {}
    kept = queue.held(ledger) if jobs is not None else None
    unheld = queue.unheld(jobs, kept) if jobs is not None else {}
    found = []
    for name, job in named.items():
        if name in unheld:                      # the scheduler read the schedule before it had this job as it is
            found.append((max(kept["at"], joined.get(name, kept["at"])),
                          {"job": name, "failed": False, "unheld": unheld[name], "by": kept.get("by") or "",
                           "restarts": bool(kept.get("restarts")),
                           "since": kept["at"].isoformat(), "due": kept["at"].isoformat(), "exit": None}))
            continue
        run = last.get(name)
        if run is None:                         # never run: late once a due time passed since it joined the schedule
            if name in joined and (due := schedule.last_due(job, now - after, tz)) >= joined[name]:
                found.append((due, {"job": name, "failed": False, "due": due.isoformat(), "exit": None, "never": True}))
            continue
        if run.state in ("failed", "empty"):
            found.append((run.finished, {"job": name, "failed": True, "due": run.due.isoformat(), "exit": run.exit,
                                         **({"empty": True} if run.state == "empty" else {}),
                                         **({"runs": run.streak} if run.streak > 1 else {}),
                                         **({"said": run.said} if run.said else {})}))
        elif job is not None and (due := schedule.last_due(job, now - after, tz)) > run.due:
            found.append((due, {"job": name, "failed": False, "due": due.isoformat(), "exit": None}))
    return Finding("failed_jobs", len(found), [j["job"] for _, j in found], min(at for at, _ in found),
                   {"jobs": [j for _, j in found], CAUSE: {j["job"]: j["job"] for _, j in found}}) if found else None


def _said(ledger: Ledger, now: datetime) -> Finding | None:
    told = said.standing(ledger, now, said.SHOWN, {name: run.started for name, run in queue.runs(ledger).items()
                                                   if run.finished is not None})
    return Finding("said", len(told), [d["key"] for d in told], datetime.fromisoformat(told[0]["first"]),
                   {"said": [{"job": d.get("job") or "", "kind": d["kind"], "text": d["text"], "count": d["count"],
                              "last": d["last"]} for d in told]}) if told else None


def _unstarted(policy: PolicySet, ledger: Ledger) -> Finding | None:
    got = starts.missed(ledger)
    return Finding("unstarted", len(got), [r.id for r, _ in got], at=datetime.fromisoformat(got[0][1]["missed"]),
                   data={"starts": [{"row": r.id, "agent": e["name"], "via": e["via"], "since": e["since"],
                                     "retried": e["retried"], "tries": starts.tries(e)} for r, e in got],
                         "retries": policy.run_starts.retries}) if got else None


def _loops(policy: PolicySet, ledger: Ledger) -> Finding | None:
    got = reactions.trips(policy, ledger)
    if not got:
        return None
    return Finding("loops", len(got), [f"board:{d['issue']}" for d in got], got[0]["at"],
                   {"trips": [{"issue": d["issue"], "agent": d["name"], "row": d["row"], "runs": d["runs"],
                               "window_min": d["window_min"], "since": d["at"].isoformat()} for d in got]})


def _word_runs(ledger: Ledger, since: datetime, now: datetime) -> Finding | None:
    woken = [r for r in peek(ledger, "run") if metrics.woken_by_word(r) and r.closed is not None
             and since <= r.closed < now]
    spent = sorted((r for r in woken if sum(int(u.get("output_tokens") or 0) for u in r.data.get("usage") or []
                                            if isinstance(u, dict)) > WORD_RUN_OUTPUT), key=lambda r: (r.closed, r.id))
    return Finding("word_runs", len(spent), [r.id for r in spent],
                   data={"woken": len(woken), "issues": [timeouts.issue_of(r) for r in spent],
                         "output_over": WORD_RUN_OUTPUT}) if spent else None


def _refused(ledger: Ledger, since: datetime, now: datetime) -> Finding | None:
    """The units with a refusal since `since`, each with its rule, but one that went through after it: the same row
    took the same rule with `proceed` later (a person's `release` that stood, a kept one, core.intake `_kept`), or the
    row closed after it (its work is done: a change a person pushed by hand). One read of the window's transitions, and
    of each refused unit's row (STK-4739: STK-3670 and STK-3671 stayed open 24 hours after the owner's `release` stood,
    STK-4786 after mandately#613 merged). A land the git connection may not push (core.lander's `unpermitted` rule) is
    `unpushed_lands`', whose heal lands it, never also this one, which only escalates (STK-5387)."""
    refused: dict[str, tuple[str, datetime]] = {}
    for t in ledger.transitions(since=since):
        if (t.at >= now or t.verdict not in ("refuse", "proceed") or chain.is_erasure(t)
                or t.rule.split("@", 1)[0] == "lander.unpermitted"):    # `unpushed_lands`' until it lands
            continue
        rule, was = t.rule.split("@", 1)[0], refused.get(t.row_id)
        if t.verdict == "refuse" and was is None and not forwarded(t):     # a copy's refusal counts where it was said
            refused[t.row_id] = (rule, t.at)
        elif t.verdict == "proceed" and was is not None and was[0] == rule and t.at > was[1]:
            del refused[t.row_id]               # it went through since: a later refusal names it again
    units = [rid for rid, (_, at) in refused.items()
             if (row := ledger.get(rid)) is None or row.closed is None or row.closed <= at]
    rules = {u: refused[u][0] for u in units}
    return Finding("refused", len(units), units, data={"rules": rules, CAUSE: rules}) if units else None


def _held_admissions(ledger: Ledger) -> Finding | None:
    held = sorted(((datetime.fromisoformat(a["at"]), r.id, a) for r in ledger.rows(kind="request", open_only=True)
                   if r.closed is None and (a := r.data.get("admission") or {}).get("verdict") == "not_compared"),
                  key=lambda x: (x[0], x[1]))
    return Finding("held_admissions", len(held), [rid for _, rid, _ in held], at=held[0][0],
                   data={"held": [{"row": rid, "why": a.get("why"), "unknown": list(a.get("unknown") or [])}
                                  for _, rid, a in held]}) if held else None


# A change's waits `_named_wait` names only with their ask open: an ask that names the change, or one on its work or the
# work above it that needs this (a look's `test`; a consent's or a round past the cap's `release`, core.review
# `rounds_ask`); a go's only by the change
PERSON_CHANGES = {"look": "test", "go": "", "consent": "release", "rounds": "release"}
# The reasons a change waits (core.policy CHANGE_WAITS) whose next move is no agent's and that need no row to wake
# anyone, as lifecycle.yml's `reactions` say of them: Mandately's own pass makes it (core.integrator, core.watch), or the
# person whose own change it is. `_named_wait` names them, so `slots` leaves the work out (STK-5802)
NO_AGENT_MOVES = {"passed": "Mandately merges it", "behind": "Mandately brings it up to date",
                  "main_red": "Mandately brings it up to date once main is green",
                  "land_set": "it merges once each change of its set passed",
                  "unjudged": "the watch judges it again on its next pass",
                  "own": "it is a person's own change, theirs to move",
                  "own_red": "it is a person's own change, theirs to fix"}


def _named_wait(row, asked: list, policy: PolicySet, ledger: Ledger, today: str,
                changes: dict[str, list[Row]] | None = None, now: datetime | None = None,
                gates: dict | None = None) -> str | None:
    """What named holds one open issue of a slot's family, in a few words, or None when it can go on: a person's step,
    a `waits.holds` or `waits.merge` row of lifecycle.yml that is not the catch-all (core.waits `held`, `merge`), or its
    changes wait at their heads for what selection.yml `params.waits_on_no_agent.changes` names, as the slot count reads
    them (core.selection `change_wait`: a box check asked or running, required checks still running as `pending`), a
    box check that failed being an agent's to fix (STK-4887); or a change of it whose merge check waits for a person's
    look or go (core.reactions `waits_why`) with that ask open (`asked`: the open ask rows), which `change_wait` leaves
    to this reading (PERSON_CHANGES): an ask that names the change, or a look's ask on the issue or the work above
    it.
    With `now`, dispatch's own gate holds it too (core.dispatch `why_held`, read once a pass into `gates`), for each
    reason whose end is not an agent's fix (`Held.ends`, the module doc's `stuck`): such as work that waits for its own
    release with people who may give it, on their Inbox, or carried by Mandately's delegation to the Reviewer instead
    (core.intake `waiting_release`), where no Inbox lists it yet, as a delegation candidate never is (STK-5676), and
    an item whose plan line's `after` is open (STK-5838). Work released already (STK-3669, STK-4538) and work no one
    may release are not held so.
    With `now`, three waits whose end Mandately's own pass brings hold it too (STK-5802): a wake a `change.waits` row
    of lifecycle.yml still owes a change of it, its `after_min` still to pass or a hold keeping it (core.reactions
    `owed`); a run an agent was woken or given it for, that core.starts still expects (`expected`); and a request
    lifecycle.yml `repeats` holds open for its class's quiet days, which it closes itself (core.repeats `held_quiet`).
    And whatever `now`: a `hold` on it, work above it or a change of it that stands (core.engine `held`, as the merge
    check and the slot count read it), whoever said it; a change waiting for a person's consent or a round past the cap
    with its ask open (PERSON_CHANGES); and a change whose reason needs no row because its next move is Mandately's own
    or a person's own change's (NO_AGENT_MOVES). Each reason a change waits for is answered so, by a row's wake or by
    another path's (tests/test_slot_wakes.py walks core.policy CHANGE_WAITS): the Conductor's review of STK-5802 found
    18 of the 28 read idle with no one woken.
    `changes`: the changes by the issue they name (`_changes`), read once for many rows; else read for this one.

    Why: STK-4776, 4745, 4795 and 4609 were named as holding their slot idle while their changes, passed, waited for
    required CI: this reading kept its own list of a change's waits, with a box check and no running checks, beside the
    rows `change_wait` reads (STK-5012, K44). STK-5617 (class D) was found machine-held the minute its `after` lifted,
    waiting for its proposal, and STK-5619 (class A) the pass after, before the Inbox listed its release (STK-5676).
    Ported from the control plane, which held no slot for a land in review (tools/release_guard.py:629 `running`) and
    counted no row waiting for a person's release as overdue (cp/projection.py:390, :402)."""
    if row.kind == "step":
        return "a person's step"
    if why := waits.held(row, policy, ledger, today):
        return why
    if got := waits.merge(row, policy, ledger, today):
        return got[1] if got[1].startswith(got[0]) else f"{got[0]}: {got[1]}"
    up = set(engine.lineage(row.id, row.data.get("parent"), ledger))
    key = row.id.removeprefix("board:").upper()
    if got := selection.change_wait(key, policy, ledger, today, but=PERSON_CHANGES, at=now):
        return got
    if now is not None and (owes := reactions.owed(key, policy, ledger, now)) is not None:
        return owes.says
    if now is not None and (run := expected(row, policy, now)):
        return run
    if now is not None and key in repeats_held(ledger):
        return "lifecycle.yml `repeats` closes it once its class reads zero for its quiet days"
    mine = changes.get(key, []) if changes is not None else waits.changes(key, ledger)
    if who := engine.held([*up, *(c.id for c in mine if c.closed is None)], ledger, policy):
        return f"on hold: {who} said `hold`"
    for change in mine:
        ref = change.id.removeprefix("git:")
        why = reactions.waits_why(change.data.get("judged") or {})[0]
        if change.closed is not None:
            continue
        if why in PERSON_CHANGES and any((a.data.get("merges") or a.data.get("change")) == ref or PERSON_CHANGES[why]
                                         and a.data.get("needs") == PERSON_CHANGES[why] and up & set(a.refs)
                                         for a in asked):
            return f"{ref} waits for a person's {why}, asked"
        if why in NO_AGENT_MOVES:
            return f"{ref} waits on `{why}`: {NO_AGENT_MOVES[why]}"
    return _held_back(row, policy, ledger, now, gates if gates is not None else {}, agents=False) \
        if now is not None else None


def _held_back(row: Row, policy: PolicySet, ledger: Ledger, now: datetime, gates: dict, agents: bool = True,
               register: list[Role] | None = None) -> str | None:
    """Why dispatch holds the work on `row` back (core.dispatch `why_held`), as `dispatch holds it back: ...`, its
    levers and planned items read once into `gates` for the rows of one pass: with `agents`, only a reason an agent's
    fix ends, as `stuck`'s `blocks` says it (a reason that says no such act, a plain string, only with the register,
    which it may lack otherwise); else only one that is not, a wait something named holds (`_named_wait`)."""
    from mandately.core import dispatch     # dispatch reaches core.notify, which reads this module: read at the call
    why = dispatch.why_held(row, policy, ledger, register, now, _gates(gates, ledger)["levers"], gates["items"])
    ends = getattr(why, "ends", "agent" if register is not None else None)   # a `Held` says whose act ends it
    return f"dispatch holds it back: {why}" if why and (ends == "agent" if agents else ends not in ("agent", None)) \
        else None


def _gates(gates: dict, ledger: Ledger) -> dict:
    """`gates`, its dispatch levers and planned items (core.dispatch `listed`) read the first time a pass needs them."""
    from mandately.core import dispatch     # dispatch reaches core.notify, which reads this module: read at the call
    if not gates:
        gates.update(levers=control.levers(control.at_issue(ledger), ledger), items=dispatch.listed(ledger))
    return gates


def _after_met_at(row: Row, policy: PolicySet, ledger: Ledger, gates: dict) -> list[datetime]:
    """When each issue the work's `after` names, on its metadata (core.checks `after_of`) or its plan line, was met, as
    core.dispatch `_after_met` reads them: its code live for an `after_kind` of `code` (core.waits `code_met`), else
    its close; one still open, and the work itself or work above it (whose own land `_after_met` reads), give none.
    `_machine_held` counts from the latest, so MACHINE_AFTER runs from when its wait ended (STK-5676: STK-5764 and
    STK-5872 were named the minute their last `after` closed, after waiting past MACHINE_AFTER on it). Ported from the
    control plane, whose overdue counted from the end of the newest wait that held the row, an `after` included
    (cp/projection.py:189-191, cp/lifecycle.py:534 `waits_lifted_at`)."""
    item, code = _gates(gates, ledger)["items"].get(_key(row), (None, None))[1], waits.for_code(row, policy)
    up = {x.removeprefix("board:").upper() for x in engine.lineage(row.id, row.data.get("parent"), ledger)}
    return [t for k in _named(" ".join([checks.after_of(row, policy), *(item.after if item else ())])) if k not in up
            and (t := waits.code_met(k, ledger) if code else getattr(ledger.get(f"board:{k}"), "closed", None))]


def expected(row: Row, policy: PolicySet, now: datetime) -> str | None:
    """The run of an agent core.starts expects on `row` (an assignment, or a mention such as a wake, that should start
    one), in a few words, while it is still within lifecycle.yml `run.starts` `within_min` of it, or of its last retry
    `every_min`: its start, or its miss (`unstarted`, and its retry), comes on a later pass. None past that."""
    rows = policy.run_starts
    for e in (row.data.get("starts") or {}).values():
        if not isinstance(e, dict) or e.get("missed") and not e.get("retried") or rows is None:
            continue
        at, by = (e["retried"], rows.every_min) if e.get("retried") else (e["since"], rows.within_min)
        if now - datetime.fromisoformat(at) <= timedelta(minutes=by):
            return f"a run of {e.get('name') or 'its agent'} is expected since {datetime.fromisoformat(at):%H:%M} UTC"
    return None


def repeats_held(ledger: Ledger) -> set[str]:
    """The keys of the requests lifecycle.yml `repeats` holds open for their class's quiet days (core.repeats
    `held_quiet`)."""
    from mandately.core import repeats     # it reads this module
    return set(repeats.held_quiet(ledger))


def _slots(policy: PolicySet, ledger: Ledger, now: datetime) -> Finding | None:
    """The requests that held their slot past selection.yml `params.slot_limit_h` with no run on their family and work
    in it that can go on (module docstring, `slots`). A request whose family waits on something named is left out: with
    open issues under it, each of them is held so in turn, at every level; with none, its own wait holds it
    (`_named_wait`). A held issue's `waits.holds` reaches the issues under it (core.waits `above_waits`). Without the
    key, None."""
    held = [(since, rid, family) for since, rid, family, run in _slot_holds(policy, ledger, now) if not run]
    if not held:
        return None
    hours = policy.selection["params"]["slot_limit_h"]
    held.sort(key=lambda x: (x[0], x[1]))
    return Finding("slots", len(held), [rid for _, rid, _ in held], at=held[0][0],
                   data={"limit_h": hours, "slots": [{"row": rid, "since": since.isoformat(),
                                                      "hours": int((now - since).total_seconds() // 3600),
                                                      "family": family} for since, rid, family in held],
                         FACTS: {rid: {"moved": moved({rid.removeprefix("board:"), *(k["key"] for k in family)},
                                                      ledger)} for _, rid, family in held}})


def moved(keys: set[str], ledger: Ledger) -> str:
    """What Mandately itself last did on the work of issues `keys`, since the last agent's run on it ended: a record of
    its own on one of them, on a change of theirs or on the repeat that stands for one (core.repeats), as one sentence
    that opens with a space, or "" (the `moved` a `slots` heal's text names, heals.yml). The event that left the family
    idle, so the one woken acts on it instead of reading the thread for it (STK-5802: the Conductor's wakes on STK-5136
    and STK-5171 named none, and each run read the whole thread to find a repeat's reopen and a box FAIL)."""
    keys = {k.upper() for k in keys}
    ended = max((r.closed for r in peek(ledger, "run") if r.closed is not None and metrics.run_issue(r) in keys),
                default=None)
    ids = [f"board:{k}" for k in keys] + \
        [r.id for r in peek(ledger, "land") if any(x.removeprefix("board:").upper() in keys for x in r.refs)] + \
        [r.id for r in peek(ledger, "repeat") if str(r.data.get("issue") or "").upper() in keys]
    last = max((t for rid in ids for t in ledger.transitions(rid, since=ended)
                if t.actor == BOT.id and t.reason and (ended is None or t.at > ended)),
               key=lambda t: t.at, default=None)
    if last is None:
        return ""
    said = last.reason.split("\n")[0].strip().rstrip(".")
    said = said if len(said) <= 200 else said[:200].rsplit(" ", 1)[0].rstrip(",;:")
    return f" Mandately's last move on it ({last.at:%H:%M} UTC on {last.at.day} {last.at:%B}, `{last.rule}`): {said}."


# the kinds whose check leaves a subject out while a run goes on its work: the subjects it leaves out so (`_run_keeps`);
# `slots`, the requests it leaves out only because a run goes on their family
RUN_KEEPS = {"slots": lambda policy, ledger, now: {rid for _, rid, _, run in _slot_holds(policy, ledger, now) if run}}


def _slot_holds(policy: PolicySet, ledger: Ledger, now: datetime) -> list[tuple[datetime, str, list, bool]]:
    """Each request `_slots` reads as holding its slot idle, a run on its family or not: (since, its row, its family,
    whether a run goes on it)."""
    from mandately.core import dispatch     # dispatch reaches core.notify, which reads this module: read at the call
    hours = ((policy.selection or {}).get("params") or {}).get("slot_limit_h")
    if not hours:
        return []
    under: dict[str, list] = {}             # by issue key: the open issues right under it, steps included
    for r in [*ledger.rows(kind="request"), *ledger.rows(kind="step")]:
        on = str(r.data.get("parent") or "") if r.kind == "request" else \
            next((x.removeprefix("board:") for x in r.refs if x.startswith("board:")), "")
        if r.closed is None and on and r.id.startswith("board:"):
            under.setdefault(on.upper(), []).append(r)
    running = {metrics.run_issue(r) for r in ledger.rows(kind="run", open_only=True) if r.closed is None}
    asked = [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "open"]
    today, holds, gates = now.date().isoformat(), {}, {}

    def named(r) -> str | None:
        if r.id not in holds:
            holds[r.id] = _named_wait(r, asked, policy, ledger, today, now=now, gates=gates)
        return holds[r.id]

    def stuck(r, seen: frozenset) -> bool:     # an open issue under it can go on; with none, nothing named holds it
        kids = [k for k in under.get(r.id.removeprefix("board:").upper(), []) if k.id not in seen]
        return any(stuck(k, seen | {k.id}) for k in kids) if kids else not named(r)
    held = []
    for req in ledger.rows(kind="request"):
        adm = req.data.get("admission") or {}
        if not dispatch.holds_slot(req, ledger) or adm.get("verdict") != "admit" or not adm.get("at"):
            continue
        since = datetime.fromisoformat(adm["at"])
        if now - since <= timedelta(hours=hours):
            continue
        key, family, todo = req.id.removeprefix("board:").upper(), [], [req.id.removeprefix("board:").upper()]
        while todo:                         # every open issue under it, nearest first
            for k in under.get(todo.pop(0), []):
                if all(k.id != f.id for f in family):
                    family.append(k)
                    todo.append(k.id.removeprefix("board:").upper())
        if not stuck(req, frozenset({req.id})):
            continue
        held.append((since, req.id, [{"key": k.id.removeprefix("board:"), "state": k.state,
                                      **({"holds": named(k)} if named(k) else {})} for k in family],
                     bool(running & {key, *(k.id.removeprefix("board:").upper() for k in family)})))
    return held


def _idle_with_work(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None,
                    got: list | None) -> Finding | None:
    """The agents idle with work (core.idle `read`): a free slot, no live run, and work nothing a person set holds.
    Without the register, None."""
    from mandately.core import idle
    if register is None:
        return None
    found = [i for i in (idle.read(policy, ledger, now, register) if got is None else got) if i.work]
    return Finding("idle_with_work", len(found), [i.subject for i in found],
                   data={"agents": [{"row": i.subject, "agent": i.agent, "role": i.role, "work": i.work,
                                     "slots": i.slots, "held": i.held} for i in found],
                         FACTS: {i.subject: {"role": i.role, "why": i.why(), "slots": [s["key"] for s in i.slots]}
                                 for i in found}}) if found else None


PASSING = ("quiet", "run", "ask")       # what holds a close for a while only, its quiet time and an agent's run, or
#                                         asks its person already: an open ask (STK-4766, module doc)
# the facts a kind gives each subject that a heal's text may name (core.policy `_heal`)
TEXT_FACTS = {"machine_held": ("work", "state", "holds"),
              "slots": ("moved",),
              "stuck": ("blocks",),
              "unclear": ("lacks",),
              "finished_open": ("holds",),
              "failed_steps": ("step", "request", "command", "exit", "expected"),
              "dated_waits": ("dates",)}
PERSON_HOLDS = ("step", "ask")          # what holds a close on a person: their open step, an open ask (`machine_held`)
UNPASSED, REVIEW = "unpassed", "review"     # what a `machine_held` finding of work in review that no change names
#                                         holds, its `held` fact: no review passed it with nothing to land (core.review
#                                         `standing`); or else, quiet with no open change, its review (STK-5240)
NO_PASS = ("no change names it, and no review passed it with nothing to land: pass it with nothing to land, or send "
           "it back")


def _finished_open(policy: PolicySet, ledger: Ledger, now: datetime) -> Finding | None:
    """Released requests whose items are all closed and whose close something holds (module docstring)."""
    from mandately.core import asks, closing    # closing reaches core.dispatch, which reaches this module
    ix, held = closing._Index(policy, ledger, now), []
    for key, row in ix.issues.items():
        kids = ix.kids.get(key, [])
        if row.closed is not None or row.kind != "request" or not kids or any(k.closed is None for k in kids) or \
                not any(k.state == closing.done_state(k, policy) for k in kids) or checks.standing(row, policy) or \
                asks.is_issue(row, policy) or ix.released_at(row) is None or \
                set(closing.left(row, ix)) - set(closing.BY_ITEMS) or closing.due(row, policy, ledger, ix):
            continue
        since, why = max(k.closed for k in kids), closing.holds(row, ix)
        back = closing.reopened_at(row, policy, ledger)
        if why and all(name in PASSING for name, _ in why) or back is not None and back > since:
            continue                            # it passes by itself, or a person moved it back after its last item
        if not why and ix.landed(key):
            continue
        held.append((since, row.id, [text for _, text in why] or ["no change of it or under it merged"]))
    if not held:
        return None
    held.sort(key=lambda x: (x[0], x[1]))
    return Finding("finished_open", len(held), [rid for _, rid, _ in held], at=held[0][0],
                   data={"held": [{"row": rid, "since": since.isoformat(), "holds": why}
                                  for since, rid, why in held],     # what a heal's text names (heals.yml)
                         FACTS: {rid: {"holds": f"Its close waits on this: {'; '.join(why)}."} for _, rid, why in held}})


def _cracks(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None) -> Finding | None:
    if register is None:
        return None
    found = [c for c in cracks.find(policy, ledger, now, register) if c.case in cracks.OWN]
    return Finding("cracks", len(found), [f"board:{c.issue}" for c in found], at=found[0].since,
                   data={"cracks": [{"issue": c.issue, "why": c.why} for c in found]}) if found else None


def _dated_after(policy: PolicySet, ledger: Ledger) -> Finding | None:
    dated = sorted(((r.opened, r.id, ds) for r in ledger.rows(kind="request", open_only=True)
                    if r.closed is None and (ds := checks.dates_of(r, policy))), key=lambda x: (x[0], x[1]))
    return Finding("dated_after", len(dated), [rid for _, rid, _ in dated],
                   data={"items": [{"row": rid, "dates": ds} for _, rid, ds in dated]}) if dated else None


def _unclear(policy: PolicySet, ledger: Ledger, now: datetime, named: set[str]) -> Finding | None:
    """Open work nothing names a mover for (module doc), that no other finding names (`named`), quiet for lifecycle.yml
    `cracks.after_min`, oldest quiet first; each item says what it lacks, which the heal's text names (`lacks`)."""
    from mandately.core import needs_you            # it reaches core.dispatch, which reaches this module
    issues = peek(ledger, "request")
    work = [r for r in issues if r.closed is None and r.id.startswith("board:") and r.id not in named and
            r.data.get("route") and now - r.updated >= policy.crack_after and
            intake.kind_of(r) in ("request", "item", "host")]   # one intake never routed is a crack (`unrouted`)
    if not work:
        return None
    running = {metrics.run_issue(r) for r in peek(ledger, "run") if r.closed is None}
    asked = {x for a in ledger.rows(kind="ask", open_only=True) if a.closed is None for x in a.refs}
    stepped = {x.removeprefix("board:").upper() for s in peek(ledger, "step") if s.closed is None for x in s.refs}
    never = _standing(policy) | {str(control.at_issue(ledger) or "").upper()}
    changes = needs_you.changing(policy, ledger)
    kids: dict[str, list[Row]] = {}
    for r in issues:
        if r.data.get("parent"):
            kids.setdefault(str(r.data["parent"]).upper(), []).append(r)
    today, items = now.date().isoformat(), []
    for r in sorted(work, key=lambda r: (r.updated, r.id)):
        key, route, host = _key(r), r.data.get("route") or {}, intake.kind_of(r) == "host"
        if key in running | stepped | never | changes or r.data.get("assignee_type") or \
                route.get("start") == "standing" or _tree(r, ledger, kids) & asked:
            continue                                # a run, a holder, a person's step or ask, an open change, or work
            #                                         that never ends
        if host and needs_you.held(r, policy, ledger, now):
            continue                                # the session that took it holds it (lifecycle.yml `session_min`)
        if not host and (intake.released(r, policy, ledger) or route.get("start") in ("release", "review", "alone")):
            continue                                # dispatch gives it out, or a person's release starts it
        if host and not needs_you.taken(r.id, policy, ledger):
            continue                                # the owner's, until a session takes it (core.needs_you `hosts`)
        w = checks.wait_of(r, policy, ledger, today)
        if w is not None and (w.issues or w.days or w.people):
            continue                                # it waits on a day, an issue or a person its marks name
        lacks = ("A host session took it, and nobody holds it now" if host else "Nobody holds it, and nothing gives "
                 "it out") + (f"; its wait names no day, issue or person: {w.text}" if w is not None and w.text else
                              "; it names nothing it waits on")
        items.append({"row": r.id, "since": r.updated.isoformat(), "lacks": lacks + "."})
    return _found("unclear", items, facts={i["row"]: {"lacks": i["lacks"]} for i in items})


# --- whether the work flows (STK-4541) --------------------------------------------------------------------------------
def _flow(policy: PolicySet, ledger: Ledger, now: datetime, since: datetime, named: set[str],
          register: list[Role] | None = None) -> list[Finding | None]:
    """The checks from `own_item_waits` to `agents_differ` (module doc), in KINDS order, over the open work now.
    `named`: the work a finding before them names (`machine_held` leaves it out); `register`: the team's roles, None
    when not read."""
    issues = peek(ledger, "request")
    kids: dict[str, list[Row]] = {}         # by an issue's key: the issues right under it, open or not
    for r in issues:
        if r.data.get("parent"):
            kids.setdefault(str(r.data["parent"]).upper(), []).append(r)
    work = [r for r in issues if r.closed is None]
    today = checks.instant(now)             # a wait on a time holds until it, as dispatch reads it (STK-5555)
    stuck = _stuck_work(policy, ledger, now, work)
    held = _machine_held(policy, ledger, now, named | {i["row"] for i in stuck}, kids, stuck, register)
    return [_found("own_item_waits", [{"row": r.id, "items": own} for r in work
                                      if (own := _own_items(r, policy, kids))]),
            _stale_waits(policy, ledger, work, kids, today),
            _dated_waits(policy, ledger, work, today), _freed_waits(work, now),
            _found("stuck", stuck, facts={i["row"]: {"blocks": f"It cannot close: {'; '.join(i['blocks'])}."}
                                          for i in stuck}), _unreleased(policy, ledger, work, now),
            _twins(policy, ledger, work),
            _found("standing_closed", [{"row": r.id, "state": r.state} for k in sorted(_standing(policy))   # closed
                                       if (r := ledger.get(f"board:{k}")) is not None and r.closed]),
            _blocked_unasked(policy, ledger, work, kids, now), held, _asked_again(ledger), _ask_issues(ledger, now),
            _stale_asks(ledger, now), _stale_steps(ledger, now), _failed_steps(ledger), _idle_wakes(ledger, since, now),
            _unfound(ledger, work), _untaken_words(ledger, now), _unpushed_lands(work), _agents_differ(ledger)]


def _found(kind: str, items: list[dict], at: datetime | None = None, facts: dict | None = None,
           what: dict | None = None) -> Finding | None:
    """A finding of `kind` with one unit per item (its `row`), or None when there is none; `facts`, what a heal reads
    of each subject (FACTS), by its row; `what`, what it found on each subject (WHAT), by its row."""
    if not items:
        return None
    return Finding(kind, len(items), [i["row"] for i in items], at,
                   {"items": items, **({FACTS: facts} if facts else {}), **({WHAT: what} if what else {})})


def _key(row: Row) -> str:
    return row.id.removeprefix("board:").upper()


def _named(words: str) -> list[str]:
    """The issue keys `words` name, in order, each once."""
    return list(dict.fromkeys(checks.ISSUE.findall(words.upper())))


def _tree(row: Row, ledger: Ledger, kids: dict[str, list[Row]]) -> set[str]:
    """The rows of the work's whole lineage: its top issue (core.engine `lineage`) and every issue under that."""
    top = engine.lineage(row.id, row.data.get("parent"), ledger)[-1]
    return {top, *(k.id for k in selection.below(kids, top.removeprefix("board:").upper(), _key).values())}


def _standing(policy: PolicySet) -> set[str]:
    """The keys of the standing issues: selection.yml `params.standing`, and each classes.yml `standing` row that names
    an issue (core.policy `Standing.issue`)."""
    return {str(k).upper() for k in ((policy.selection or {}).get("params") or {}).get("standing") or []} | \
        {s.issue.upper() for s in policy.standing if s.issue}


def _own_items(row: Row, policy: PolicySet, kids: dict[str, list[Row]]) -> list[str]:
    """The open issues under the work that its person's wait names (core.waits `person_words`), less an open ask its
    `after` holds: the work waits after the ask (core.waits `after_left`), the ask on the person it asked, and the
    wait's words naming the two are context. STK-5141 and STK-5129 each waited on a person's reply to their own open
    ask; `after own` put the ask in their `after` and left the mark, which named the person, so the next pass found it
    again and the doctor sorted it `wait` by hand (STK-5206). A person's step is a row of its own kind, never in `kids`."""
    below, after = selection.below(kids, _key(row), _key), set(_named(checks.after_of(row, policy)))
    return [k for k in _named(waits.person_words(row, policy)) if k in below and below[k].closed is None
            and not (k in after and intake.kind_of(below[k]) == "ask")]


def _stale_waits(policy: PolicySet, ledger: Ledger, work: list[Row], kids: dict[str, list[Row]],
                 today: str = "") -> Finding | None:
    """A person's wait whose reason ended while its words stand: every issue it names closed and its words name no
    reason of their own, a person or an agent of people.yml, or a day to come (core.waits `_ended`, as dispatch reads
    it), or a person it names acted on the work since it was written (`_written`). An act is a word of theirs that took
    effect (`proceed`). Where a `wait.replied` reaction wakes the work's owner to read a reply, a comment of theirs is no
    act: it is the owner's to read, woken by that reaction or by the comment's own mention of it (core.intake
    `_mentions_woken`), and an edit of it is the same comment, and the owner moves the work on or leaves it waiting
    (STK-5803: on 2026-12-10 a person's replies on STK-5263, STK-5298 and STK-5169 woke the Conductor, and in the same
    pass this took the wait off before it read them, so each wait was written again). With no such reaction nobody
    reads a reply, and any comment of theirs is the act. Ported from a team's previous system, where a reply woke its
    Conductor, unless it mentioned it already, and never cleared the wait (the control plane's cp/intake.py:739
    `person_wait`, :1433-1437 `person_wait_reply`).
    Only work routed a request, an item or host-session work (core.waits `replied_on`): an ask's own issue, whose wait
    names the person asked, and a step wait on that person until they answer. Each item's wait words are its `what`
    (WHAT): a later spell on other words is a new wait, not this heal come back (core.metrics `heal_holds`)."""
    woken, items = any(x.on == "wait.replied" for x in policy.reactions), []
    for r in work:
        words = waits.person_words(r, policy) if intake.kind_of(r) in ("request", "item", "host") else ""
        if not words or _own_items(r, policy, kids):
            continue                            # `own_item_waits` names it
        named, since = {policy.person(p) for p in checks._people(words, policy)}, _written(r, words, ledger)
        acted = next((t for t in ledger.transitions(r.id) if t.at > since and t.actor_type == "person"
                      and policy.person(t.actor) in named and (t.verdict == "proceed" or not woken)), None)
        if waits._ended(words, policy, ledger, today=today):
            items.append({"row": r.id, "closed": _named(words)})
        elif acted is not None:
            items.append({"row": r.id, "acted": policy.person(acted.actor), "at": acted.at.isoformat()})
    return _found("stale_waits", items,
                  what={i["row"]: waits.person_words(ledger.get(i["row"]), policy) for i in items})


def _written(row: Row, words: str, ledger: Ledger) -> datetime:
    """When the person's wait `words` on `row` was written: its `wait_since` (core.intake `_waited`), else the work's
    filing, and never before an issue its words name was filed, as they could not name it before. The board sends an
    issue's metadata as it is when read with every event of the window it reads (Multica keeps a metadata set only in
    `updated_at`, adapters/multica.py `_issue_events`), so `_waited` dates a wait at the window's first event, which can
    come before the ask the wait names, filed in the same run, and before the reply that run answered. Until STK-5803
    that read as a wait naming an issue filed after it, or one its person acted on since: on 2026-12-13 STK-5638's
    wait on its open ask STK-5673 was taken off 2 minutes after it was written, and on 2026-12-14 STK-5301's on
    STK-5693."""
    return max([datetime.fromisoformat(row.data[waits.SINCE]) if row.data.get(waits.SINCE) else row.opened,
                *(x.opened for k in _named(words) if (x := ledger.get(f"board:{k}")) is not None)])


def _dated_waits(policy: PolicySet, ledger: Ledger, work: list[Row], today: str) -> Finding | None:
    """A person's wait whose words hold a day to come, ISO or in prose, that no open work holds (core.waits `dated`):
    it is read as a wait on the person, not on the day, until it opens with the day. Its days are a heal's `{dates}`
    (TEXT_FACTS): the default pack's `set date` opens the wait with its one day, and a wait it cannot so heal wakes the
    Conductor naming them (STK-5145)."""
    asked = checks.asked(policy, ledger)
    items = [{"row": r.id, "dates": days} for r in work if (days := waits.dated(r, policy, ledger, today, asked))]
    return _found("dated_waits", items, facts={i["row"]: {"dates": and_list(i["dates"])} for i in items})


# an admission's verdicts that are a row of the rules holding a request back (selection.yml `admit`): `block` (a full
# WIP, a higher class waiting, a closed window, the squad not in run), `hold` (the harness share), `skip` (expedite's)
HELD_BACK = ("block", "hold", "skip")


def _freed_waits(work: list[Row], now: datetime) -> Finding | None:
    """A request that gave its slot up (core.dispatch `freed`) whose wait ended with work an agent can take, and that
    has taken no slot back past SETTLE: what the pass recorded on its row (`data.freed.back`, core.dispatch
    `_keep_freed`), so the finding and the slot read the same thing and no lineage is read again here (STK-4745). Not
    while the admission's last word on it is a row that holds it back (HELD_BACK): STK-4844 on 2026-12-04 and STK-5032
    on 12-06 each asked for a slot back while every slot was held by work going, which is the WIP doing its job, and
    the heal of then could free none, so each went on to the doctor and the two filed STK-5037 (lifecycle.yml `repeats`).
    Its `why` is the admission's last word on it."""
    return _found("freed_waits", [
        {"row": r.id, "since": f["back"], "why": (r.data.get("admission") or {}).get("why")} for r in work
        if (f := r.data.get("freed") or {}).get("back") and now - datetime.fromisoformat(f["back"]) > SETTLE
        and (r.data.get("admission") or {}).get("verdict") not in HELD_BACK])


def _stuck_work(policy: PolicySet, ledger: Ledger, now: datetime, work: list[Row]) -> list[dict]:
    """The open requests and items that would not close if every wait they name ended (module docstring, `stuck`),
    each with what blocks it and since when; `_machine_held` adds its work that nothing named holds. A request held
    open for its class's quiet days (core.repeats `held_quiet`) is none: core.repeats closes it."""
    from mandately.core import asks, closing, repeats   # each reaches core.dispatch or this module: read at the call
    ix, items, quiet = closing._Index(policy, ledger, now), [], repeats.held_quiet(ledger)
    for r in work:
        key = _key(r)
        if intake.kind_of(r) not in ("request", "item") or checks.standing(r, policy) or asks.is_issue(r, policy) or \
                key in quiet:
            continue
        if up := waits.on_itself(r, policy, ledger):
            items.append({"row": r.id, "since": r.data.get(waits.SINCE) or r.opened.isoformat(), "blocks": [
                f"its wait names {and_list(up)}, itself or work above it, open while it is, so Mandately reads "
                "that wait as nothing: take it out"]})
        elif ix.lands.get(key) and ix.landed(key) and not r.data.get("held") and \
                not set(closing.left(r, ix)) - set(closing.BY_ITEMS) and not closing.due(r, policy, ledger, ix, []):
            got = closing.quiet_from(r, ix)     # from the end of its quiet time, never work a person moved back since
            since = got[0] + policy.landing_quiet if got else r.updated
            by_items = closing.left(r, ix) and not closing.alone(r, ix)
            if (closing.reopened_at(r, policy, ledger) or since) <= since:
                items.append({"row": r.id, "since": since.isoformat(), "blocks": [
                    "its work landed and nothing holds its close, but no rule closes it: " + (
                        _own_change(r, ix) if not by_items else "it closes by its items, and none of them is done"
                        if not any(k.state == closing.done_state(k, policy) for k in ix.kids.get(key, ())) else
                        "it closes by its items once its own change lands after its plan named it")]})
    return items


def _own_change(row: Row, ix) -> str:
    """Why the merged changes of work its own change closes did not close it, as core.closing `due` reads them: none
    counts for it (`_Index.closes`), none carries a commit the Reviewer passed (`_passed`) where its close needs one
    (`left` holds, as on work with nothing to close by, `alone`), each merged before its plan named it, or else no
    rule took the change. Before STK-5391 the second was said of every such row, unread: STK-5303's landed change
    carried its pass."""
    from mandately.core import closing, plans     # core.closing reaches this module: read at the call
    merged = [x for x in ix.lands.get(_key(row), ()) if ix.closes(x, row)]
    passed = any(closing._passed(x, row) for x in merged)
    if not merged:
        return "its own change closes it, and none of its merged changes counts for it"
    if closing.left(row, ix) and not passed:
        return "its own change closes it, and none that counts carries a commit the Reviewer passed on it"
    at = plans.self_planned_at(row, ix.ledger) if plans.names_itself(row) else None
    if not any(closing._since(x, at, ix) for x in merged):
        return "its own change closes it, and each of its changes merged before its plan named it"
    return f"its own change closes it, and its {'passed ' if passed else ''}change merged"


def _unreleased(policy: PolicySet, ledger: Ledger, work: list[Row], now: datetime) -> Finding | None:
    """Requests and items that nobody released (core.intake `released`) and an agent or the squad holds, or nobody
    holds in the state the board's `todo` means, once quiet for SETTLE: unless a `draft` gave them to the Planner
    (core.plans `drafting`), or they are standing issues."""
    from mandately.core import plans
    todo, standing = policy.state_for("todo") or "todo", _standing(policy)
    items = []
    for r in work:
        holder = r.data.get("assignee_type") or None
        if (holder in ("agent", "squad") or holder is None and r.state == todo) and r.data.get("route") and \
                intake.kind_of(r) in ("request", "item") and now - r.updated >= SETTLE and \
                _key(r) not in standing and not plans.drafting(r) and not intake.released(r, policy, ledger):
            items.append({"row": r.id, "holder": holder or "nobody"})
    return _found("unreleased_work", items)


def _twins(policy: PolicySet, ledger: Ledger, work: list[Row]) -> Finding | None:
    """Requests whose admission named open work they read like (core.twins), while both stay open and nothing tells
    them apart now (`told_apart`: a signature set or read since, STK-4972)."""
    from mandately.core import twins
    items, seen = [], set()
    for r in work:
        for k in (r.data.get(twins.KEY) or {}).get("keys") or []:
            other = ledger.get(f"board:{k}")
            if other is not None and other.closed is None and frozenset((r.id, other.id)) not in seen \
                    and twins.told_apart(r, other, ledger, policy) is None:
                seen.add(frozenset((r.id, other.id)))
                items.append({"row": r.id, "twin": other.id})
    return _found("twins", items)


def _blocked_unasked(policy: PolicySet, ledger: Ledger, work: list[Row], kids: dict[str, list[Row]],
                     now: datetime) -> Finding | None:
    """Work an agent or the squad holds in the state the board's `blocked` means, for longer than BLOCKED_AFTER, with
    no open ask anywhere in its lineage (`_tree`) or in the lineage of an issue its `after` names, and no day, park or
    person's wait that holds it (core.waits, BLOCKED_HOLDS: an open `after` widens where an ask counts, as it did in
    the control plane, and holds nothing here). The state is the one the engine moves it to: where `board_status` maps
    no `blocked`, the board's own word (core.engine `_next_state`)."""
    state = policy.state_for("blocked") or "blocked"
    asked = {x for a in ledger.rows(kind="ask", open_only=True) if a.closed is None for x in a.refs}
    items = []
    for r in (r for r in work if r.state == state and r.data.get("assignee_type") in ("agent", "squad")):
        entered = timeouts.entering(r, ledger)
        since = entered.at if entered else r.opened
        if now - since < BLOCKED_AFTER or waits.held(r, policy, ledger, checks.instant(now), BLOCKED_HOLDS):
            continue
        family = _tree(r, ledger, kids)
        for k in _named(checks.after_of(r, policy)):
            if (x := ledger.get(f"board:{k}")) is not None:
                family |= _tree(x, ledger, kids)
        if not family & asked:
            items.append({"row": r.id, "since": since.isoformat()})
    return _found("blocked_unasked", items)


def _no_person(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Does no person move the work in the state it is in? Its `owner` is `assignee` while an agent, the squad or nobody
    holds it, or `reviewer`, the review agents; or it hands the wait to a person (`owner`, or a role a person holds:
    core.timeouts `person_word`) and no person's Inbox lists the work (core.timeouts `on_a_person`: STK-3669, STK-3670
    and STK-4538 sat released in the state that waits for a `release`, found by nothing); or it is in the state
    lifecycle.yml `merged` moves it to, whoever owns that, which the close on landing ends (core.closing)."""
    word = timeouts._word(row, policy)
    return row.state in policy.merged_to.values() or \
        (word in ("assignee", "reviewer") or timeouts.person_word(word, policy)) and \
        not timeouts.on_a_person(row, policy, ledger)


def _machine_held(policy: PolicySet, ledger: Ledger, now: datetime, named: set[str],
                  kids: dict[str, list[Row]], stuck: list[dict], register: list[Role] | None = None) -> Finding | None:
    """Open work in a state no person moves (`_no_person`), MACHINE_AFTER past its `timeout_h` there, or past the time
    it last moved without one, that no finding before names (`named`); and a deploy still `riding` so long (the
    shipper's state, core.shipper RIDING). Work an agent or the squad holds in the state the board's `in_review` means
    is named once quiet for lifecycle.yml `cracks.after_min` when no open change names it: nothing moves it to done.
    Work last moved when it entered its state, a run on it ended, an issue or a person's step under it closed, an
    issue its `after` names was met (`_after_met_at`), a hold of its time limit lifted or Mandately woke someone on it
    or moved it (a hand-in's wake, late while a seat sat out a limit, or a send-back whose move the board has not
    echoed yet), the latest of them; work that landed (core.closing `_Index.landed`) whose close only its quiet time
    holds (PASSING), from when that ends (core.closing `quiet_from`). Work that landed whose close something
    else holds carries what holds it (`holds`, core.closing `holds`); its facts give the heal's text `{work}`, `{state}`
    and `{holds}`. Work in review that no change names, whose reviewer's run since the hand-in ended with no pass with
    nothing to land and no send-back (core.review `unpassed`), holds UNPASSED, in its facts only (`held`, which the
    heal's `held` fact reads where no merge wrote one), so the `machine_held` heal asks the Conductor to pass it so or
    send it back (STK-5124: STK-5010 and STK-5121 got no heal, "No rule names what holds it."); review work quiet
    with no open change and no hold whose review is still to come (no reviewer's run since the hand-in, no send-back,
    no pass standing) holds REVIEW, so the same heal asks the Conductor to review it or send it back, unless a time
    limit of its state reads it (lifecycle.yml `limits`, core.timeouts `first_wake`), which wakes whom it names, or its
    head carries files outside it (core.reactions STRAYS), which its worker puts back first. Work of the board that
    nothing it names holds and no time limit of its state reads, 6 hours past its limit, goes to `stuck` instead, onto
    its
    items (`stuck`); a deploy says it has not come back (STK-5240). Left out: the state the board's `blocked` means (`blocked_unasked`), work with an open issue or a
    person's step under it (by the step's `board:` ref, as `_slot_holds` reads it), work that landed whose close a
    person's step or ask holds (PERSON_HOLDS), work with a run going, work something named holds as `slots` reads it
    (`_named_wait`: a wait of
    lifecycle.yml, such as a change's `land_after` day, or a change waiting for a person's look or go, asked), an ask's
    issue, a step and host-session work, which wait on a person, a request held open for its class's quiet days, which
    core.repeats closes (`held_quiet`), and the control issue, standing issues and standing work, which never end."""
    from mandately.core import closing, repeats, timeouts   # each reaches core.dispatch or this module
    blocked, review, gates = policy.state_for("blocked") or "blocked", policy.state_for("in_review") or "in_review", \
        {}                                  # `gates`: dispatch's levers and planned items, read once (`_held_back`)
    held_work = [r for r in ledger.rows(kind="request", open_only=True) if r.closed is None and r.id not in named and
                 r.state != blocked and _no_person(r, policy, ledger)]
    items: list[dict] = []
    review_of: dict[str, bool | None] = {}  # quiet review work's read (core.review `unpassed`): held UNPASSED, or
    #                                         REVIEW while its review is still to come, in the finding's facts only
    causes: dict[str, str] = {}             # each row's class (`held_by`)
    if held_work:
        today = checks.instant(now)         # as the time limits read a wait (STK-5555)
        running, ended = set(), {}
        for run in peek(ledger, "run"):
            if run.closed is None:
                running.add(metrics.run_issue(run))
            elif run.closed > ended.get(metrics.run_issue(run), run.closed - timedelta(seconds=1)):
                ended[metrics.run_issue(run)] = run.closed
        changes: dict[str, list[Row]] = {}     # each issue's changes, as core.waits `changes` reads them
        for c in peek(ledger, "land"):
            for k in metrics.change_issues(c):
                changes.setdefault(k, []).append(c)
        changing = {k for k, cs in changes.items() if any(c.closed is None for c in cs)}
        asked = [a for a in ledger.rows(kind="ask", open_only=True) if a.closed is None]
        never = _standing(policy) | {str(control.at_issue(ledger) or "").upper()} | set(repeats.held_quiet(ledger))
        steps: dict[str, list[Row]] = {}       # a person's steps, by the issue their `board:` ref names, as `_slots`
        for s in peek(ledger, "step"):
            if on := next((x.removeprefix("board:").upper() for x in s.refs if x.startswith("board:")), ""):
                steps.setdefault(on, []).append(s)
        quiet_holds = any(h["then"] == "quiet" for h in policy.landing_holds)
        ix = None
        for r in held_work:
            key, below = _key(r), list(selection.below(kids, _key(r), _key).values())
            below += [s for k in (key, *(_key(b) for b in below)) for s in steps.get(k, ())]
            if intake.kind_of(r) not in ("request", "item") or key in running | never or \
                    (r.data.get("route") or {}).get("start") == "standing" or any(k.closed is None for k in below):
                continue
            since = max([_entered(r, ledger), *([ended[key]] if key in ended else []),
                         *(k.closed for k in below if k.closed is not None), *_after_met_at(r, policy, ledger, gates),
                         *(t.at for t in ledger.transitions(r.id) if t.actor == reactions.BOT.id and
                           t.reason.startswith(("Woke ", "Moved to `")))])     # a wake or a move Mandately made on it
            limit, holder = timedelta(hours=float((policy.states.get(r.state) or {}).get("timeout_h") or 0)), \
                r.data.get("assignee_type") in ("agent", "squad")
            if not (r.state == review and key not in changing and holder and now - since >= policy.crack_after or
                    now - since - limit >= MACHINE_AFTER) or \
                    _named_wait(r, asked, policy, ledger, today, changes, now, gates):
                continue
            why: list[tuple[str, str]] = []
            ix = ix or closing._Index(policy, ledger, now)
            landed = ix.landed(key)
            if landed:              # what holds the close of work that landed (core.closing `holds`)
                why = closing.holds(r, ix)
                if {name for name, _ in why} & set(PERSON_HOLDS):
                    continue                # a person's step or ask: it waits on them
                if quiet_holds and not {name for name, _ in why} - set(PASSING) and \
                        (got := closing.quiet_from(r, ix)) is not None:
                    since = max(since, got[0] + policy.landing_quiet)   # its quiet time ends by itself: from then
            quiet = r.state == review and key not in changing and holder and now - since >= policy.crack_after and \
                not (r.data.get(reactions.STRAYS) or {}).get("files")      # else its worker puts them back first
            if quiet and not why:           # its review left a read standing (UNPASSED), is to come (None) or acted
                review_of[r.id] = left_unpassed(r, policy, ledger) and not changes.get(key)
            if quiet or now - since - limit >= MACHINE_AFTER:
                items.append({"row": r.id, "state": r.state, "since": since.isoformat(),
                              **({"change": "none"} if quiet and now - since - limit < MACHINE_AFTER else {}),
                              **({"holds": [text for _, text in why]} if why else {})})
                causes[r.id] = held_by(r.kind, r.state, why, landed)
    limit = timedelta(hours=float((policy.ship_states.get(shipper.RIDING) or {}).get("timeout_h") or 0))
    items += [{"row": r.id, "state": r.state, "since": since.isoformat()} for r in ledger.rows(kind="ship", open_only=True)
              if r.closed is None and r.state == shipper.RIDING and
              now - (since := _entered(r, ledger)) - limit >= MACHINE_AFTER]
    limited = {i["row"] for i in items if i["row"].startswith("board:") and   # its state's limits wake on it
               timeouts.first_wake(ledger.get(i["row"]), policy)}
    stuck += [{"row": i["row"], "since": i["since"], "blocks": [f"nothing it names holds it, and it stood still in "
                                                                 f"`{i['state']}` with no run on it",
                                                                 *filter(None, [_held_back(ledger.get(i["row"]), policy,
                                                                        ledger, now, gates, register=register)])]}
              for i in items if i["row"].startswith("board:") and not {"holds", "change"} & set(i) and
              not review_of.get(i["row"]) and i["row"] not in limited]
    items = [i for i in items if not i["row"].startswith("board:") or {"holds", "change"} & set(i) or
             review_of.get(i["row"]) or i["row"] in limited]
    found = _found("machine_held", items)
    if found is not None:                   # what a heal's text names of each (heals.yml `machine_held`)
        found.data[FACTS] = {i["row"]: {"work": i["row"].removeprefix("board:") if
                                        i["row"].startswith("board:") else f"The deploy {i['row']}", "state": i["state"],
                                        "holds": f"Its close waits on this: {'; '.join(i['holds'])}." if i.get("holds")
                                        else f"Its close waits on this: {NO_PASS}." if review_of.get(i["row"])
                                        else "Its close waits on its review, with no open change: review it, or "
                                        "send it back." if i.get("change") else "Its deploy has not come back.",
                                        **({"held": [UNPASSED]} if review_of.get(i["row"]) else
                                           {"held": [REVIEW]} if review_of.get(i["row"], False) is None and
                                           i["row"] not in limited else {})}
                         for i in items}
        found.data[CAUSE] = {i["row"]: causes.get(i["row"]) or held_by("ship", i["state"], []) for i in items}
    return found


def held_by(kind: str, state: str, why: list[tuple[str, str]], landed: bool = False) -> str:
    """What holds a `machine_held` row of `kind` in `state`, as its class (core.repeats `class_of`): the lifecycle.yml
    `landing.holds` row that holds its close (`why`, core.closing `holds`); for work that `landed` with none, the
    catch-all row that says nothing holds it, `landing.holds.none`, though it stayed open; else its state's row, the part
    no rule moves it out of. STK-5238: STK-4936's work had landed and STK-5124's had no change, both in review; STK-5143
    was a third cause."""
    return f"{RULES}lifecycle.yml: " + (f"landing.holds.{why[0][0]}" if why else "landing.holds.none" if landed
                                        else f"{kind}.states.{state}")


def cause_of(kind: str, subject: str, ledger: Ledger, at: datetime) -> str:
    """What caused a spell of `kind` on `subject` found at `at` whose `seen` transition carries no cause, kept before
    its kind's detector gave one (STK-5238), read from the ledger where it can be: for `machine_held` the state its
    work was in then and whether a change for it or an issue under it had merged by then (`held_by`; no hold was
    recorded), for `main` its repository and check (`_main`), for `failed_jobs` its job, the spell's subject (STK-5636);
    "" for any other."""
    if kind == "failed_jobs":
        return subject
    row = ledger.get(subject) if kind in ("machine_held", "main") and subject else None
    if row is None:
        return ""
    if kind == "main":
        return _checked(row)
    went = [t for t in ledger.transitions(row.id) if t.at <= at and t.to_state]
    key = row.id.removeprefix("board:").upper()
    under = {key, *(r.id.removeprefix("board:").upper() for k in ("request", "build") for r in ledger.rows(kind=k)
                    if str(r.data.get("parent") or "").upper() == key)}
    landed = any(c.closed is not None and c.closed <= at and c.outcome != "closed" and metrics.change_issues(c) & under
                 for c in ledger.rows(kind="land"))
    return held_by(row.kind, max(went, key=lambda t: t.at).to_state if went else row.state, [], landed)


def _checked(row: Row) -> str:
    """A `main` row's cause: its repository and check, each run red on them one time the class came back."""
    return f"{row.data.get('repo')}: {row.data.get('check')}" if row.data.get("repo") else ""


def _entered(row: Row, ledger: Ledger) -> datetime:
    """When the row entered the state it is in (core.timeouts `entering`), or the last hold of its time limit there
    lifted (`timeout.lifted`) since; when it opened, without a record of either."""
    entered = timeouts.entering(row, ledger)
    at = entered.at if entered else row.opened
    return max([at, *(t.at for t in ledger.transitions(row.id) if t.rule == timeouts.LIFTED and t.at > at)])


def _asked_again(ledger: Ledger) -> Finding | None:
    """Open asks whose question (`_question`) a person answered on the same issue before they were asked, and open asks
    whose word and question are open on another issue too. A time limit's and an incident's asks (`_one_ask`) ask
    again by design, so they are left out."""
    rows = [a for a in peek(ledger, "ask") if _one_ask(a)[0] == "ask" and _question(a)[0]]

    def on(a: Row) -> tuple:
        return a.refs[0] if a.refs else a.id, _question(a)
    answered: dict[tuple, Row] = {}
    asking: dict[tuple, Row] = {}               # the first open ask of a word and a question, on any issue
    for a in sorted(rows, key=lambda a: (a.opened, a.id)):
        if a.closed is not None and a.data.get("by") and a.closed > getattr(answered.get(on(a)), "closed", a.opened):
            answered[on(a)] = a
        elif a.closed is None:
            asking.setdefault((str(a.data.get("needs") or a.owner or ""), _question(a)), a)
    items, asks = [], {}                        # the ask `close ask` reaches by hand (core.heals `close_ask`)
    for a in (a for a in rows if a.closed is None):
        word = str(a.data.get("needs") or a.owner or "")
        if (b := answered.get(on(a))) is not None and b.closed <= a.opened:
            items.append({"row": on(a)[0], "word": word, "reply": b.outcome, "by": b.data["by"],
                          "at": b.closed.isoformat()})
        elif (first := asking[(word, _question(a))]) is not a and on(first)[0] != on(a)[0]:
            items.append({"row": on(a)[0], "word": word, "also": on(first)[0]})
        else:
            continue
        asks.setdefault(on(a)[0], {"ask_row": a.id})
    return _found("asked_again", items, facts=asks)


def _ask_issues(ledger: Ledger, now: datetime) -> Finding | None:
    """An ask and its own issue out of step past SETTLE, which the pass that ends one ends the other in (core.inboxes):
    an ask over whose issue is open, with no other open ask on it, or an open ask whose issue closed."""
    rows = peek(ledger, "ask")
    asking = {str(a.data["child"]).upper() for a in rows if a.closed is None and a.data.get("child")}
    items, asks = [], {}                        # the ask a heal closes the issue of (core.heals `close_ask`)
    for a in rows:
        child = str(a.data.get("child") or "").upper()
        issue = ledger.get(f"board:{child}") if child else None
        if issue is None:
            continue
        if a.closed is not None and issue.closed is None and child not in asking and now - a.closed > SETTLE:
            items.append({"row": issue.id, "ask": "over", "on": a.refs[0] if a.refs else ""})
        elif a.closed is None and issue.closed is not None and now - issue.closed > SETTLE:
            items.append({"row": issue.id, "ask": "open", "on": a.refs[0] if a.refs else ""})
        else:
            continue
        asks.setdefault(issue.id, {"ask_row": a.id})
    return _found("ask_issues", items, facts=asks)


def _on_day(at: datetime) -> str:
    return f"{at:%H:%M} UTC on {at.day} {at:%B}"


PLACE = re.compile(r"^(?P<repo>\S+) \((?P<flow>[^()]+)\)$")    # a train's place, `<repo> (<w>)` (core.shipper)


def _stale_asks(ledger: Ledger, now: datetime) -> Finding | None:
    """Open asks to a person whose reason ended past SETTLE (module doc), each once, by the first reason that holds:
    the work it is about closed after it was raised, the change it waits on merged or closed, the commit it asks a
    person to land is carried by a change open or merged, or a departure's `ship` ask names nothing left to ship. An
    ask whose own issue closed is `ask_issues`'. Its facts are the ask and why, which `close ask` says as it ends it."""
    from mandately.core import lander           # it reads core.integrator, which reads this module
    lands = peek(ledger, "land")
    items, facts = [], {}
    for a in peek(ledger, "ask", open_only=True):
        child = ledger.get(f"board:{str(a.data['child']).upper()}") if a.data.get("child") else None
        if a.closed is not None or not asks.whom(a.data) or not a.refs or (child is not None and child.closed):
            continue                            # over, a role's ask, or `ask_issues`'
        on, work, change = a.refs[0].removeprefix("board:"), ledger.get(a.refs[0]), a.data.get("merges")
        land = ledger.get(f"git:{change}") if change else None
        held = lander.by_hand(asks.raised_by(a) or "")
        carried = next((c for c in lands if held and held[1].lower() in lander.heads_of(c)
                        and (c.closed is None or c.data.get("merged_sha"))), None) if held else None
        if work is not None and work.closed is not None and work.closed >= a.opened:
            ended, at, why = "closed", work.closed, f"{on} closed at {_on_day(work.closed)}"
        elif land is not None and land.closed is not None and land.closed >= a.opened:
            merged = bool(land.data.get("merged_sha"))
            ended, at = "change", land.closed
            why = f"{change} {'merged' if merged else 'closed'} at {_on_day(land.closed)}"
        elif carried is not None:
            ended, at = "carried", max(a.opened, carried.opened)
            why = f"{carried.id.removeprefix('git:')} carries {held[1][:7]}, so nobody needs to land it by hand"
        elif (left := _left_to_ship(a, lands, ledger)) is not None and not left[0]:
            ended, at = "train", max(a.opened, left[1])
            why = f"nothing it names is left to ship: {', '.join(a.data.get('named') or [])}"
        else:
            continue
        if now - at <= SETTLE:
            continue
        items.append({"row": a.id, "on": on, "ended": ended, "at": at.isoformat()})
        facts[a.id] = {"ask_row": a.id, "why": why}
    return _found("stale_asks", items, facts=facts)


def _left_to_ship(a: Row, lands: list[Row], ledger: Ledger) -> tuple[list[str], datetime] | None:
    """For a departure's `ship` ask: the requests that still have something to ship in one of its places, and the latest
    time one of the others was found to have nothing left there; None for any other ask, and for an ask whose places the
    ledger cannot tell apart. Each place (a train issue the ask names, `data.issues`) is read alone: the requests its
    own train issue names (core.shipper `_ticket` `members`), each with something left there while a change of it merged
    in the place's repository that no change reverted (`reverted_by_sha`, core.engine) and no successful deploy of THAT
    place shipped (`shipped.changes` of a `ship` row of its repository, by its workflow when it names one). A request
    two places ship (a team's production and app-release trains) is left until both shipped it, and one with a change
    only the other place deploys stays left there: never ended early. A request with no merged change on the ledger is
    left. A place whose train issue names no request on the ledger: the ask's own list (`named`) when it is the ask's
    one place, else None, as the ledger cannot tell which places a request needs. An ask with no train issue: a request
    is left until each of its changes was reverted, as no place's deploy can be read. Read from the ledger alone, as
    health reads no forge: the shipper's own reading (core.shipper `waiting`) also asks the forge which workflows a
    change's paths choose."""
    if a.data.get("asks_for") != "ship" or not a.data.get("departure") or not a.data.get("named"):
        return None
    named, issues = [str(k) for k in a.data["named"]], dict(a.data.get("issues") or {})
    wins = [r for r in peek(ledger, "ship") if r.data.get("state") == "success" or r.state == "success"]
    places: list[tuple[set[str], list[Row], list[str]]] = []    # (repositories, its deploys, requests), one a place
    for unit, key in issues.items():
        t, m = shipper._ticket(key, ledger) or {}, PLACE.match(str(unit))
        repo = t.get("repo") or (m["repo"] if m else str(unit))
        flow = t["flow"] if "flow" in t else m["flow"] if m else None
        members = [str(k) for k in t.get("members") or []]
        if not members and len(issues) > 1:
            return None                         # which of the requests this place needs is not on the ledger
        deploys = [w for w in wins if w.data.get("repo") == repo
                   and flow in (None, (w.data.get("shipped") or {}).get("workflow"))]
        places.append(({repo}, deploys, list(dict.fromkeys([*members, *(named if len(issues) == 1 else [])]))))
    if not places:                              # no train issue: only a revert is read
        places.append((set(a.data.get("pin") or {}), [], named))
    left, gone = [], a.opened
    for repos, deploys, names in places:
        for name in names:
            mine = [c for c in lands if c.data.get("merged_sha") and c.data.get("repo") in repos
                    and (shipper.request(c)[0] == name or c.id == f"git:{name}")]
            if not mine:
                left.append(name)               # no change of it on the ledger: nothing says it shipped
            for c in mine:
                reverted = bool(c.data.get("reverted_by_sha"))
                shipped = [w for w in deploys
                           if c.id.removeprefix("git:") in ((w.data.get("shipped") or {}).get("changes") or ())]
                if not reverted and not shipped:
                    left.append(name)
                    break
                gone = max([gone, c.updated if reverted else min(w.closed or w.updated for w in shipped)])
    return list(dict.fromkeys(left)), gone


def _stale_steps(ledger: Ledger, now: datetime) -> Finding | None:
    """A person's step filed while the work it is for was open, still open past SETTLE after that work closed. A step
    filed after its work closed is a later check, filed so on purpose."""
    items = []
    for s in ledger.rows(kind="step"):
        on = str(s.data.get("request") or s.data.get("blocks") or next(
            (x.removeprefix("board:") for x in s.refs if x.startswith("board:")), ""))
        work = ledger.get(f"board:{on.upper()}") if on and s.closed is None else None
        if work is not None and work.closed is not None and s.opened < work.closed and now - work.closed > SETTLE:
            items.append({"row": s.id, "for": work.id, "closed": work.closed.isoformat()})
    return _found("stale_steps", items)


def _failed_steps(ledger: Ledger) -> Finding | None:
    """Open steps whose last run did not work (core.steps `failures`) while their command is the one that ran, oldest
    failure first, each with its request, exit, whether the output held the expected text, when and on which runner;
    their facts are what a heal's text names (TEXT_FACTS), the command in a code block. No output: the runner keeps
    it on the person's machine (core.steps `ran`)."""
    from mandately.core import steps    # core.steps reads core.policy, which reads this module: read at the call
    items, facts = [], {}
    for key, m in sorted(steps.failures(ledger).items(), key=lambda kv: (kv[1]["at"], kv[0])):
        row = steps.step_row(ledger, key)
        if row is None or row.closed is not None or m.get("command") != steps.row_digest(row):
            continue
        request = str(row.data.get("request") or "").upper() or None
        items.append({"row": row.id, "request": request, "exit": m.get("exit"), "matched": m.get("matched"),
                      "at": m["at"].isoformat(), "runner": m.get("runner")})
        expected = row.data.get("expected")
        code = f"exit code {m['exit']}" if m.get("exit") is not None else "no exit code"
        lacked = ", and its output did not contain the expected text" if m.get("matched") is False else ""
        lacked += f", but {m['why']}" if m.get("why") and m.get("result") == "failed" else ""   # a file it sends back
        facts[row.id] = {"step": key, "request": request or "its work", "command": _block(row.data.get("command")),
                         "exit": code + lacked,
                         "expected": f"exit code 0 and `{expected}` in its output" if expected else "exit code 0"}
    found = _found("failed_steps", items)
    if found is not None:
        found.data[FACTS] = facts
    return found


def _block(text: str | None) -> str:
    """`text` as a code block of its own on the board, its fence longer than any run of backticks in it."""
    text = text or ""
    fence = "`" * max(3, 1 + max((len(r) for r in re.findall(r"`+", text)), default=0))
    return f"\n\n{fence}\n{text.rstrip()}\n{fence}\n\n"


def _idle_wakes(ledger: Ledger, since: datetime, now: datetime) -> Finding | None:
    """A reaction that acted on one fact again in the window (core.reactions FACT) on open work where nothing but
    Mandately recorded anything since its first act: the wake moved nothing. The note that a hold keeps a wake
    (`<fact>#held`, core.reactions `_say_held`) carries the fact too, and is no act."""
    from mandately.core import reactions
    acts: dict[tuple[str, str], int] = {}
    for t in ledger.transitions(since=since):
        if t.at < now and t.actor == reactions.BOT.id and (fact := (t.data or {}).get(reactions.FACT)) and \
                t.event != f"{fact}#held":
            acts[(t.row_id, fact)] = acts.get((t.row_id, fact), 0) + 1
    items = []
    for (rid, fact), n in acts.items():
        row = ledger.get(rid)
        log = list(ledger.transitions(rid)) if row is not None and row.closed is None else []
        first = next((t for t in log if t.event == fact), None)
        if first is not None and not any(t.at > first.at and t.actor != reactions.BOT.id for t in log):
            items.append({"row": rid, "reaction": (first.data or {}).get(reactions.REACTION) or "",
                          "wakes": n + 1, "since": first.at.isoformat()})
    return _found("idle_wakes", items)


def _unfound(ledger: Ledger, work: list[Row]) -> Finding | None:
    """A passed commit the Lander found on none of its issue's agent branches, looked up again on each pass (core.lander
    `_unlanded`, STK-4486)."""
    from mandately.core import lander
    marks = ledger.marks(lander.MARK)
    return _found("unfound_passes", [{"row": r.id, "sha": str(rv["sha"]), "at": rv.get("at")} for r in work
                                     if r.data.get("reviews") for rv in lander._unlanded(r, marks)])


def _unpushed_lands(work: list[Row]) -> Finding | None:
    """A passed commit of open work that the git connection may not push (core.lander UNPERMITTED, kept on its issue's
    row from the forge's refusal until it lands): a person was asked to land it (core.permits), and the doctor may land
    it under its grant (heals.yml's `land_push`). Each with the repository and the commit a command names."""
    from mandately.core import lander           # it reads core.integrator, which reads this module
    items = [{"row": r.id, "repo": repo, "sha": str(u.get("sha") or ""), "at": u.get("at")} for r in work
             for repo, u in sorted((r.data.get(lander.UNPERMITTED) or {}).items())]
    facts: dict[str, dict] = {}
    for i in items:                             # the words of heals.yml's `land_push`: the first repository's
        facts.setdefault(i["row"], {"repo": i["repo"], "sha": i["sha"]})
    return _found("unpushed_lands", items, facts=facts)


def _agents_differ(ledger: Ledger) -> Finding | None:
    """The agents on the board that differ from their files on main, as lifecycle.yml's `agents_differ` row last read
    them (core.reactions `_differs`, kept as its mark DIFFER), and since when. Without such a row nothing reads the
    board for them, and nothing is said. Its `what` (WHAT) is the reading's `key`, the `name@version` of each file not
    at the version last pushed: a later spell on another key is a newer merge, not this push come back (core.metrics
    `heal_holds`; STK-5798: 11 merges from 6 to 14 December 2026 each read as the push before undone)."""
    got = json.loads(ledger.marks(reactions.DIFFER).get(reactions.DIFFER) or "{}")
    if not got.get("differ") or not got.get("since"):
        return None
    return Finding("agents_differ", len(got["differ"]), at=datetime.fromisoformat(got["since"]),
                   data={"names": [str(n) for n in got["differ"]], FACTS: {"": {"marks": [reactions.DIFFER]}},
                         **({WHAT: {"": str(got["key"])}} if got.get("key") else {})})


def _untaken_words(ledger: Ledger, now: datetime) -> Finding | None:
    """Words given on the stack's page (core.words) that a pass of the watch since has not taken. A word its pass
    refused is `refused`'s, as a refused word on the board is."""
    from mandately.core import words
    last, items = ledger.cursor("watch:board"), []
    for raw in ledger.marks(words.MARK).values():
        try:
            s = words.Said.read(raw)
        except (ValueError, KeyError, TypeError):
            continue
        if last is not None and s.at < last and now - s.at > SETTLE:
            items.append({"row": f"board:{s.ref}", "text": s.text, "at": s.at.isoformat()})
    return _found("untaken_words", items)


def _stuck(policy: PolicySet, ledger: Ledger) -> Finding | None:
    if policy.playbooks is None:
        return None
    names = sorted(k.removeprefix(checks.STAGE_MARK) for k in ledger.marks(checks.STAGE_MARK))
    stuck = [(name, at, why) for name in names
             if (at := checks.stage(name, ledger)) and (why := policy.playbooks.stuck(at))]
    if not stuck:
        return None
    return Finding("stuck_projects", len(stuck), [f"{checks.PROJECT}{name}" for name, _, _ in stuck],
                   data={"projects": [{"project": name, "stage": at, "why": why} for name, at, why in stuck]})


def _ended_rules(policy: PolicySet, ledger: Ledger, now: datetime) -> Finding | None:
    gone = ends.ended(policy.selection, ledger, now)
    return Finding("ended_rules", len(gone), [f"{ends.FILE}:{e.table}[{e.index}]" for e in gone],
                   at=min(e.at for e in gone),
                   data={"rules": [{"file": ends.FILE, "table": e.table, "row": e.index, "why": e.why, "until": e.until,
                                    "at": e.at.isoformat()} for e in gone]}) if gone else None


def _repeated_asks(ledger: Ledger) -> Finding | None:
    by: dict[tuple[str, str, tuple[str, str]], dict[tuple[str, ...], list]] = {}
    for r in ledger.rows(kind="ask", open_only=True):
        if r.closed is None:
            issue = r.refs[0] if r.refs else r.id
            by.setdefault((issue, str(r.data.get("needs") or r.owner or ""), _question(r)), {}) \
                .setdefault(_one_ask(r), []).append(r)
    repeated = []
    for (issue, word, _), asks in by.items():
        if len(asks) > 1:                       # when it was first asked again, while the first asking stood
            repeated.append((issue, word, len(asks), sorted(min(r.opened for r in rows) for rows in asks.values())[1]))
    repeated.sort(key=lambda x: (-x[2], x[0]))
    if not repeated:
        return None
    return Finding("repeated_asks", len(repeated), [issue for issue, _, _, _ in repeated],
                   at=min(at for _, _, _, at in repeated),
                   data={"asks": [{"issue": issue, "word": word, "asks": n} for issue, word, n, _ in repeated]})


def _question(row) -> tuple[str, str]:
    """What an ask asks, as its row kept it: its question (`shape.what`) and the change it waits on (`merges`). Asks of
    one word on one issue that ask different things (a go per held change, two decisions) are two asks, not one asked
    again."""
    d = row.data
    return str((d.get("shape") or {}).get("what") or d.get("what") or ""), str(d.get("merges") or "")


def _one_ask(row) -> tuple[str, ...]:
    """What counts as one ask: the row, or for a timeout's ask the wait it is for, and for an incident's the incident
    (its `reask_min` asks again, core.incidents), so their rounds count once."""
    if row.data.get("incident"):
        return ("incident", str(row.data["incident"]))
    t = row.data.get("timeout") or {}
    if t.get("row") and t.get("wait"):
        return ("timeout", str(t["row"]), str(t.get(timeouts.ENTERED) or ""))
    return ("ask", row.id)


def _unposted(ledger: Ledger) -> Finding | None:
    rows = sorted((r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "unposted"),
                  key=lambda r: (r.opened, r.id))
    return Finding("unposted_asks", len(rows), [r.refs[0] if r.refs else r.id for r in rows]) if rows else None


def strays(policy: PolicySet, ledger: Ledger) -> Finding | None:
    """The open strays in the owner's inbox (core.intake), oldest assignment first; None when there are none."""
    rows = intake.open_strays(policy, ledger)
    return Finding("strays", len(rows), [r.id for r in rows],
                   at=datetime.fromisoformat(rows[0].data["stray"]["at"]),
                   data={"owners": sorted({r.data["stray"]["owner"] for r in rows})}) if rows else None


def _untriaged(ledger: Ledger) -> Finding | None:
    rows = sorted(incidents.untriaged(ledger), key=lambda r: (r.opened, r.id))
    if not rows:
        return None
    return Finding("untriaged", len(rows), [r.id for r in rows],
                   data={"incidents": [{"name": r.data.get("name"), "issue": r.data.get("issue")} for r in rows]})


def _alone_unshipped(policy: PolicySet, ledger: Ledger, now: datetime) -> Finding | None:
    """The work that ships alone whose merged code has waited past ship.yml `alone_wait_h` for a deploy (core.shipper
    `alone_waits`, kept by the departure and the Shipper's pass). Without the key, None."""
    from mandately.core import shipper      # shipper reaches this module through its imports: read at the call
    hours = (policy.ship or {}).get("alone_wait_h")
    if not hours:
        return None
    late = [(at, w) for w in shipper.alone_waits(ledger) if now - (at := datetime.fromisoformat(w["since"]))
            > timedelta(hours=hours)]
    return Finding("alone_unshipped", len(late), [w["row"] for _, w in late], late[0][0],
                   {"waits": [{"key": w["key"], "class": w["class"], "repos": list(w["repos"]),
                               "hours": round((now - at).total_seconds() / 3600, 1)} for at, w in late],
                    "limit_h": hours}) if late else None


def _after_failed(ledger: Ledger) -> Finding | None:
    """The trains a departure's ask waits on behind one whose deploy failed or stopped after its `ship` (core.shipper
    `behind`), each unit the leader's train issue, where its fix is asked for."""
    from mandately.core import shipper
    got = shipper.behind(ledger)
    return Finding("after_failed", len(got), [f"board:{b['issue']}" for b in got], datetime.fromisoformat(got[0]["at"]),
                   {"behind": got}) if got else None


def _over_cap(policy: PolicySet, ledger: Ledger, now: datetime) -> Finding | None:
    rows = [r for r in spend.current(policy, ledger, now) if r.state == "past_cap"
            and not spend.is_pot(policy.caps.get(r.data.get("budget"), {}))]     # a pot's steps were asked about
    return Finding("over_cap", len(rows), [r.id for r in rows],
                   data={"budgets": [{"budget": r.data["budget"], "mtd": r.data.get("mtd"), "cap": r.data.get("cap"),
                                      "currency": r.data.get("currency") or ""} for r in rows]}) if rows else None


def _unpushed(ledger: Ledger) -> Finding | None:
    from mandately.core import notify           # notify reads this module's watch finding
    marks = notify.failed(ledger)
    return Finding("unpushed_notices", len(marks), [m["key"] for m in marks], at=datetime.fromisoformat(marks[0]["at"]),
                   data={"notices": [{"chat": m["chat"], "text": m.get("text"), "tries": m.get("tries"),
                                      "error": m.get("error")} for m in marks]}) if marks else None


def _proposals(ledger: Ledger) -> Finding | None:
    rows = proposals.open_proposals(ledger)
    return Finding("proposals", len(rows), [r.id for r in rows],
                   data={"proposals": [{"pull_request": r.data.get("pull_request"), "title": r.data.get("title")}
                                       for r in rows]}) if rows else None


def _watch(ledger: Ledger, now: datetime, after: timedelta) -> Finding | None:
    last = stack_reads.watch_passed(ledger)
    if last is not None and now - last <= after:
        return None
    return Finding("watch", 1, at=last, data={"after_minutes": round(after.total_seconds() / 60)})


def _slow_pass(ledger: Ledger, now: datetime, after: timedelta) -> Finding | None:
    slow = passes.slow(ledger)
    if slow is None or now - datetime.fromisoformat(slow["since"]) < after:
        return None
    return Finding("slow_pass", 1, at=datetime.fromisoformat(slow["since"]),
                   data={"seconds": slow.get("seconds"), "every": slow.get("every"), "steps": slow.get("steps") or []})


def _push_missed(ledger: Ledger, now: datetime) -> Finding | None:
    got = push.missed(ledger, now)
    if not got:
        return None
    return Finding("push_missed", len(got), at=datetime.fromisoformat(got[0]["at"]), data={"missed": got[-5:]})


def _failing_passes(ledger: Ledger, now: datetime, limits: schedule.Limits) -> Finding | None:
    got = passes.failing(ledger, now, limits)
    if got is None:
        return None
    return Finding("failing_passes", got["count"], at=datetime.fromisoformat(got["since"]),
                   data={"why": got.get("why") or "", "last": got.get("last"), "trace": got.get("trace") or "",
                         "within_min": round(got["within"].total_seconds() / 60)})


def _unconnected(ledger: Ledger) -> Finding | None:
    left = passes.unconnected(ledger)
    if not left:
        return None
    return Finding("unconnected", len(left), [d["where"] for d in left], datetime.fromisoformat(left[0]["since"]),
                   {"sources": [{"where": d["where"], "why": d.get("why") or "", "since": d["since"]} for d in left]})


def broken_chain(ledger: Ledger) -> Finding | None:
    """The chain's check the last pass kept, when it does not hold (module doc): also core.notify's `chain.broken`."""
    took = passes.last(ledger) or {}
    got = took.get("chain")
    if not isinstance(got, dict) or got.get("holds") is not False:
        return None
    return Finding("broken_chain", 1, at=datetime.fromisoformat(took["at"]),
                   data={"broke": got.get("broke"), "why": got.get("why") or ""})


def silent_watch(ledger: Ledger, now: datetime, after: timedelta = WATCH_AFTER) -> Finding | None:
    """The watch finding alone, for core.notify, which pushes it from a pass outside the watch."""
    return _watch(ledger, now, after)


def _isolation(ledger: Ledger, now: datetime, after: timedelta) -> Finding | None:
    raw = ledger.marks(ISOLATION).get(ISOLATION)
    if raw is None:
        return None
    try:
        mark = json.loads(raw)
        at = datetime.fromisoformat(mark["at"])
    except (ValueError, KeyError, TypeError):
        return Finding("isolation", 1, data={"unreadable": True})
    found = int(mark.get("findings") or 0)
    if not found and now - at <= after:
        return None
    seen = isolation_seen(mark.get("seen")) if found else ""        # what the doctor's wake says raised it
    return Finding("isolation", found or 1, at=at,
                   data={**mark, "findings": found, "after_minutes": round(after.total_seconds() / 60),
                         **({FACTS: {"": {"found": seen}}} if seen else {})})


def _boxes(ledger: Ledger, now: datetime) -> Finding | None:
    over = []
    for r in ledger.rows(kind="box"):
        until = r.data.get("until")
        if r.closed is None and until and datetime.fromisoformat(until) < now:
            over.append((round((now - datetime.fromisoformat(until)).total_seconds() / 3600, 1), r))
    if not over:
        return None
    over.sort(key=lambda x: (-x[0], x[1].id))
    return Finding("boxes", len(over), [r.id for _, r in over],
                   data={"boxes": [{"row": r.id, "name": r.data.get("name"), "hours_over": h} for h, r in over]})


def _main(ledger: Ledger, since: datetime, now: datetime) -> Finding | None:
    rows = list(ledger.rows(kind="main"))
    red = sorted((r for r in rows if r.closed is None and r.state == "red"), key=lambda r: (r.updated, r.id))
    flaked = [r for r in rows if r.outcome == "flaky" and r.closed is not None and since <= r.closed < now]
    if not red and not flaked:
        return None
    by: dict[tuple[str, str], list] = {}
    for r in flaked:
        by.setdefault((str(r.data.get("repo")), str(r.data.get("check"))), []).append(r)
    flaky = [{"repo": repo, "check": check, "times": len(rs),
              "tests": sorted({t for r in rs for f in (r.data.get("failed") or {}).values() for t in f.get("tests") or []})}
             for (repo, check), rs in sorted(by.items())]
    return Finding("main", len(red) + len(flaked), [r.id for r in red] + sorted(r.id for r in flaked),
                   red[0].updated if red else None,
                   {"red": [{"row": r.id, "repo": r.data.get("repo"), "check": r.data.get("check"),
                             "end": r.data.get("end"), "since": r.updated.isoformat(),
                             "told": (r.data.get("told") or {}).get("to")} for r in red], "flaky": flaky,
                    CAUSE: {r.id: _checked(r) for r in [*red, *flaked]}})


def _canary(policy: PolicySet, ledger: Ledger) -> Finding | None:
    last = steward.last_result(ledger)
    if last is None or last.outcome == "pass" or (last.outcome == "FAIL" and steward.explained(last, policy, ledger)):
        return None
    s = policy.steward
    return Finding("steward_canary", 1, [last.id], last.closed,
                   {"result": last.outcome, "issue": last.data.get("issue"), "agent": last.data.get("agent"),
                    "timeout_min": s.timeout_min if s is not None else None})


def _seats(ledger: Ledger, now: datetime) -> Finding | None:
    held = sorted(((until, r) for r in ledger.rows(kind=seats.KIND)
                   if (until := seats.limit_of(r.id.removeprefix(seats.PREFIX), ledger, now))), key=lambda x: x[0])
    if not held:
        return None
    waiting = seats.waiting(ledger)
    out = []
    for until, r in held:
        seat = r.id.removeprefix(seats.PREFIX)
        lent = seats.lend_to(seat, ledger)
        out.append({"seat": seat, "until": until.isoformat(), "lent": lent[0] if lent else None,
                    "waiting": sum(1 for x in waiting if x.data["limit"].get("seat") == seat)})
    return Finding("seats", len(held), [r.id for _, r in held], held[0][0], {"seats": out})


def _levers(policy: PolicySet, ledger: Ledger) -> list[Finding]:
    lv = control.levers(control.at_issue(ledger), ledger)
    out, unit = [], [f"board:{lv.issue}"]
    if lv.held:
        out.append(Finding("control_hold", 1, unit, lv.held.at, {"issue": lv.issue, "by": lv.held.actor}))
    if lv.capacity:
        set_ = sorted(lv.capacity.items(), key=lambda x: x[0])
        out.append(Finding("control_capacity", len(set_), unit, max(t.at for _, (_, t) in set_),
                           {"issue": lv.issue, "roles": [{"role": r, "items": n, "by": t.actor} for r, (n, t) in set_]}))
    if lv.watching:
        out.append(Finding("control_watch", 1, unit, lv.watching.at, {"issue": lv.issue, "by": lv.watching.actor}))
    for lever in ("autogo", "autoship"):
        stood = getattr(lv, lever)
        if stood:
            level, t = stood
            out.append(Finding(f"control_{lever}", 1, unit, t.at, {"issue": lv.issue, "by": t.actor, "level": level,
                                                                    "covers": list(policy.levels.get(level, ()))}))
    said = [(f"{name} {stood[0]}", stood[1]) for name in ("split", "autorelease") if (stood := getattr(lv, name))]
    said += sorted(((f"pot {b} {control.typed(v)}", t) for b, (v, t) in lv.pots.items()), key=lambda x: x[1].at)
    if said:
        out.append(Finding("control_values", len(said), unit, max(t.at for _, t in said),
                           {"issue": lv.issue, "values": [{"word": w, "by": t.actor} for w, t in said]}))
    return out + _shift(policy, ledger, lv)


def _shift(policy: PolicySet, ledger: Ledger, lv: control.Levers) -> list[Finding]:
    """The shift that stands: a person's `shift`, and what the rules raised that no `shift end` said since has ended
    (the watch's next pass records that end, core.shift `run`)."""
    rules = policy.shift or shift.Rules()
    st = shift.standing(lv.issue, ledger, rules, lv)
    end = lv.shift_end
    raised = [(t.at, None, trig) for (trig, _), t in st.open.items() if end is None or t.at > end.at]
    said = [(lv.shift.at, lv.shift.actor, None)] if lv.shift else []
    stood = sorted(said + raised, key=lambda x: x[0])
    if not stood:
        return []
    kinds = [k for _, _, trig in raised for k in shift._starts(trig, rules)] + (list(rules.starts_first) if said else [])
    return [Finding("control_shift", len(stood), [f"board:{lv.issue}"], stood[0][0],
                    {"issue": lv.issue, "raised": [{"by": by, "trigger": trig, "at": at.isoformat()}
                                                   for at, by, trig in stood],
                     "starts_first": list(dict.fromkeys(kinds)), "keeps": list(st.keeps)})]


def _alerts(ledger: Ledger) -> Finding | None:
    """The product's alerts that stand: each open incident (core.incidents), Ops' through the incidents connection, which
    filed its issue and gave it to Ops. Kept as a finding row marked so (`owner: ops`), on which no heal acts."""
    rows = sorted((r for r in ledger.rows(kind="incident") if r.closed is None), key=lambda r: (r.opened, r.id))
    if not rows:
        return None
    return Finding("alerts", len(rows), [r.id for r in rows], rows[0].opened,
                   {"incidents": [{"name": r.data.get("name"), "issue": r.data.get("issue"), "state": r.state,
                                   "severity": r.data.get("severity")} for r in rows],
                    FACTS: {r.id: {"issue": str(r.data.get("issue") or ""), "name": str(r.data.get("name") or "")}
                            for r in rows},
                    CAUSE: {r.id: str(r.data.get("key") or "") for r in rows}})     # the alert: core.repeats counts by it


def _unverdicted(ledger: Ledger, now: datetime) -> Finding | None:
    """Release candidates with no box verdict (core.minter `candidates`, `verdict_for`): the Minter gave up readying
    their box, or their own check is past the time its box gives it (minter `late`). Every train's candidate of one
    deploy has the same ref, so only the steps of this check, by its key, count: a train's candidate is never late by
    the box rows of the trains before it (STK-4939). The Shipper asks the holders of `ship` once its row's `wait_min`
    passed (core.shipper `_candidate`); this names the candidate on Mandately's own side. The control plane's rule: a
    candidate with no verdict stalled to the Conductor 45 minutes past its verify timeout, on its own train's clock
    (its policy/lifecycle.yml:575, `fact: box`); here the limit is the box's own (`job_seconds`)."""
    from mandately.core import minter               # minter reaches this module through core.shipper
    out = []
    for want in minter.candidates(ledger):
        if minter.verdict_for(want, ledger) is not None:
            continue
        given_up = minter.gave_up(want, ledger)
        began, late = minter.late(want, ledger, now)
        if given_up or late:
            out.append((began or now, want, given_up))
    if not out:
        return None
    out.sort(key=lambda x: (x[0], x[1].ref))
    return Finding("unverdicted", len(out), [w.ref for _, w, _ in out], out[0][0],
                   {"candidates": [{"ref": w.ref, "repo": w.repo, "sha": w.sha, "since": at.isoformat(),
                                    "gave_up": g} for at, w, g in out],
                    FACTS: {w.ref: {"repo": w.repo, "sha": w.sha} for _, w, _ in out}})


def _stack(ledger: Ledger, now: datetime) -> Finding | None:
    """The stack's own services that went silent: the scheduler, stopped since its last start (core.notify BEAT, an
    open gap), and `mand dashboards`, with no write for DASHBOARDS_AFTER (core.reads DASHBOARDS). Each only once it
    ran here. The control plane's clock watch told a silent Hatchet and a host worker down (tools/clock_watch.py:1-44,
    every 5 minutes from host/crontab:68), and restarted nothing."""
    from mandately.core import notify, reads     # both read this module
    down = []
    beat = said._read(ledger.marks(notify.BEAT).get(notify.BEAT)) or {}
    gap = beat.get("gap") or {}
    if gap.get("since") and not gap.get("resumed"):
        down.append(("scheduler", datetime.fromisoformat(gap["since"])))
    wrote = (said._read(ledger.marks(reads.DASHBOARDS).get(reads.DASHBOARDS)) or {}).get("at")
    if wrote and now - datetime.fromisoformat(wrote) > DASHBOARDS_AFTER:
        down.append(("dashboards", datetime.fromisoformat(wrote)))
    return Finding("stack", len(down), [name for name, _ in down], min(at for _, at in down),
                   {"services": [{"service": name, "since": at.isoformat()} for name, at in down]}) if down else None


def _runner(ledger: Ledger, now: datetime) -> Finding | None:
    """Jobs on the runner's queue (runner/jobs.py `LedgerJobs`) that no runner took within RUNNER_AFTER of being put
    there, oldest first: no runner runs on the team's machine, or it stopped."""
    queued = []
    for name, raw in ledger.marks(RUNNER_JOBS).items():
        at, _, jid = name.removeprefix(RUNNER_JOBS).rpartition(":")
        job = said._read(raw) or {}
        try:
            put = datetime.fromisoformat(at)
        except ValueError:
            continue
        if now - put > RUNNER_AFTER:
            queued.append((put, jid, job))
    if not queued:
        return None
    queued.sort(key=lambda x: (x[0], x[1]))
    return Finding("runner", len(queued), [f"board:{str(j.get('issue') or '').upper()}" if j.get("issue") else jid
                                           for _, jid, j in queued], queued[0][0],
                   {"jobs": [{"job": jid, "issue": j.get("issue"), "agent": j.get("agent"), "since": put.isoformat()}
                             for put, jid, j in queued]})


def _boxes_unready(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Finding]:
    """The Minter's verdicts on its boxes. `box_setup`: the box checks of open changes and release candidates whose box
    setup failed at their head and that have no verdict yet (core.minter `setups`): the setup cannot ready a box, as
    when its script is missing (exit 127), each with its tries and the last reason, and whether the Minter gave up
    (SETUP_TRIES). A change that does not merge onto its base whose builder has the Integrator's recovery job for its
    head (core.minter `recovering`, STK-5233) is left out: it waits on that builder, not on Mandately. `orphan_boxes`:
    boxes up with no open box row of their own: those carrying this ledger's label whose delete failed (the Minter's
    sweep, `box:orphan/<id>`, still deleting), and those a team's check reports (core.said `found`), which it may not
    label. The control plane re-ran a failed setup once and then told the
    Conductor (tools/boxminter.py:154-166), and named an orphan box only, deleting none (tools/hygiene.py:313-315,
    345-349)."""
    from mandately.core import minter
    out, setups = [], []
    wants = [w for r in ledger.rows(kind="land", open_only=True) if r.closed is None and
             (w := minter.wanted(minter.at_row(r), ledger, policy))]
    for want in [*wants, *minter.candidates(ledger)]:
        failed = minter.setups(want, ledger)
        if failed and minter.verdict_for(want, ledger) is None and not minter.recovering(want, ledger):
            setups.append((failed[-1].at, want, failed))
    if setups:
        setups.sort(key=lambda x: (x[0], x[1].ref))
        facts = {f"git:{w.ref}" if not w.candidate else w.ref: {"repo": w.repo, "sha": w.sha, "issue": w.issue}
                 for _, w, _ in setups}
        out.append(Finding("box_setup", len(setups), list(facts), setups[0][0],
                           {"boxes": [{"ref": w.ref, "repo": w.repo, "sha": w.sha, "tries": len(f),
                                       "gave_up": len(f) >= minter.SETUP_TRIES, "why": f[-1].reason}
                                      for _, w, f in setups], FACTS: facts}))
    orphans = sorted((r for r in ledger.rows(kind="box") if r.closed is None and r.id.startswith("box:orphan/")),
                     key=lambda r: (r.opened, r.id))
    found = [*((r.id, r.opened, str(r.data.get("name") or r.data.get("id") or "")) for r in orphans),
             *((f"found:{d['subject']}", datetime.fromisoformat(d["at"]), d["subject"])
               for d in said.reported(ledger, now).get("orphan_boxes", ()))]
    if found:
        out.append(Finding("orphan_boxes", len(found), [rid for rid, _, _ in found], min(at for _, at, _ in found),
                           {"boxes": [{"row": rid, "name": name} for rid, _, name in found],
                            FACTS: {rid: {"name": name} for rid, _, name in found}}))
    return out


def _changes(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Finding]:
    """The merge check's and the Integrator's. `ci_unstarted`: open changes that passed their merge check and whose
    CI never started at their head (core.integrator `_no_run`, the wait `no_run`, after lifecycle.yml
    `change.unstarted_after_min`). `held_merges`: open changes whose merge check waits on a wait that cannot end: a box
    check whose box the Minter gave up readying, so no verdict will come (core.minter `gave_up`). Each with its
    repository, number and head. The control plane told the Conductor of a change in `checking` 90 minutes at one head
    (its policy/lifecycle.yml:617, gate/gatekeeper.py:1333-1338) and of a stalled wait (lifecycle.yml:618-624), and
    reopened no pull request."""
    from mandately.core import minter
    unstarted, held = [], []
    for r in ledger.rows(kind="land", open_only=True):
        judged = r.data.get("judged") or {}
        why, since = reactions.waits_why(judged)
        if r.closed is not None or not why:
            continue
        at = datetime.fromisoformat(since) if since else r.updated
        if why == "no_run":
            unstarted.append((at, r))
        elif why == "box" and (want := minter.wanted(minter.at_row(r), ledger, policy)) is not None and \
                minter.verdict_for(want, ledger) is None and minter.gave_up(want, ledger):
            held.append((at, r))
    out = []
    for kind, rows in (("ci_unstarted", unstarted), ("held_merges", held)):
        if rows:
            rows.sort(key=lambda x: (x[0], x[1].id))
            facts = {r.id: {"repo": str(r.data.get("repo") or ""), "number": str(r.data.get("number") or ""),
                            "sha": str(r.data.get("head_sha") or "")} for _, r in rows}
            out.append(Finding(kind, len(rows), list(facts), rows[0][0],
                               {"changes": [{"row": r.id, **facts[r.id], "since": at.isoformat()} for at, r in rows],
                                FACTS: facts}))
    return out


def _reported(ledger: Ledger, now: datetime, kinds: tuple[str, ...]) -> list[Finding]:
    """What a team's checks report of each of `kinds` (core.said `found`), each subject its unit `found:<subject>`,
    the oldest list first."""
    got, out = said.reported(ledger, now), []
    for kind in kinds:
        items = got.get(kind) or []
        if items:
            units = list(dict.fromkeys(f"found:{d['subject']}" for d in items))
            out.append(Finding(kind, len(units), units, datetime.fromisoformat(items[0]["at"]),
                               {"found": [{"subject": d["subject"], "job": d["job"], "text": d["text"]} for d in items],
                                FACTS: {f"found:{d['subject']}": {"name": d["subject"]} for d in items}}))
    return out


def isolation_mark(at: datetime, zones: int, containers: int, findings: int,
                   seen: dict[str, dict] | None = None) -> str:
    """What `mand runner check` keeps on the ledger (a mark, never a row: no report counts it), by count only: `seen`
    gives each zone of zones.yml its containers and the findings of each kind, counted, never a container's or a
    credential's name (Agents > Runner, cli/runner_page.py, STK-3728)."""
    mark = {"at": at.isoformat(), "zones": zones, "containers": containers, "findings": findings}
    return json.dumps({**mark, "seen": seen} if seen is not None else mark, sort_keys=True)
