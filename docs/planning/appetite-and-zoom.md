# Appetite and zoom

Two things decide how often a piece of work brings you in. Its appetite is how many agent runs a phase may take before
a person is asked. Its zoom is how much of the work you read, without being asked anything more. The rules this page
reads: each phase's `appetite`, in `playbooks` in [`playbooks.yml`](../reference/rules/playbooks.md#playbooks); who may say
`appetite <n>`, the `appetite` right in [`people.yml`](../workspace-management/people-and-rights.md#roles); each class's `depth` in
[`classes.yml`](../reference/rules/classes.md#classes); and the roll-up and rework lines, `zoom` in
[`playbooks.yml`](../reference/rules/playbooks.md#zoom). Each read and each exception is on the ledger, with the rule
`zoom.read` or `zoom.<kind>` (`core/zoom.py`).

## Appetite

`appetite` is how many agent runs a phase may take before a person is asked, a whole number of 1 or more. The default
`change` playbook gives 3 runs to plan and 12 to build. Only plan and build have runs counted, so an appetite on another
phase holds nothing.

The default's numbers are placeholders. `mand defaults` reads each playbook's runs per item from your ledger, and once
a month proposes yours as one pull request. Read [Numbers from your ledger](../agents-and-automation/the-schedule.md#numbers-from-your-ledger).
The report counts each run to plan or build: read
[Phases past their appetite](../insights/how-reports-are-derived.md#phases-past-their-appetite).

## When a request uses its appetite

Each phase is counted against its own appetite: 3 runs to plan and 12 to build for the default `change`, never 15 in
all. A run on the request by the agent of a role that may plan is the plan's, until the first issue below it starts.
Every other run is the build's, on the request or on an issue below it. Both counts start at the latest `release` or
`appetite` said on the request. A run woken by a person's word alone, with nothing to do, is left out. Only plan and
build have runs counted, so an appetite on another phase holds nothing.

When a phase passes its appetite, on its 4th plan run or its 13th build run, the watch holds the request before its next
item goes to an agent. The watch knows a run's phase only once it ran, so a plan that uses its 3 runs goes on to the
build with no hold. The watch holds whenever the board's `dispatch` write is on, with `asks` on or off. None of its
items goes to an agent while the hold stands. One ask goes to the people who hold `release`, naming the phase and its
count. With `asks` off, the ask waits, and the first pass with `asks` on posts it. They reply on the request:

- `appetite 20`: 20 more runs from now for the phase the request is in, in place of the playbook's appetite, until the
  next `release`. That phase is the build once an issue below the request started or one of its runs was the build's,
  else the plan. The other phase keeps its playbook's appetite, and both counts start again.
- `release`: it goes on, and both counts start again at the playbook's appetites.
- `hold`: it stays held until someone says otherwise.

`appetite 20` and `release` both lift the hold, and the request goes on from where it stood. It counts as released
again. The sub-issues the hold moved to backlog go back to their states. Once an in-progress place is free, the request
takes one again, and its next items go to their roles' agents with no other word. A `release` that lifts a hold ends no
phase after the first. An epic held in its build goes on building, and its follow-ups phase stays open.

`appetite` needs the right to `appetite`, which is `release` until [people.yml](../workspace-management/people-and-rights.md#roles) names an `appetite`
role. From anyone else it is refused and changes nothing. A request without a playbook, or whose playbook gives
neither plan nor build an appetite, is never held this way, and neither is standing work.

## Zoom and exceptions

Watching and deciding are apart. What you see of the work is a read: it is on the ledger and in your inbox, and it asks
nothing. You are asked only on an exception.

### How much you see

Each item's impact class sets how much of it reaches the people who may `release`, as reads: the class's
[`depth`](../reference/rules/classes.md#classes) in `classes.yml`.

| depth | default classes | what you read |
|---|---|---|
| `full` | A and B | everything: each plan change, each `release`, `go` and `ship`, its merged change and its close |
| `accept` | C | its release and its acceptance: the `release`, `go` and `ship`, its merged change and its close |
| `result` | D and E | its result: its merged change, and its close, done or cancelled |

An item of an `accept` class is asked about at those points already. An item of a `result` class read at an `accept`
class is read there instead.

### The roll-up

An item belongs to a unit: its project, when the project has an outcome list, else its request and the issues under
it. The unit takes the class of its
highest item. With [`zoom.sensitive_d`](../reference/rules/playbooks.md#zoom) set, that many items of a class with `sensitive_reads_as` whose changes
merged on a path in `sensitive.yml` make the unit at least that class: with the default classes, class D items make it
at least class C. Each item reads at its unit's class when that shows more than its own.

### Zoom in

You can see more of a unit without being asked anything more. Set a zoom in one of 2 places:

- on a project: `zoom:` in its `## Outcomes` block
- on a request whose project has no outcome list: its board metadata key `zoom`, unless [`marks`](../reference/rules/playbooks.md#marks) names another

A zoom is one class, such as `zoom: C`: the unit's items read at that class. Or it is phases, such as `zoom: plan` or
`zoom: plan, build`:

- `plan`: every plan change reaches you
- `build`: every merged change reaches you
- any other phase of the item's playbook: the exit words of it that Mandately reads, `release`, `go` and `ship`

A zoom on phases reads those points and nothing else. Items of a `full` class still read everything. A zoom never asks,
never assigns anyone and never changes who decides.

Each read is a line on the item's row in the ledger, with the rule `zoom.read`, in the watch week too. Nothing is posted
on your board. The `inbox` tool lists the reads of the last 7 days under `Reads:`, apart from the asks, and then they
leave it.

### What brings you in

Each exception asks the people who may `release` once, on the issue it is about. The same one never asks twice. When it
no longer holds, its ask closes.

| exception | where it asks | what its ask offers |
|---|---|---|
| the plan's check fails | the check's own ask: read [The plan's check](three-checks.md) | what the check offers |
| a phase of a request passes its appetite | the request, which is held: read [When a request uses its appetite](#when-a-request-uses-its-appetite) | `appetite 20`: 20 more runs for the phase it is in. `release`: it goes on, and its counts start again. `hold`: it stays held |
| a task passes its cost cap | the task's issue: your budget's `task` cap in [prices.yml](../reference/rules/prices.md) | `hold`: its changes wait to merge. `go`: its work goes on |
| rework passes its line | the control issue, else the item whose close crossed the line | `zoom`: each plan change of that playbook's items reaches you while rework stays over its line. `ok`: nothing changes |
| a shift starts | the control issue | `ok`: it stands until its exit. `shift end`: it ends now |
| a shift ends | the control issue | `ok`: admission stays in its usual order. `shift`: it starts again |

Each is on the ledger with the rule `zoom.<kind>`, in the watch week too, and is asked on the first pass that may post.
An ask on the item may post once your board's `asks` write is on. An ask on the control issue waits for all 5 writes,
like the shift's own posts there: read [One write at a time](../integrations/multica.md#one-write-at-a-time). The check's, the
appetite's and the cost's asks are their own, so nothing asks twice. Reply `ok` or `zoom` with the word alone on the
first line of a comment on the issue, or choose its button in the Inbox or on the issue's page on your stack: read
[Inbox](../workspace-management/the-app.md#inbox). Only the people who may `release` can answer.

An item had rework when a review asked for changes on it or on its pull request, it went back into review a second
time, or it was reopened. Your rules stay as they are when you answer `zoom`: a change to them is a pull request.

Your answer to the rework ask stands for its playbook, not for one crossing. Rework that dips under the line and passes
it again asks nothing, and after `zoom` its plan changes reach you again. You are asked again once more of the
playbook's last `window` items had rework than when you answered. That ask names the answer it passed.

A shift your rules raise asks when it starts and when it ends. One you end with `shift end` asks nothing more.

## Read more

- [Playbooks](playbooks.md): the phases each playbook runs, with their appetites.
- [The plan's check](three-checks.md): what every plan change is checked for, and its ask.
- [`classes.yml`](../reference/rules/classes.md): each class's `depth`.
