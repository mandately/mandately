# Stages and milestones

A project moves along a path of stages your rules name, from the first to the last, and each stage ends on a person's
word. A milestone is a named point in a project's outcome list. The rules this page reads:
the stages, `projects.stages` in [`playbooks.yml`](../reference/rules/playbooks.md#projects), each with its `exit`, `who`,
`turns_on`, `stay` and `milestones`; a move, the ledger's `projects.moved` (`core/projects.py`); a milestone reached,
read from its requests (`milestones` in `core/projects.py`); and a playbook that runs at any stage without a release, `standing` in [`playbooks.yml`](../reference/rules/playbooks.md#playbooks).

## The stages

Your stages are a path, in order. Each one names the words that move a project on, who says them by impact class, and
the optional phases it turns on in every piece of work of a project at it. The last stage has no exit: a project ends
there. Here are the default's 3 stages:

```yaml title="the default playbooks.yml"
projects:
  stages:
    - name: new_development
      exit: [live]          # people use it: it moves on to business as usual
      who: {"*": owner}
      turns_on: []
      # stay: 21            # optional: after 21 days at this stage, its `who` is asked to move it on
    - name: business_as_usual
      exit: [retire]
      who: {"*": owner}
      turns_on: [check, switch_on]
    - name: retire          # the last stage: where a project ends, so nothing moves it on
      turns_on: []
```

| stage | what done means |
|---|---|
| new development | the product is live, with every item on its outcome list true |
| business as usual | the product keeps working and grows: every addition comes in as a feature request |
| retire | users moved off, data kept or deleted as your rules say, the service switched off |

A project in business as usual has users, so the check and the switch-on run in its epics there. Name your own stages,
as many as your projects move through, by pull request. Read [`projects`](../reference/rules/playbooks.md#projects) for each key.

Work of a `standing` playbook, such as an incident, starts without a release at any stage.

## When a project stays too long

`stay` is how many whole days a project may stay at a stage before it asks. Once a project has been at a stage longer,
the watch asks once, on an issue it files for it, whoever the stage's `who` names for the project's class. Their exit
word moves the project on, and `go` keeps it where it is. The default leaves `stay` out: set it from how long your
projects take.

## How a project moves

When Mandately first reads a project's block, the project gets a row on the ledger, at the stage the block names. From
then on it moves only on a person's word. On your stack's [Projects screen](projects-and-outcome-lists.md#the-projects-screen), the person the stage's
`who` names for the project's class presses the button that names the next stage, such as Move to Business as usual.
They say the stage's exit word there, such as `live`. The watch's next pass records the move: one line on the
project's row, `projects.moved`, from the stage to the next, with the person and their word. With the board's writes on, it then writes the new stage in the project's block.

A word from anyone else is refused on the page, with whose word it is. A move whose person lost the right, or whose
project moved on first, is recorded as refused and moves nothing. A change to `stage:` in the block on your board moves
nothing after the start: your board does not record who edits a project, so only the word on the page counts.

## Milestones

A milestone is a named point in a project's outcome list: the requests that reach it, and when it is done. You write
each one under `milestone:` in the project's `## Outcomes` block, one a line: its name, a colon, its requests by key,
then `; done when` and the test, in words.

```text title="a project's block with a milestone"
## Outcomes
stage: new development
outcome:
- Staff can refund part of an order
milestone:
- Partial refunds for staff: WX-12, WX-13, WX-14; done when support uses it on 10 orders
```

The watch keeps the milestones on each pass. Projects shows each one with its requests and where each stands, such as
"2 of 3 requests done". Once every request it names is closed and one of them is done, Projects shows the milestone
reached, as of the last request's close. The done-when stays your test: reached says the requests closed, and you judge
the rest. A milestone never moves the stage.

If you hold `release`, Add a milestone on the project's Progress tab adds, rewords or removes them, one a line as the
block writes it. The change is recorded as your word, and the watch's next pass writes it in the block on your board, as a change to the outcome list
is written.

A stage can offer milestones a project starts from: `milestones` under the stage in `playbooks.yml`, each a `name` and a
`done_when`. Add a milestone then offers each one, and Flows · Projects lists them under the stage.

```yaml title="a stage that offers a milestone"
projects:
  stages:
    - name: new_development
      exit: [live]
      who: {"*": owner}
      milestones:
        - {name: First customers, done_when: three teams use it for a week}
```

<!-- screens: app -->

## Read more

- [Projects and outcome lists](projects-and-outcome-lists.md): how to write a project's stage and outcome list.
- [Playbooks](playbooks.md): the phases a stage turns on.
- [How reports are derived](../insights/how-reports-are-derived.md#by-project-stage): the time projects spend at each stage.
