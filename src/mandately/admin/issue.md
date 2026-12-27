<!-- in docs/workspace-management/the-app.md: app 20 -->
## The issue page

On your stack, every issue the watch has read has a page. Open it from Go to, by its key or words of its title, or
from a word in Overview's record. It sits under Issues in the menu. It reads your ledger when you open it and says
when: "As of 10:42", with Read again. Every row names the rule that decides it, with its file, such as
`people.yml roles.release`, `sensitive.yml go_paths` or `core/plans.py plan.drafted`.

Its sections, each at its own address: Overview (`/issues/WX-7`), Work (`/issues/WX-7?tab=work`), runs and cost, the
reviews and the pull requests, and What happened (`/issues/WX-7?tab=happened`), which reads the history on its own.

On the left:

- **Lineage**: the issue in one tree, from the board project and the topmost issue above it down through everything
  under that: each build and step, the asks raised on each, the Reviewer's review rounds and the pull requests that
  name it. Each says where it stands: this, building (an agent's run is open on it), waits on the issue its `after`
  names, to you (an ask that asks you), held (a pull request the merge check holds), passed, done. Choose another
  issue to open its page; choose an ask, a review or a pull request of this issue to see it. Asks and reviews in a row
  that say the same, but for a round number or a time, show as one: the newest, with "· 6 in a row" at the end of its
  sentence. The same ask joins its run whatever rule raised it, such as a release ask an appetite raised and then a
  phase sent back again, and the line names each of those rules. **Show all** opens them, each with its own rule, and
  **Show less** closes them again. An open ask always shows on its own. A run of them counts once
  toward the 300 lines the tree shows, so a long lineage keeps its last builds on the page. Each other issue's part
  of the tree is folded under its line: its asks, reviews and pull requests, and its own builds and steps. The line
  keeps its key, its title and where it stands, with "· 12 under it" at the end of its sentence. **Show all** opens
  it, and **Show less** closes it again. What stays in sight: this issue with its own asks, reviews and pull requests,
  and the line of each issue under it, its part folded. The issues above it stay too, as does an ask to you, with the
  lines it sits under. An issue above this one folds the rest: "· 240 more under it". The tree folds the same on a
  phone and on a laptop.
- **What was asked**: who filed the issue and when, and the wish: its description, in the asker's words, as plain
  text. The page reads it from your board with your own token, so it shows only what your board shows you.
- **The consent as read**: the `## Consent` block of its description as the watch read it, and each block a person
  who may release posted since, by who and when. The block stands as read once the work is released or taken, so the
  page says when. Then what the consent binds now, and what its filing lacked each time the filing check read it, with
  what it still lacks. A build with no block of its own says that its request's binds it (`classes.yml
  consent_with_parent`).

On the right, first what it is: its kind of work and its playbook, each with where it was read (a person's
confirmation of the Planner's draft, the board's mark, or your rules' default playbook), and each time either changed
("Re-typed from not typed to feature"). Then what its `after` names, with the state of each issue, and what lifts it:
once each closes, Mandately wakes whoever holds it, and the page lists that lift (`lifecycle.yml reactions.after`). A
date in `after` holds nothing, so the page says so, as Overview does. On host-session work, who took it in a session
and when, which started it, and the issues under it that the take covers. On an issue under host-session work, the
take that covers it.

- **The ask, open**: an ask that waits on the issue, with its replies as buttons: the ones it was asked with, as the
  Inbox shows them, such as Roll back and Roll forward on a ship that failed, and a number of agent runs, then Allow,
  on an ask past its appetite. Your answer follows the word pattern, so it is recorded on the ledger as you, and the
  ask closes on Mandately's next pass. An ask an agent raised takes the replies it offers; an answer from someone it
  does not ask is refused, and says who may give it. Each ask says where it stands, with the rule that puts it
  there: open, not posted (`core/asks.py` `turned_away`), answered or held, asked again in its wait's next round
  (`core/timeouts.py` `mark`), or moot, when what it asked about changed first. **Closed asks**, folded, lists those
  that closed, each with how it closed.
- **The Planner's draft**: before a request's release, the Planner drafts the playbook (one of the five), the class
  by name with how it starts and merges ("money (B) starts on release, merges on go", from `classes.yml`), the kind of
  work (one of the four) and the consent: the files it may change, the keys of `keys.yml` it may use by name, the
  spend, any other line its class needs, and done when. Each says what it was proposed from. The kind comes from the
  playbook where that is plain (an incident is a defect, an epic a feature); for the other playbooks you are asked,
  with the Planner's proposal picked. Nobody picks these by hand: a person who may `release` confirms them or edits
  them, and then they bind. Choosing another playbook, or **Edit**, lets you choose another playbook or class, pick
  the kind, remove or add a path and choose the keys; your values stay on the form until you confirm. The spend row
  shows the consent's `spend:` line as it is written, with its rule on the line under it: Mandately keeps it for people
  and holds no work to it. Below it,
  for each budget in `prices.yml` `caps`, is what the day's spend reading keeps: the budget's `task` cap and whether
  this issue's own runs passed it, and this month's spend against the month's cap with its pace. The meter marks the
  `warn` share, which is the month's cap alone. Beside the line is what is typical for this size: the middle half of
  what agent runs cost the closed requests of the same playbook and class, once 3 of them have closed. **Confirm and release** asks once, then records your consent block, your values and
  your `release` on the ledger as you. On Mandately's next pass the work starts within that consent, and the issue
  reads your class, playbook and kind. A value you confirmed holds while the board still marks what it marked then; a
  mark changed on the board later is the latest word. For someone who may not release, **Confirm and release** and
  **Edit** are switched off, naming who may. Without a draft, or once the request is released, the form shows what
  binds it now. On a request with no draft, **draft** asks once, then records your `draft` on the ledger as you. On
  Mandately's next pass the Planner is given the request, once, and the form says "with the Planner since 10:02" and
  who said draft until its draft comes. For someone who may not release, **draft** is switched off, naming who may.
- **Now**: what holds the issue, in one line, the first of these that stands:

  | Now | what it says | the rule |
  |---|---|---|
  | Shipped | the train that shipped it and its time, and how many of its live checks passed: "Train 15 at 18:41; smoke 3 of 3 passed." | `ship.yml smoke` |
  | Closed | when it closed, and how: on landing, the pass's own line, such as "Landed: acme/api#96 as b2b2b2b on main." for a build whose change merged, or a request closed after its last item | `core/closing.py close.landed`, `close.items`, else `lifecycle.yml states` |
  | Held | who said `hold` and when; it waits for a release | `lifecycle.yml hold.lifted_by` |
  | Waits for an answer | the asks that wait, and whom they ask | the ask's own rule |
  | Held at the merge check | the pull request, of the issue or of a build under it, what the check says, and whose word it waits for: on a path only the owner lets merge, the owner's go | the rule the check cites, such as `sensitive.yml go_paths` |
  | With the Planner | since when, and who said draft | `core/dispatch.py dispatch.draft` |
  | Waits for a release | its draft waits for the people who may release; for someone who may not, "Only Olivia or Sam may confirm it." | `people.yml roles.release` |
  | Building | the agent at work, on which issue, since when | `core/metrics.py counted_runs` |

- **Checked starts**, under Now: a run it waits for, given it by Mandately or asked for in an agent's mention, and
  one that started no run, with each time Mandately woke the agent again (`lifecycle.yml run.starts`); the issues it
  read like at its admission, which a person tells apart (`core/twins.py`); and what its plan's briefs say about the
  tests, against your `lifecycle.yml test_command`. While work that merged stays open, what holds its close.
- **The plan**: its items in order, each with its role and where it stands, and its `after`; on an item, its place in
  its request's plan. Who may plan: the roles whose file says `may: plan`. Then what the check every plan change
  runs found on this issue: work that serves no outcome (`core/checks.py`).
- **Your words**: release, go, ship and hold as buttons, each with who said it last and when, or that it waits for
  the next pass. Where `classes.yml` names classes of work (`work_classes`), Set the class picks one and says
  `class <name>` on the issue: admission, the WIP and a pause read the class it sets, and the box says the class it has
  now and who set it. It needs the `class` right, which is `release` while `people.yml` names no `class`. A word you
  hold no right for is switched off, naming who may.
- **What an agent hears**, folded: the brief word for word as `mand brief` prints it and Mandately's brief tool
  says it, read from your ledger. Under it, what the brief tells: the state, the class and the
  word it waits for, a hold, the files and keys its consent binds, the paths that always need the owner's go, the asks
  agents raised with their replies, and its plan's paid steps (`core/tools.py brief`). The hook that gives a person's
  Claude Code session the same words after a compaction stays in the terminal.

On **Work**:

- **Runs and cost**: its agent runs, their minutes and cost, and the cost per agent as bars, dearest first, with each
  run's tokens and the agent's and skills' versions it had; people's time on it and its lineage, by the rule in
  [People's time](../insights/peoples-time.md).
- **Reviews**: the steps its change passes: the Reviewer's last review, the merge check's verdict on its latest
  change (or on a build's change the check holds), and the last `go`. Reviews in a row that say the same word at the
  same commit show as one line: "6 times, 23:41 to 23:46: passed at 9f1a645". Then each review step its change passes, with
  its rounds of changes against the cap and whose review counts there, such as the Conductor's; a round past the cap
  waits for a person's release (`classes.yml review_rounds`). Then the landing: for an agent that may not push, the
  commit the review passed, pushed unchanged to `land/<issue>`, the branch it came from and the pull request Mandately
  opened, and each commit it did not land, with why (`core/lander.py`).
- **The pull request**: each one that names the issue or a build under it, linked to GitHub, with the issue it names
  and where a go counts. A pull request that names an issue in its title, its branch or the board's run its branch
  names counts a go on that issue or on the pull request, so a go on a request counts for its own pull requests only,
  never for its builds'; one that names it only in its description counts a go on the pull request only.

Below, **What happened**: every transition of the issue, its asks, runs and pull requests, or of its whole lineage,
each with the rule it was recorded under. Rows in a row by the same actor, under the same rule, that differ only in a
time they name ("closed 3 min ago") fold into one. It shows the newest, with "Recorded 412 times, the first at
19 November, 12:40 and the last at 20 November, 18:29." **Show all** opens them and **Show less** closes them again.
An older ledger can hold a row like this for every pass of the watch. The ledger keeps every row; the page only folds
them. The page shows up to 400 lines, each fold one line. A longer history keeps its first 50 lines, at the bottom, and
its newest above them. Between them it says how many lines it leaves out: "72 lines between these are left out here."
**Export the trail** downloads the trail as one file, with every line. It is read behind the page, as it takes a few
seconds on a long ledger: the page says it is reading, and your browser saves the file once it is ready. **Open on the
board** opens the issue in Multica.
