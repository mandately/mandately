# Playbooks

A playbook fixes the phases and who decides at each exit. How the work splits is your agents' job. Each item on your
board runs one playbook, and the default pack has 5.

The rules this page reads: your playbooks, `playbooks` in [`playbooks.yml`](../reference/rules/playbooks.md#playbooks), each
with its `phases`, its `done` and each phase's `appetite` and `exit_check`.

## What a playbook fixes

A playbook names the phases an item goes through, in order. For each phase it says:

- what the phase produces, such as a pull request and a summary
- the words that end it, its exit, such as `go`
- who says those words, by impact class

It leaves the rest to your agents: which tasks a phase takes, their order, and how a large item splits. That is your
agents' plan. Read [How a plan becomes work](plans-and-items.md).

Here is the change playbook, as the default pack writes it:

```yaml title="the default playbooks.yml"
playbooks:
  change:
    when: One piece of work in one lane, such as a bug fix or a small feature.
    done: [tests, check]    # a matrix's columns, where a project's block lists an inventory
    phases:
      - name: release
        produces: [the consent, its scope and keys, the outcome item it serves]
        exit: [release]
        who: {"*": release, D: alone, E: alone}
      - {name: plan, produces: [a brief, a dispatch], appetite: 3}
      - name: design
        produces: [the first render on the branch, on desktop and phone, light and dark]
        exit: [ok, changes]
        who: {"*": owner}
        optional: a surface people see (a site or docs page, a screen, an email), or the consent names visual
      - {name: build, produces: [a branch, a pull request, a summary], appetite: 12}
      - {name: review, produces: [an approved commit, review notes]}
      - name: merge
        produces: [the merged change]
        exit: [go]
        who: {"*": go, D: alone, E: alone}
      - name: follow_ups
        produces: [each leftover added to the outcome list, parked on its event or dropped]
        exit: [release, park, drop]
        who: {"*": release}
```

Read the merge phase from its `who`: class D and E changes merge alone, and every other class waits for a person who
holds `go`. The design phase runs on a surface people see: the owner looks at the first render on the branch, and
says `ok` or `changes`.

`appetite` is how many agent runs a phase may take before a person is asked. The default's 3 runs to plan and 12 to
build are placeholders: `mand defaults` reads yours from your ledger, and once a month proposes them as one pull
request. Read [Numbers from your ledger](../agents-and-automation/the-schedule.md#numbers-from-your-ledger). A request that uses its playbook's appetite is held,
and the people who hold `release` are asked: `appetite 20` gives it 20 more runs. Read
[When a request uses its appetite](appetite-and-zoom.md#when-a-request-uses-its-appetite).

## The 5 playbooks

| playbook | when it runs | its phases, with the words that end them |
|---|---|---|
| `change` | One piece of work in one lane, such as a bug fix or a small feature. | release (`release`), plan, design (`ok` or `changes`), build, review, merge (`go`), follow-ups (`release`, `park` or `drop`) |
| `epic` | An outcome that splits into several builds, across repositories or stages. | shape (`release`), plan, design (`ok` or `changes`), build, check (`ok`), ship (`ship`), switch on (`on` or `stay_off`), follow-ups (`release`, `park` or `drop`) |
| `measurement` | A question answered by a run or a read, ending in a choice. | question (`release`), measure, read, decide (`adopt`, `stay` or `stop`) |
| `incident` | An alert from production. | alert, diagnose, act, close, fix |
| `rollout` | What reaches users, one train per channel. | collect, pin, verify, ship (`ship`), live check |

A phase without exit words ends on its result. A phase may also hold rows that say whether what it produces is on the
record, and it does not end until they do: in the default epic, the shape waits on a full matrix of its breakdown, the
check on a box check that passed on its release candidate, the ship on the check, and the follow-ups on a close note
with its watch list.
Read [When what a phase produces is its exit](../reference/rules/playbooks.md#when-what-a-phase-produces-is-its-exit). An epic's
ship ends once it ships whole: a train that carries its own change while its items are open leaves it in its phase.
Read [Which phase an item is in](../reference/rules/playbooks.md#which-phase-an-item-is-in). A
description that changes after its plan sends an epic back to its shape, held until a person releases the plan it is
shaped again with. Read [When work goes back to be shaped again](../reference/rules/playbooks.md#when-work-goes-back-to-be-shaped-again).

Some phases run only when they are needed:

- design, in change and epic: on a surface people see, or when the consent names visual
- check, in epic: when the consent names visual, copy or data
- switch on, in epic: for a staged switch-on, with a read against a bar set before
- act, in incident: when only a person can act

An incident starts without a release, because its playbook is `standing`. Its fix is a change of its own, filed apart
from the incident.

A product in business as usual has users, so the check and the switch-on run by default there. Read
[Stages and milestones](stages-and-milestones.md).

## Kinds of work

Every item has a kind of work, feature, defect, risk or debt, apart from its playbook. Read
[Kinds of work](kinds-of-work.md).

## What Mandately does with them today

- It records each item's kind and playbook on its row in the ledger, and each later change.
- It counts an item of a `standing` playbook, such as an incident, as work that serves an outcome. Read
  [The plan's check](three-checks.md).
- It reads which items are ships from the `ship` mark: in the default, an item whose playbook is `rollout`.
- It names a mistake in your file by its file and key.
- Its report shows run cost by kind of work beside the mix you intend, the items re-typed and rework by playbook. Read
  [By the outcome layer's rules](../insights/how-reports-are-derived.md#by-the-outcome-layer-s-rules).
- It reads which phase each item is in from the ledger: the words said and the pull requests, merges and deploys
  recorded. Read [Which phase an item is in](../reference/rules/playbooks.md#which-phase-an-item-is-in).

The words at the release, the merge and the ship come from your [impact classes](../reference/rules/classes.md) and
[the owner's paths](../reviews/the-owners-paths.md).

## Change a playbook

Change a playbook with a pull request, like any other rule.

::: steps
::: step Copy the default
Copy [the default](../reference/rules/playbooks.md#the-default) into `.mandately/playbooks.yml`. Your file replaces the default
whole, so keep each playbook you use.
:::

::: step Make your change
Set an appetite from your own month, give a phase other exit words, or add a playbook under a new name. Read
[`playbooks.yml`](../reference/rules/playbooks.md#settings) for every setting.
:::

::: step Check it
Run it in the repository that holds your rules:

```bash
mand report --unmerged
```

It reads the files in `.mandately/` instead of the rules on main. A mistake is named by its file and key:

```text title="Output"
mand report: Your rules have a mistake in playbooks.yml: playbooks.change.phases[3].appetite is a whole number of agent runs, 1 or more. Fix it by pull request, then run this again.
```
:::

::: step Open the pull request
Open a pull request with the file. In the default pack, `.mandately/*` is one of the owner's paths, so it merges on
the owner's `go`. Your new playbooks count from the merge: every job reads the rules merged on main.
:::
:::

## Read more

- [`playbooks.yml`](../reference/rules/playbooks.md): every setting in `playbooks.yml`, and the default in full.
- [The plan's check](three-checks.md): what Mandately checks each time a plan changes.
- [Appetite and zoom](appetite-and-zoom.md): how many runs a phase may take, and how much of the work you see.
- [The shift](../work-and-ships/the-shift.md): when defects and risks start first.
