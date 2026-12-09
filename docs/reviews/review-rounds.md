# Review rounds

A review that asks for changes sends the work back to the builder. Your rules cap how often that happens on one issue.
Past the cap, a person decides: another round, the change taken over, or a stop. So a builder and a reviewer that
disagree never loop on their own.

The rule is `classes.yml` `review_rounds`: how many rounds of changes a review may ask for on an issue before a person
decides. Without it, the cap is 2, Mandately's own default, `core/policy.py` `ROUNDS`. A
[review step](../reference/rules/lifecycle.md#review-steps) in `lifecycle.yml` may set its own number as `review.rounds`. The
people asked past the cap are those who hold `release` in `people.yml`.

## Change it in the app

Flows > Pull requests, under What the merge check holds: change the rounds a review may ask for, see the one line it
changes in `.mandately/classes.yml`, and open the pull request. Without a value there, the screen says 2, from
`core/policy.py` `ROUNDS`.

<!-- figure: merge-check-holds | Flows > Pull requests, Merge check: the rounds of changes a review may ask for, from Mandately's own default `core/policy.py` `ROUNDS` -->

## What a round is

A round is one send-back: every `changes` your Reviewer gives until the work acts on them, whatever commits they name.
An issue with 2 changes, such as 2 repos that land together, spends one round when both go back at once. A `changes`
starts the next round once an agent that reviews nothing has started a run on the issue or moved it since the round
began, or a change got a new commit since then.

Each review step counts its own rounds. With 2 steps, such as the Conductor's review against the brief and then the
Reviewer's review of the code, each may send the work back up to its own cap.

## Rounds of changes

Two rounds of changes go back to the builder, as `review_rounds` says by default. The third asks a person:

1. Your Reviewer sends the work back a third time. Mandately records the review and asks the people who hold
   `release`, once, on the issue.
2. The merge check waits for them: "Waits for a person after 3 rounds of changes." Nobody is asked to review the next
   commit.
3. They answer with one word. `release` gives one more round: the builder is woken once with the findings, as for a
   round within the cap, and the Reviewer reads the next commit. Another round of changes asks again. A `release`
   answers every round that began before it, so one said after a later round began answers that round too. A `go`
   takes the change over: it merges on that word. `hold` stops it until a later word.

The ask recommends no word. Only a person can weigh the findings against the brief, so a later review answers the ask
in no round, a pass included.

The round past the cap is recorded on the ledger with the rule `classes.review_rounds`, and the ask is one that holds a
merge (`blocks_merge` in [Which asks reach a person](../reference/rules/lifecycle.md#which-asks-reach-a-person)).

## Whose review counts

The review a round counts is the one your rules make count. A review step's `review.by` names the roles whose review
counts in that step, and `people.yml` `review_by` names them for a step without one. With `review_by: [Conductor]`,
the Conductor's review is the one that counts, and a review from any other role counts for nothing, even from a role
that may review:

```yaml title=".mandately/people.yml"
review_by: [Conductor]
```

Read [The Reviewer](the-reviewer.md) and [Review steps](../reference/rules/lifecycle.md#review-steps).

## Change it

A review may send the work back once before a person decides:

```yaml title=".mandately/classes.yml"
review_rounds: 1
```
