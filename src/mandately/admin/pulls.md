<!-- area: 420 Work Pull requests -->
<!-- counted: 30 Pull requests -->
<!-- count says: 10 Beside Pull requests, it is the changes held for a person's word. -->
<!-- in docs/workspace-management/the-app.md: app 60 -->
## Pull requests

Pull requests, under Work, shows each open change and what the merge check said of it at its latest commit. It reads
your ledger, so it comes from your stack, on its page or through `mand admin`, and says when it was read: "As of 10:42", with Read again. Mandately
judges nothing again here: each row is what the watch's last pass posted on the pull request, and why. Every row names
the rule that decides it, with its file, such as `classes.yml classes.C.merge` or `sensitive.yml go_paths`.

From the top:

| part | what it shows | the rule |
|---|---|---|
| Four numbers | held for a word, with how long the oldest has waited; checking, the changes whose merge check passed and whose required checks run; changes asked, with the round; merges today, alone or on a go, and how many of those alone merged on the Steward's pass | `core/metrics.py` `merged` |
| A check on the known-red list | "A required check is on the known-red list: e2e-flaky. The verdict says so and does not hold #97 on it.", with the issue that makes it green | `sensitive.yml` `known_red` |
| Checks that never started | "Checks never started on #99 at 9999999.", with when its merge check passed and what was done once: brought up to date, or its builder woken for a conflict | `lifecycle.yml` `change.unstarted_after_min` |
| Each open change | the pull request, its issue and title (a rule change Mandately proposed says so: what it changes and the answers behind it, such as "go was answered the same way on WX-650, WX-651 and WX-652"), its class by name, the merge check as three marks (CI, Review, Go), why in one sentence, and who clears it: a person's circle, an agent's square named by its role, or "-" when a check or a rule does | the rule of its verdict: `classes.yml` `classes.<class>.merge`, `review_rounds` or `consent_scope`, `sensitive.yml` `go_paths`, `keys` (a credential name outside the issue's `keys:`) or `steward`, `lifecycle.yml` `waits.merge` or `hold.lifted_by`, `selection.yml` `refused` (the forge would not merge it), `core/integrator.py` `integrator.red`, `core/minter.py` `verdict_of` (the box check), or `core/watch.py` `UNJUDGED` (a commit the watch could not judge yet) |
| What the Integrator did | each record of the last 7 days, newest first, in the words it was recorded with: each merge, alone, on a go or on the Steward's pass; each change brought up to date with its base; each merge the forge refused, with the forge's reason; and each red, fresh run, recovery and land set it told | `core/integrator.py`, each by its rule, such as `integrator.merged` or `integrator.refused` |
| Rule proposals | each rule change Mandately proposed whose pull request the watch has not read as a change yet: its title, its pull request, the answers behind it, and what decides its merge as Mandately recorded it when it opened it: the owner's go, or the merge check | `core/proposals.py` `forming` |

The list groups the changes by whom they wait on: a person, an agent or a rule. A change none of those holds waits
for its checks. A group shows only while it holds a change, and a number above the list that names a group opens it
alone.

The CI mark reads what the Integrator kept: it reads a change's required checks only once its merge check passes. Before
that the mark says "CI not read yet". A change whose merge check passed and that the forge would not merge says
"Merge refused", and its line gives the forge's reason as the Integrator kept it: "Not merged at 7777777: Base branch
requires signed commits."

A change the Steward passed at its latest commit says so, and one of an owner's path it asked changes of says the
Steward asked for changes before it waits for the owner's go. Its rule is `sensitive.yml` `steward`.

A change that waits for a `go` shows `go` beside the people who may give it. It follows the pattern for a word above:
kept on the ledger as you, said on the change's issue, and recorded on the watch's next pass. The merge check counts a
`go` on the issue the same as one on the pull request. A word you said shows as said at once. Only a person who holds
`go` in `people.yml` may say it, and on an owner's path only the owner. For anyone else the button is switched off,
naming who may. A change outside its issue's consent shows `widen`, which only a person who holds `release` may say.
Whose word a class needs before its change merges is [`classes`](../reference/rules/classes.md#classes), and how many rounds a review may ask is [`review_rounds`](../reference/rules/classes.md#review-rounds).
