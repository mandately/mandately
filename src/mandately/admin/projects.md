<!-- area: 300 Projects each project with its stage and outcome list, where each item stands, and the checks on its plan -->
<!-- counted: 20 Projects -->
<!-- read again: 60 Projects -->
<!-- in docs/workspace-management/the-app.md: app 40 -->
## Projects

Projects lists each project the watch has read, grouped by its stage, with how far its outcome list has come and this
week's agent runs; each project's page has its outcome list, the checks on its plan and its moves. Flows · Projects shows the stages every project moves through. Read
[The Projects screen](../planning/projects-and-outcome-lists.md#the-projects-screen) and
[Flows · Projects](../planning/stages-and-milestones.md#flows-projects).

<!-- in docs/planning/projects-and-outcome-lists.md: app 10 -->
## The Projects screen

Projects lists each board project the watch has read, from your stack's ledger, as of the time it says. A project's
outcome list and the stage it starts at come from the `## Outcomes` block of its description on your board
([how to write it](#projects-on-your-board)); one without the block says how to give it one. `mand admin` on your
machine shows them once you sign in to your stack there; with no stack that answers, it shows no project.

One line on top counts them: the projects and how many are in work, the outcome items done of the total and those with
no path, and what agent runs cost this week so far, since Monday. Under it, one row a project, grouped by stage in your
stages' order, each group saying how many of its items are done. Projects with no outcome list have a group of their
own, folded at first. A group folds and opens with its heading, and the browser keeps which are folded.

A row has a ring with its outcome items done of the total, its name, a link to its page, and its health: "On track"
while every item has a path, "No request yet" while no request serves the list, or the items with no path, such as
"1 item has no path". On a wide screen the row also shows the last five weeks as a line, its items as a bar by where
each stands, its open issues, what its agent runs cost this week, and the day of the next named event its items wait
on. On a phone it takes two lines: the name, then its health and its items.

The chevron opens a row in place, with:

- its outcome items over the last five weeks: those done and those on the list, each Monday;
- this week so far: its agent runs and their cost, the share of that cost on its outcome items, its open issues, and
  its asks and rework, counted as Reports' By outcome counts them (`core/outcomes.py` `serves`);
- the next named event, and its outcome items with where each stands;
- Open, to its page, and its three numbers in Reports.

A project's page has four sections, each at its own address: Overview (`/projects/<name>`), Progress
(`?tab=progress`), Changes (`?tab=changes`) and Settings (`?tab=settings`). It opens at once from the list's row, then
each section reads its own part; Progress, with each epic's grid, is the largest and reads only when you open it. An
issue the page names, an outcome item's or a request, opens beside it (`?open=<key>`). The header says its stage and
its items done, waiting and with no path. The Overview shows:

- its outcome items over the last five weeks, done and on the list. An item is done once no issue that serves it is
  open, in the week the last of those that closed done closed (a cancelled one does not count); the list counts as it
  reads now, less what a person's word dropped;
- last week's three numbers, the ones Reports leads with, read for this project's requests only, each beside the week
  before, with a link to all its numbers in Reports;
- what waits for your word on the list: a list changed on the board with nobody's word, or items no plan serves. Each
  reply is a word on the request, given as any word on the page;
- its outcome list, grouped by where each item stands: no path first, then in work, waiting on a named event, no
  request yet, done and dropped by a person's word. Each item shows its playbook's phases as dots and how many issues
  serve it. Open one to see the issues that serve it, what it waits on, or why it has no path, and its phases in plain
  words, such as "Change playbook: release done, plan done; now build; then review and merge"
  ([which phase an item is in](../reference/rules/playbooks.md#which-phase-an-item-is-in)). An item that nothing
  serves, or whose wait names no owner or has passed its day, has no path, and says why. Under the list, where the list
  and the stage come from: the `## Outcomes` block of its description as the watch last read it, with the stage the
  block says, such as "Read from the ## Outcomes block in its description on your board: 2 outcome items, at Build."
  (`core/playbooks.py` `block`). Where the block says another stage than the project's, it says why: the project moved
  on an exit word, and Mandately writes the new stage in the block once your board's writes are on. A block under the
  heading from before projects reads the same;
- its latest moves and changes, with whose word each was, and a link to all of them on Changes.

Beside them, its facts: its stages as a path, with the stage it is at marked Now and, under each, the word that ends it
and whose word that is; choose one to see the phases it turns on. Then whose word ends the stage it is at, such as "New
development ends when ann@wexby.test says live", with Move to the next stage; its health and items done; its requests
and open issues; what its agent runs cost this week so far; the next named event; the asks that wait for your word; and
the rules the page reads.

Progress shows its outcome items over time week by week, and:

- its milestones, named checkpoints in the outcome list, as its block names them: each with its requests and where
  each stands, such as "2 of 3 requests done", and when it is done. One whose requests are all closed, one of them
  done, says Reached with the day the last of them closed
  ([milestones](../planning/stages-and-milestones.md#milestones));
- the checks on its plan, from the watch's last pass: work that serves no outcome, whether every item has a path, and
  building that waits on a ship or an outside party, each saying whether it holds;
- the matrix of each epic as a grid, where the project's block names an inventory: a row for each inventory line of
  the outcome item the epic serves, a column for each part of its definition of done (its playbook's `done`, with the
  block's own), and in each cell the item that does it, `n/a` with its reason, or blank. A matrix with a gap says
  "Not full:" and its first gap, such as a blank cell, and lists the rest
  ([the matrix of a breakdown](../reference/rules/playbooks.md#the-matrix-of-a-breakdown));
- the project graph: each of its requests with the outcome item it serves and the items of its plan, each with where
  it stands. An item that waits on another stands in the column after it and says "Waits on" with its key, from each
  item's `after` and its plan line's.

Changes lists the changes to its list and its moves in the last 90 days, with whose word each was, and Settings its
zoom.

Each part names the rules that decide it and the files they are read from, on one line at its foot, by file, such as
`playbooks.yml projects.stages, checks.live_path` under the facts; an opened item names its playbook's, such as
`playbooks.yml playbooks.change`, and a matrix `core/phases.py phases.matrix_full`. If you may change nothing here, the
screen says so at the top.

If you hold `release`, Change the outcome list lets you add, reword, reorder or remove items. Set the zoom sets one
class, phases or no zoom. Add a milestone, or Change the milestones once it has some, takes one milestone a line as the
block writes it, its name, its requests by key and when it is done, and offers the milestones its stage offers. Each is recorded on the ledger as your word. The
watch's next pass writes it in the project's `## Outcomes` block on your board, with every write of the board on, and
the checks read the new list on that pass. Without `release`, these buttons are switched off and name who holds it.

The button that names the next stage, such as Move to Business as usual, moves the project on: say the stage's exit
word, such as `live`, and confirm. Only
the person the stage's `who` names for the project's class may say it; for anyone else the button is switched off and
names whose word it is. The move is recorded on the ledger as your word, and the watch's next pass moves the project:
one line on its row, whatever the board's writes. With every write of the board on, that pass also writes the new stage
in the project's block. A project at the last stage has no button. One at a stage with no way out says "A stage with
no exit: nothing moves it on", why, and links to Flows > Projects, where the stages are changed. Read
[How a project moves](stages-and-milestones.md#how-a-project-moves).

<!-- in docs/planning/stages-and-milestones.md: app 10 -->
## Flows · Projects

Flows · Projects shows the stages every project moves through, from `playbooks.yml` `projects`. The path
across the top names each stage with the word that ends it and, on your stack, how many projects are at it now. The
class switch above it chooses an impact class, and one line then says whose word ends the chosen stage for that class.
Choose a stage:

- Ends: the word, or words, that move a project on to the next stage, and whose word that is for each impact class,
  each person as a circle. Classes that read the same line share one row. The last stage has none: a project ends
  there.
- Turns on: the optional phases it turns on in every piece of work of a project at that stage, and May stay: how many
  days a project may stay at the stage before whoever ends it is asked to move it on. Read
  [`projects`](../reference/rules/playbooks.md#projects).
- Board: where a project's stage lives, the `## Outcomes` block in the project's description on your board, and how
  many of the projects the watch read have an outcome list. A project at a stage your `playbooks.yml` does not name is
  counted with that stage: "2 projects are at `build`, a stage your playbooks.yml does not name."
- Milestones this stage offers: each a name and when it is done, from the stage's `milestones` in `playbooks.yml`.
  Add a milestone on a project at the stage offers each one. With Edit rules on, they are one setting.
- How this stage goes · last 90 days: the projects at the stage and the median days in it of the stays that ended,
  beside each stage's median. [How reports are derived](../insights/how-reports-are-derived.md#by-project-stage) gives each number's definition.
- Advanced: your stages as one table, with Edit rules and Open playbooks.yml in Files.

Edit rules, beside the class switch and under Advanced, opens the chosen stage's values in place, each a setting: the
words that end it, whose word they are for every other class and for each class (`alone`, the owner, a right in
`people.yml` or a role), the phases it turns on and the days a project may stay. Each shows the one line it changes in
`playbooks.yml` and opens as a pull request (how a setting works is under [How the app works](../workspace-management/the-app.md#how-the-app-works)). The check refuses a stage
left with no exit word while its `who` stays, and a word for a class that nobody holds. A stage's name and its place in
the list change in Files: each project's block names its stage. With no right in `people.yml`, Edit rules is off.

Each value says where it comes from, with the file and the key, such as `team · playbooks.yml ·
projects.stages[0].exit`: `team` for your own `playbooks.yml`, `default pack` where your rules have none. Where your
`playbooks.yml` has no `projects`, the stages are Mandately's own default, the path in its code (`core/playbooks.py`
`PATH`). "Not set" means the file leaves the key out. Each row names the rule that decides it, with its file, such as `core/projects.py projects.moved`. Nothing
changes here: Edit rules opens `playbooks.yml` in [Files](../workspace-management/the-app.md#files), where a change opens as a pull request. With no right
in `people.yml`, Edit rules is switched off, and one line at the top of the screen says why. `mand admin` on your
machine shows the same, signed in to your stack; with no stack that answers, the stages from your rules, without the
counts.
