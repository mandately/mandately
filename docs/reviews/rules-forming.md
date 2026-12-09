# Rules forming

When people give the same answer to the same ask on issue after issue, the rule asks for a word they always give.
Mandately then proposes the change, and the owner decides.

The rule that forms is a line of `classes.yml`: a class's `start` or `merge`, set to `alone`. A phase's exit can form
the same way, from its `who` line in `playbooks.yml`. The pull request changes `.mandately/`, which the default pack's
`sensitive.yml` `go_paths` holds, so it merges on the owner's go.

## Change it in the app

Inbox, on its Rules forming tab, and each phase of Flows > Issues that a word ends show each change forming with its
count toward 3 ("2 of 3"). Propose opens the pull request at once, Not now holds it until the next same answer, and
Never propose this stops the count until Undo. Read [The app](../workspace-management/the-app.md).

## When a rule forms

Once an ask has been answered the same way on 3 different issues, the watch opens one pull request. It sets that
class's `start` or `merge` to `alone`, on its one line of `.mandately/classes.yml`, and keeps every other line and
comment. The pull request lists the 3 issues, who answered and when, and the line before and after.

The same ask is the same rule line, such as `classes.C.start`, answered with the same word. Each issue counts once,
and so does a word said once for several issues. Only asks a person answered count: never a `hold`, an ask about work
past its time limit, or an ask an agent raised.

The default pack's `sensitive.yml` holds every file in `.mandately/` for the owner's go, so the pull request merges when
the owner says `go`.

[The app](../workspace-management/the-app.md) shows each count toward 3 ("2 of 3") on Inbox and on the Release and Merge steps. A
person who holds a right can press Propose at 3, and the app opens the same pull request at once, through the watch's
own git connection. The pull request says who asked for it in the app. The watch then opens nothing more for it.
Not now holds a change that is ready until the next same answer. Never propose this stops counting an answer, until
someone presses Undo. [The app](../workspace-management/the-app.md) says more.

- Merged: work in the class starts or merges alone from then on, and those asks stop.
- Closed without a merge: the rule stays as it is. Mandately proposes it again only after 3 more answers like these,
  given after the close.
- With the git connection's writes off, as in the watch week, Mandately records what it would propose on the
  [ledger](#rule-proposals-on-the-ledger) and opens nothing. The first pass with writes on opens it.
- With `mand watch --unmerged`, the rules come from the files in `.mandately/` on your machine. A pull request built
  from them would carry every edit you have not merged, so Mandately records the proposal and opens nothing.
- Changed by hand before it opens: if you set the rule to `alone` yourself, or to another word, Mandately closes the
  proposal it recorded and opens nothing.

Two things are never proposed:

- An ask for a path in `sensitive.yml`: those paths always need the owner's go.
- A class listed above `default`. The file lists the classes highest first, so in the default pack A and B always
  stay with a person.

Your control plane's admissions can also widen a class, when your rows agree with them often enough. Read
[Widening on evidence](../work-and-ships/who-starts-first.md#widening-on-evidence).

`mand health` shows each proposal whose pull request is still open.

## Rule proposals on the ledger

A `proposal` row is one change to your rules that the watch proposed, because an ask was answered the same way on 3
issues (read [When a rule forms](#when-a-rule-forms)), or a phase ended on the same answer
on 3 items of one class (its `who` line in `playbooks.yml`, read more under
[Which phase an item is in](../reference/rules/playbooks.md#which-phase-an-item-is-in)). It names its pull request, the line before
and after, and the asks or answers it counted. A widening on your control plane's comparisons names its counts instead
(read more under [Widening on evidence](../work-and-ships/who-starts-first.md#widening-on-evidence)). Its transitions carry these rules:

| rule | when |
|---|---|
| `policy.would_propose` | nothing was opened: the git connection's writes are off, or the rules were read with `--unmerged`; recorded once |
| `policy.proposed` | the pull request is open and waits for the owner's go |
| `policy.merged` | the pull request merged, or your rules read `alone` already |
| `policy.declined` | the pull request closed without a merge, or, before it opened, your rules changed to ask for another word |

A person's word on a change that is forming, given in [the app](../workspace-management/the-app.md), is a `proposal` row of its own,
`policy:<rule>/<word>` (`/evidence` for a widening), which never closes. Its transitions carry the person and the time:

| rule | when |
|---|---|
| `policy.not_now` | Not now: the watch opens nothing for the change until the next same answer, or a Propose |
| `policy.never` | Never propose this: the answer stops counting toward the change |
| `policy.undo` | Undo of either: the change counts again, without the answers given while Never propose this stood |
