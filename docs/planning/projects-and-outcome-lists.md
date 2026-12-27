# Projects and outcome lists

A project is what your team works towards: a project on your board, with the stage it is at and its outcome list, what
must be true at its end. Only a person changes the list, and each change is recorded. The rules this page reads: the
`## Outcomes` block in the project's description, read by `core/playbooks.py` `block`; the stages a project moves
through, `projects` in [`playbooks.yml`](../reference/rules/playbooks.md#projects); and a board project that holds only
incidents, `fixes.projects` in [`lifecycle.yml`](../reference/rules/lifecycle.md#fixes), where a change for any of its issues
counts as a fix.

<!-- figure: projects | Now > Projects: each project with its stage, its outcome items done of the total, and the items with no path. -->

## Projects on your board

A project is a project on your board with a stage and its outcome list: what must be true at its end. Only a person
changes the list. `mand start` makes your board's first project when it has none, named for your repository, at stage
new development and with no outcome list yet. Write both in the project's description, under the heading `## Outcomes`:

```markdown
## Outcomes
stage: new development
outcome:
- Your first team runs the watch on its own machine
- The first week's report reads from the ledger alone
zoom: plan
```

`stage` is one of your [stages](stages-and-milestones.md), in words, such as new development: the stage the project starts at.
`outcome` takes one item a line, as a list under it or as `outcome:` lines of their own. `zoom` is optional: how much of
the project's work reaches you, as one class, such as `C`, or phases, such as `plan` or `plan, build`. Read
[Zoom and exceptions](appetite-and-zoom.md#zoom-and-exceptions). `inventory`, `done` and `dropped` are optional: the rows and columns of
[the matrix of a breakdown](../reference/rules/playbooks.md#the-matrix-of-a-breakdown). A mistake in the block is named by its key.

The block was headed `## Initiative` before 10 November 2026. That heading still reads the same, and
[`mand ready`](../getting-started/on-a-multica-you-run.md#check-the-setup) names each project that uses it: rename it to `## Outcomes` in the project's description.

Mandately reads your board's projects once on each pass of the watch, and keeps a project's list when it next reads an
issue in it. A request keeps the list it was released with. Your board does not record who edits a project, so a later change to the list asks
you once, on the project, before plans are checked against it. One `release` agrees it for every request that carries
the list. Read [The plan's check](three-checks.md).

A person who holds `release` can also change the list or the zoom on your stack's [Projects page](#the-projects-screen).
That change is recorded as their word, so it asks nothing: the watch's next pass writes the block on your board, and
plans are checked against the new list from then on.

An issue names the item it serves by its number, in its `serves` metadata. When a change from the Projects page removes
or reorders items, each issue of the project takes its item's new number, open or closed. The same pass says so on the
issue in one line. An issue whose item was removed loses its `serves`, and that line asks for a new one. An item
reworded in place keeps its number. A plan line keeps the item it named, whatever its number becomes.

A plan line for the request itself serves the item its own `serves` names, when that is an item of the list.

At the last stage, such as retire, nothing moves the project on. An item that no done issue serves reads dropped, by
the word that moved the project there, and is not flagged.

<!-- screens: app -->
