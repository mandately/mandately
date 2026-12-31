# How a change merges

Mandately posts one check on each pull request, the merge check. It says whether your rules let the change merge now,
and why. It counts the words people give, the Reviewer's review, the issue's class and consent, and the owner's paths.
A change it holds waits for the word it names, and it asks the people who give that word on the change's issue.

The rules it reads:

- `classes.yml` `merge`: whose word a class needs before its change merges. `go` waits for a person who holds `go` in
  `people.yml`, `review` waits for your Reviewer, and `alone` needs nobody's word.
- `sensitive.yml` `go_paths`: the owner's paths, which wait for the owner's go whatever the class. Read
  [The owner's paths](the-owners-paths.md).
- `classes.yml` `consent_scope`: which paths an issue's consent binds. A path outside it fails the check until a person
  who may release widens the consent with `widen`.
- `people.yml` `review_by`: whose review counts. Read [The Reviewer](the-reviewer.md).

Mandately itself posts the merge check, as code, so it takes no agent and no model. Its role is
[Merge check](../agents-and-automation/roles/merge-check.md) in your role register.

## Change it in the app

Settings > Company holds the rules the check reads: each impact class's `merge`, who holds `go` under People, and the
owner's paths. Change one setting, see the one line it changes, and open the pull request. Work > Pull requests shows
each open change, what the merge check said and why, and whose word clears it.

<!-- figure: pull-requests | Work > Pull requests: each open change, what the merge check said and why, and whose word clears it -->

## Which issue a change is for

A word counts on the change, or on the issue the change names. A change names its issue with the issue's key at the
start of its title, such as `ACME-12 Add search`, or in its branch name. On Multica, an agent's branch is
`agent/<agent>/<run>`, and Mandately reads that run's issue from your board. A key only in the description counts for
nothing: anyone can write one there.

A change that names no issue waits for a word on the pull request itself, and its check says so: "Waits for a go from
ann on this pull request, which names no issue." With a
[control issue](../reference/words-and-levers.md#the-control-issue), it is also asked on an ask issue under the control issue,
and a word there counts for that pull request alone. Read [Where it asks](#where-it-asks).

## A class that merges on `review`

On a class whose `merge` is `review`, the check waits for your Reviewer, and asks no person. It asks the Reviewer on the
change's issue, once for each new commit, and passes the change once the Reviewer's review at its latest commit passes
it. A push that changes its files waits for a new review. A commit that only brings the change up to date with its
base keeps the review: read [What stands when a change is brought up to date](#what-stands-when-a-change-is-brought-up-to-date).
A person's `go` passes the change too. Read [Merge after the Reviewer's
check](#merge-after-the-reviewer-s-check).

After the rounds of changes your rules allow, 2 by default, the check stops asking for reviews and waits for a person
who holds `release`. Read [Review rounds](review-rounds.md).

### Merge after the Reviewer's check

Set a class's `merge` to `review`, and its changes merge once your Reviewer passes them, with no person's word. This
one line is the switch for internal work:

```yaml title=".mandately/classes.yml"
classes:
  D: {name: internal and reversible, start: alone, merge: review}
```

The default pack keeps `alone` for D and E.

What happens to a change in that class:

1. The merge check waits for a review, and asks no person. It names the Reviewer: "Waits for a review from Reviewer
   at 3f2c1a9."
2. The watch asks the Reviewer on the change's issue, once for each new commit. The request starts the Reviewer's run.
3. The Reviewer posts its review with Mandately's `review` tool: `pass`, or `changes` with its findings.
4. The check passes once the Reviewer's latest review at the change's latest commit is a pass. A push after the pass
   waits for a new review. After `changes`, it waits for a new commit and a new review.

With more than one [review step](../reference/rules/lifecycle.md#review-steps), the check waits at the first step that has not passed
the latest commit and names that step's role. It passes once each step passed, in order. Name the state the last
step's pass moves the work to, such as `merge: approved`, or `review` for every step.

A change opened by a person who holds `session` is not sent to the Reviewer. Read
[A person's own session](#a-person-s-own-session).

A review counts only from the agent of a role that may `review` in your [role register](../agents-and-automation/roles/index.md). A file in
`.mandately/agents/` must define that agent, and `people.yml` must list it under `agents`: by its name, with its board
id mapped to that name under `aliases`. When more than one role may review, a step's `review.by` names the ones whose
review counts there, and [`review_by`](../workspace-management/people-and-rights.md#review-by) in `people.yml` names them for a step without one.

```yaml title=".mandately/people.yml"
agents: [Reviewer]
aliases:
  'multica-agent:7d1e4b2a-5c3f-4e8a-9b6d-2f0c8a1e3b5d': Reviewer
```

Only that board id counts as the Reviewer. The same line from a person, or from another agent, counts for nothing, even
from an agent named Reviewer on the board. A review names its commit by the full 40-character hash, as the request
gives it.

A `go` from a person who holds it passes the change too. A path in `sensitive.yml` still waits for the owner's go, and a
path outside the issue's scope still fails the check where [`consent_scope`](../reference/rules/classes.md#consent-scope) binds it. `consent_stands_for_go` stands for a person's go, not for the
review: a change inside its consent still waits for the Reviewer.

When no role may review, no file in `.mandately/agents/` defines its agent, or `people.yml` does not list it under
`agents`, the check stays pending and says why in one line. A person's `go` still passes the change.

## A person's own session

A change opened by a person who holds [`session`](../workspace-management/people-and-rights.md#roles) is their own session's work. Its issue's
consent does not bind it: the check reads neither the consent's `scope:` lines nor its `keys:` lines. It asks them for
no go and your Reviewer for no review, so your CI decides it. The check says so: "ann holds `session`, so ACME-12's
consent does not bind their own change: CI alone decides."

An agent's change never counts as a person's, even when people.yml lists the agent's login under `session`. A `hold`
and a box check still hold a session change. A session change to the owner's paths waits for the owner's own `go`, the
owner's own session included: a session pushes under its person's login, so the push alone is not the owner's word.

## What stands when a change is brought up to date

A change that is behind its base gets a new latest commit when it is brought up to date. When it still adds and
removes the same lines, it is the same change, and it keeps what [`update_keeps`](../reference/rules/classes.md#update-keeps)
names:

- **The review** given at the earlier commit, the Reviewer's and the Steward's. The check says so: "Reviewer passed it
  at 3f2a9c1, and 8d41e07 holds the same change, brought up to date." `changes` stands the same way.
- **A person's `go`** given since those lines last changed.

The Reviewer is asked once for the change, and a person once, however often main moves. A push that changes what the
change adds or removes is a new change: it waits for a new review or a new `go`. So does a merge of main that someone
resolved by hand in the change's own lines.

Mandately compares the change as your forge lists it at each commit. It is the same change when it touches the same
files and each file adds and removes the same lines, next to the same unchanged lines. Main may have changed the same
file somewhere else. Your forge may leave a file's lines out, as GitHub does once a pull request's diff is large.
Mandately then reads them with git, from where the change left main to the commit. A file with no lines to read, such
as an image, has to be the same file. A forge that lists neither keeps nothing, so each new commit is judged as new.

Built files are left out of that comparison. When your repo commits files a command builds, such as an app bundle
named by its content, a merge of main rebuilds them with new bytes. List them in [`built`](../reference/rules/classes.md#built):
a commit whose only new difference is its built files holds the same change, and keeps its review, its `go` and its
`ok`. Their sources are compared as before, and your CI proves the built files match them.

Copies of main are left out too. A branch can hold a file exactly as main holds it, such as a copy an agent's tool
committed. Such a file is no part of the change. When main changes it again, the branch's copy differs from main until
the change is brought up to date. That update takes main's new version, and the change keeps its review, its `go` and
its `ok`. A file counts as a copy when Mandately saw it equal to main's latest commit while the branch's latest commit
held it, or when the Lander found it equal to main at one of main's latest 300 commits in the commit it landed, written
there only by an agent's tool: the tool copied main as it was when its run started. A file the branch's own commits
edited, or set back to an older version of main, is part of the change. An update that drops it is a new change.

## What a change is judged on

The check judges what the change does to your main branch as it is now. A forge lists a pull request's files from the
commit where it left main. So a change that is behind main can show files that main has since taken with the same
content. Mandately leaves those out: they need no `scope:` line and no go from the owner, and the check never asks for
either. A file that differs from main is judged as before.

## What else holds a change

The check reads more than the words given. In this order, the first two only for a change that is not
[a person's own session](#a-person-s-own-session):

1. **A path outside the issue's consent** fails the check when the scope binds it. The consent is the issue's own
   and, unless [`consent_with_parent`](../reference/rules/classes.md#consent-with-parent) is off, that of each issue above it.
   The scope binds by default a path in
   [`go_paths`](the-owners-paths.md#go-paths), or every path with [`consent_scope`](../reference/rules/classes.md#consent-scope)
   `all`. A `go` changes nothing. A person who may release widens the consent with `widen` in reply to the check's
   ask, or with a `scope:` line (read [Widen it with a reply](../intake/consent.md#widen-it-with-a-reply)). A path in
   [`free_paths`](the-owners-paths.md#free-paths), such as an agent's `AGENTS.md`, is inside every consent.
2. **A credential name outside the issue's consent** fails it too. When the issue's consent has a `keys:` line, each
   credential name the change adds must be on it, and the check names the line it needs. A `go` changes nothing. A
   person who may release widens it with `widen` in reply to the check's ask, or with a `keys:` line. Read
   [`keys`](the-owners-paths.md#keys).
3. **A failed box check.** When the issue asks for a check on a test box, or a path the change touches runs one
   ([Checks a path runs](../work-and-ships/test-boxes.md#checks-a-path-runs)), the change merges only once the box passes its latest
   commit. A FAIL fails the merge check until a new commit or a new `recheck` value passes. While the box
   runs, a change that could merge waits for it. A pass carries over a commit that only brings the change up to date
   with its base: read [A pass carries over an update](../work-and-ships/test-boxes.md#a-pass-carries-over-an-update). A change in a
   repository no box readies waits for no box check, and the check says so: read
   [A repository no box readies](../work-and-ships/test-boxes.md#a-repository-no-box-readies).
4. **A cancelled issue** fails it: the change of cancelled work does not merge.
5. **A `hold`** keeps it waiting until a later `go`, or a word that lifts the hold: `release` or `appetite` by default
   (read [`hold`](../reference/rules/lifecycle.md#hold)). The `go` merges the change and starts no work.
6. **A parked issue, or a day to come** keeps it waiting: the issue is parked, or its `land_after` mark names a day
   still to come. The mark is a day written `YYYY-MM-DD`, alone or as the date of a date-time. Any other mark, such as
   `Dec 20` or `12/20/2026`, holds the merge until it is written as a day, and the check says so. Read
   [`waits`](../reference/rules/lifecycle.md#waits), whose `merge` row lists them. An issue that tries an outside
   pull request keeps it waiting for good: read [A trial of an outside change](#a-trial-of-an-outside-change).
7. **The owner's files** wait for the owner's go, as the owner's paths do: generated output, a file over `max_blob_mb`,
   and, on an issue with a `keys:` line, a file whose added lines GitHub does not show. Read
   [The owner's paths](the-owners-paths.md). A held workflow whose diff changes no secret, trigger or permission is
   cleared instead, and the check names what it read: read [`go_paths`](the-owners-paths.md#go-paths).
8. **A visual change's look.** When the issue's consent says `check: visual`, or its request's does, the change merges
   only once a person said `ok` to the look, the `test` ask on the issue or its request, after the change's latest
   commit, or to a look asked at that commit. A look is asked at the commit the builder handed in before the ask, so
   an `ok` given before the pull request opened counts when the pull request opens from that commit. Until then the check says "Waits for the look: `ok` on" and names the issue where the look is asked. Only a `test` ask opened since the change's lines last moved, or asked at its commit, counts as the look being asked. Any other open ask, such as an older look or a try of something else, does not: the check names the issue itself, and a reaction's `not ask_open` does not wait behind it. A
   change that waits for something else says it waits for the look too. While its box check is still to come, it
   waits for the box first and says so: the look is asked with the box's frames. `changes`, or any other reply, keeps it
   waiting for a new `ok`. The `ok` stands when the change is only brought up to date with its base, whatever
   [`update_keeps`](../reference/rules/classes.md#update-keeps) says. A push that changes what it adds or removes waits for a
   new look. With [`look_paths`](the-owners-paths.md#look-paths) set, only a change that touches one of those paths
   waits for its look. Any other change asks no look, and its check says so in one line naming `look_paths`. This holds
   for every `check:` line, the request's or an item's copy of it. The one exception is an item whose own `check`
   metadata says `visual`: it waits for its look whatever its change touches. Whoever plans the work sets that metadata
   on the one item whose look is owed on a change that draws nothing, such as colour values a person checks on a
   sheet. Never set it on every item: `plan` copies the request's consent onto each item, its `check:` line included,
   and that line keeps the `look_paths` rule. The look
   is then of those paths alone: the `ok` stands while the change adds and removes the same lines there, whatever
   moved in its other files. A push that changes a line there waits for a new look. Read
   [`check`](../intake/consent.md#the-lines). The builder asks the look with its frames. For host-session work
   ([`hosts`](../reference/rules/lifecycle.md#hosts)) no agent can be woken to ask it, so the merge check asks it: one
   `test` ask to the person whose work it is, on the issue, once while the change's lines stand. Their `ok` passes it,
   as an `ok` to a builder's look does. A look the session asked itself stands, and the merge check asks none.

When GitHub does not answer how large a change's files are, the change keeps its last check and nothing merges. The
next pass judges it again.

A red main is not on this list. A change that is green in its own checks merges while main is red. A change that is
red only where main is red waits for main at the merge: read [When main is red](../work-and-ships/landing.md#when-main-is-red). A
check you list in [`known_red`](the-owners-paths.md#known-red) holds nothing, and the merge check names the issue that
makes it green.

Where [`own_go`](../reference/rules/classes.md#own-go) is `false`, the `go` of the person who opened a change does not pass it. A
second person's does. The owner's go on the owner's paths is the owner's, whoever opened the change.

Where [`consent_stands_for_owner_go`](../reference/rules/classes.md#consent-stands-for-owner-go) is `true`, a path of
[`go_paths`](the-owners-paths.md#go-paths) that the issue's consent names as a file, in the consent the owner released,
has the owner's go already: the change asks nothing more for it. A folder or a glob that only covers it does not, nor
consent that someone else released or a release by delegation gave, nor a path in
[`never_consent`](the-owners-paths.md#never-consent).

A person's [deputy](../workspace-management/people-and-rights.md#deputy) gives their `go` where their standing consent covers the work. Its `go`
passes nothing on a change that touches people.yml, classes.yml, sensitive.yml, zones.yml, routing.yml or keys.yml,
a path [`never_deputy`](the-owners-paths.md#never-deputy) names, or a held workflow the workflow check
did not clear, nor on a change the deputy opened itself. A change a deputy opened is held to its person's standing
consent as well as its issue's: a path its `scope` lines leave out, or a credential name its `keys` lines leave out,
fails the check.

## A trial of an outside change

An issue can try a pull request that someone outside your team opened on another repository, such as your public
one, against your main. Its `public_pr` mark names that pull request, such as `owner/repo#12`: read
[`marks`](../reference/rules/playbooks.md#marks). Its change stays off your main:

- The Lander opens its pull request as a draft. Mandately merges no draft and brings none up to date.
- Its merge check stays pending, "Trial", at every head, after the Reviewer's pass too. A person who marks the draft
  ready changes nothing: the check still holds it.
- A review that asks for changes is not sent back to a builder, so nobody adds a commit to their change here. Its
  findings are for the person who opened the outside pull request, on that pull request. Their next commit is a new
  trial.
- The outside pull request merges where it was opened. Then your import brings that change in, as a change of its own.

The hold is a [`waits`](../reference/rules/lifecycle.md#waits) `merge` row, `{when: [mark.public_pr], then: trial}`.
Take it out of your `lifecycle.yml` and the check holds nothing for a trial. Its pull request still opens as a draft.

## Where it asks

The check asks on the change's issue too, so the people who decide see it on the board and in their Inbox, not only on
the pull request:

- **A word the change waits for**, such as the owner's go on the owner's paths or the `go` its class needs: one ask to
  the people who hold it, once for each change. A push that changes its files asks again. A commit that only brings
  it up to date does not. The word on the issue answers it.
- **A change outside its issue's consent**: one ask to the people who may release, naming the change and each line it
  needs. The reply `widen` gives them. It asks again only when the
  lines change. It closes once the consent holds them or the change leaves them, and a `hold` answers it.

An ask closes when its change closes. With the board's asks off, the check asks nothing on the issue. Read
[The board](../integrations/multica.md#its-settings).

The ask for a word names the change's latest commit and links its diff, where your forge gives the link. It says who
passed the change at that commit, from the ledger: the Reviewer, with the first line of its findings, or the Steward.
With a Reviewer in your rules and no review yet, it says so.

A change gets one ask issue for each word it waits for. A push that changes its files asks again on that same issue.
A closed one is opened again, it goes back to the person it asked, and one more comment asks with a question that
opens with "Asked again", the new commit and why. The
ledger keeps each asking as its own ask, so each answer is on the record.

A no, such as "not yet", closes the ask as declined. Closing its ask issue on your board answers nothing: the change
still waits for its word. Either way, the change is asked again only when a push changes its files.

A change that names no issue is asked on an ask issue under your control issue, assigned to the one person. Each word
the ask offers, `go` or `hold`, said there counts for that pull request alone. It is never the control issue's own
word, so it moves no lever and answers no other ask there. Without a control issue, the change keeps its ask in its
check, on the pull request.

## Who posts it

With `identities` in your git connection, the merge check counts only when the merge check's login posted it, and a status or
check run from one of your agents' logins counts for nothing. So an agent cannot turn a required check green, and
nothing merges on a merge check another login posted. Read [Git](../integrations/github.md#its-settings).
