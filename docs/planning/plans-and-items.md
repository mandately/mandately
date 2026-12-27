# Plans and items

A released request becomes work through its plan: the agent of the role that plans files its items, in the order they
are built, and each item goes to its role's agent once it may start. The rules this page reads: who may plan, the
`plan` word in [the role register](../agents-and-automation/roles/index.md#what-a-role-may-do), and each role's
[`capacity`](../agents-and-automation/roles/index.md#capacity); whether an item is released with its request, `released_with_parent` in
[`classes.yml`](../reference/rules/classes.md#released-with-parent); a run that never started, `run.starts` in
[`lifecycle.yml`](../reference/rules/lifecycle.md#run); and what every plan change is checked
for (read [The plan's check](three-checks.md)).

## The plan and its items

A released request with no plan goes to the agent of the role that plans, once, as a slot frees up: the Planner in the
default roles, or your Conductor when it may `plan`. It calls `plan` from its run on the request, with the items in the order they are built. Each item has a title,
the brief it is built from and the role it goes to. It may also name what it serves in `serves`: the outcome item of the request's project by its number in its outcome list,
such as `2`, or the key of an issue a `standing` row names. An item without `serves` is still filed. Where the
request's project has an outcome list, it is then asked about (read
[The plan's check](three-checks.md)). Once the request's matrix is
on it, an item names the cell it fills in `cell`: an inventory line and a column. One with no cell is asked about on
the item (read [The matrix of a breakdown](../reference/rules/playbooks.md#the-matrix-of-a-breakdown)).

An item names what it waits on in `after`: an item above it by its number in the list, and an issue outside the plan
by its key, such as `WX-12`. Both go into its `after` mark and on its plan line, and it starts once each one's work is finished: its
change merged, or it closed.
With `after_kind: code`, it starts once their code is live where it runs. A key is refused, and nothing is filed, when
it is no issue on your board, the request, an issue above it or the item itself. It is refused too when that issue
waits back on the item, through its own `after` or a request's items, as a request closes only once its items do. The
refusal names the chain, such as `WX-8 -> WX-40 -> WX-41 -> WX-8`: name the one item it waits on instead. A day or a
time it waits until goes in `waits_on`, such as `2026-11-19: the store's review`. An issue's key there is refused, as
an issue goes in `after`. A person is refused too: a wait on a person is the ask to them, raised once the item is
filed.

An issue under an open request is an item of that request. An issue under work that plans nothing is a request. That
is host-session work, an ask or a step, or an issue that was done or cancelled before it was filed and whose plan
leaves it out. If your board removes an issue's parent, it is a request from the next pass on.

Under host-session work, the items `plan` files are requests until its plan names them. No pass gives one to plan
while the run that filed it is still on its parent. One its run leaves on no plan stays a request, and goes to plan.

`plan` files each item as a sub-issue of the request. An item starts unassigned in your board's todo status, so no run
starts, with its role and what it waits on in its metadata. It carries the request's consent as written: the block in
its description and every block a person who may release added, such as a confirmed draft. So an item never reaches
past its request. An item's consent is its request's, so a brief that names its own is refused. The files an item
changes are the `scope:` lines of its brief instead, one `scope: <repo>:<path>` line for each, outside any consent
heading. Its box checks are read from them: before its change is open, an item with none is asked no other issue's
check, and nothing more, as its request's block names none of its files. A line with a wildcard, such as `tests/*`, reaches another
issue's check only through a file its brief names in code, such as `tests/a.py` (read
[What a filing names](../work-and-ships/who-starts-first.md#what-a-filing-names)).
Then one comment on the request lists the plan:

```text title="the plan on WX-7"
Plan for WX-7, in order:
1. WX-31 for Builder, serves 1: Mirror the login form
2. WX-32 for Builder, after WX-31, serves 1: Wire the form to the api

Each item goes to its role's agent when it is released, what it waits on is closed and a slot is free.

Planned through Mandately's `plan` tool.
```

The watch keeps the plan on the ledger when it reads that comment. A plan counts only when the agent of a role that
may plan posted it. The same words from a person or a builder count for nothing.

With your board's writes on, each pass of the watch then gives the items to agents, in plan order. An item goes to the
agent that acts as its role, so its run starts. An item in your board's backlog also moves to todo in the same write.
That happens when:

- the item is a sub-issue of the request. A key the plan lists from another issue is never given, and the watch
  reports it
- nobody has the item yet
- the item and its request are released, neither waits on a date or a person, and neither is on hold
- the work of every item and issue its `after` names is finished
- the item serves the outcome. One that serves nothing waits until a person says `release` on it
- the plan that listed it names no paid step, or its own step is approved. A plan names one with `spend`: the pot, the
  estimate and what it buys (read [Pots](../reference/rules/prices.md#pots))
- the agent's seat is not at its usage limit. After the reset, or once another seat is lent to it, a pass gives the
  item (read [Usage limits and lending a seat](../workspace-management/how-rules-work.md#usage-limits-and-lending-a-seat))
- the agent has a free slot: its role's `capacity`, less the agent's runs still going and the items given to it that
  no run has started on. A run whose end never came stops counting at its limit (read
  [End a run with no end](../reference/rules/lifecycle.md#end-a-run-with-no-end))
- with a `selection.yml`, its request is admitted by your rows (read
  [Starting work by the rows](../work-and-ships/who-starts-first.md#starting-work-by-the-rows))

A run that a person's word alone woke holds no slot: it ends without working (read
[When a person speaks on an issue](../agents-and-automation/the-wake-hook-and-the-brief.md#when-a-person-speaks-on-an-issue)).

An item is released with its request when your `classes.yml` says `released_with_parent: true`. With it, a sub-issue
of standing work is released too, before the standing work starts. Without that line,
an item on its request's plan is released with the request when it names the outcome item it serves, or when the
project has no outcome list. An item a plan names before its request is released, as an epic's shape files them,
starts with that release too, and is given once it comes. Any other item of a class that needs a `release` waits for
its own. Each item is given once, and the ledger records it. A
write your board refuses is tried again on the next pass. A `hold` on the request stops new items until a person says
`release` again, or `appetite <n>` (read [`hold`](../reference/rules/lifecycle.md#hold)). A `go` or a `ship` leaves it on hold. A request that has used its playbook's appetite is held the same way, and its people are asked (read
[When a request uses its appetite](appetite-and-zoom.md#when-a-request-uses-its-appetite)). On the [control issue](../reference/words-and-levers.md#the-control-issue), a `pause` lets only expedite items be
given and a `stop` none, until `resume`. Read [Capacity](../agents-and-automation/roles/index.md#capacity) for how a role's slots are set.

`plan` refuses, with the reason, and files nothing when:

- the run is not the agent of a role that may plan, or it is a person's session
- the request is not released, or it is on hold
- an item's role is not in your register, or it takes no items
- an item waits on one that is not above it in the list
- 2 items have the same title
- the text looks like it holds a credential
- an item's title or brief has its own consent heading, like `## Consent`: only a person sets consent
- your board cannot file items

When 2 items name the same file and neither waits on the other through `after`, they may run at once and conflict.
`plan` files them and adds one line for each such pair to its answer: the 2 keys, the file, and what to do. Give one
an `after` on the other, or make the shared piece its own item first. A file is one the `scope:` lines of an item's
brief name, never its consent block, or else a path its title or brief names in code, such as `src/app/login.py`. The line is a note, never a
refusal: a brief may name a file it only reads.

A second call with the same items files only those whose titles the plan lacks. If your board stops part way, the
plan lists the items filed so far, and a second call files the rest.

If your board files the items but refuses the plan comment, the items are on no plan and no agent gets them. `plan`
then refuses with the key of each one. Call it again with the same items and those keys in `filed`. It files none of
them twice and posts the plan. A key in `filed` must be a sub-issue of the request with the title of one of the
items, or the call files nothing.

## When a run does not start

Giving an item to an agent should start its run, and so should an agent's comment that mentions another agent. The
watch checks that one did. On a pass at least 5 minutes later (`within_min` of `run.starts` in
[lifecycle.yml](../reference/rules/lifecycle.md#run)), it looks for a run of that agent on the issue: on the ledger, then on your
board, where a run still queued counts. When there is none:

- it records that on the issue, once
- `mand health` shows it until a run starts or the issue closes
- with your board's `dispatch` writes on, it wakes the agent again with one comment on the issue that mentions that
  agent alone: once by default, or `retries` times, `every_min` apart. It never wakes it more for the same assignment
  or mention. While a `hold`, `pause` or `stop` stands, or the agent's seat is at its usage limit, the wake waits until
  that ends

A person's own mention of an agent is not checked: they see whether it answered.

## The plan's checks and your test command

When `lifecycle.yml` names your `test_command` (read [`lifecycle.yml`](../reference/rules/lifecycle.md#tests)), the watch reads how each
item's brief says it is checked. A brief that runs a narrower command on test files, or names test files without the
command, is listed in one note on the request. The note mentions nobody and nothing waits on it: a brief may run less
on purpose, and says why.
