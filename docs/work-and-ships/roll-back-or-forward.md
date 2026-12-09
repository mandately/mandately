# Roll back or forward

After a deploy fails with its commit live, Mandately changes nothing on its own. It asks the people who hold `ship`
what happens next, and one of 2 words answers: `rollback` puts back what ran before, and `rollforward` keeps the deploy
and ships the fix with your next `ship`. Both are words of `core/commands.py`, and each needs the right to `ship`
(people.yml `roles.ship`). Which one the ask recommends is your ship.yml `deploy.recommend`, and a plane whose row says
`rollback: never` is never rolled back.

## The two words

| word | what it does | who may say it |
|---|---|---|
| `rollback` | puts back the commit of the deploy before the train's, in each repository whose deploy failed, else in each one the train deployed | the owner, and anyone under `roles.ship` |
| `rollforward` | keeps the deploy: nothing is rolled back, and the fix ships with the next `ship` | the owner, and anyone under `roles.ship` |

Say the word alone on the first line of a new comment, on the issue the ask is on, or name the request it is for, as
`release` does: `rollback WX-21`. Each may also be typed as 2 words, `roll back` and `roll forward`. A sentence that
starts with the word, such as "Roll back the migration first", decides nothing. An agent's word starts nothing, and
neither does the word of a person without the right.

The word works on the newest train for that issue that deployed something. It closes the train's open asks there, and
it is recorded on the train, with who said it and when.

- `rollforward` replies once on the issue: nothing is rolled back, and the fix ships with the next `ship`.
- `rollback` reads the commit of the deploy before the train's, from your git connection or else from the last
  successful deploy on your ledger. The GitHub connection does not roll back yet, so Mandately replies with that
  commit, and you roll back by hand. A repository with no earlier deploy on the ledger gets one line that says so.
- A deploy that carried a plane whose row says `rollback: never`, such as one with a database migration, is not rolled
  back, whoever says the word. The reply says why, and asks for `rollforward`.
- With no deploy Mandately started for that issue come back, the word rolls nothing, and one line says so.

## When a deploy goes wrong


Mandately asks the people who hold `ship`, on the issue where `ship` was said (with the train tables, on the train's
own issue), and changes nothing on its own:

| what happened | the train | the reply |
|---|---|---|
| a plane waits for a person's word | `stopped` | `go` with the request's key, or `hold` |
| the preflight found a required check that is not green | `failed` | `ship` again once it is green, or `hold` |
| a run of the same deploy workflow was still in flight after your `wait_min` | `stopped` | `ship` again, or `hold` |
| the release candidate failed its box check, without `pin` | `failed` | `ship` again once a fix landed or `recheck` changed, or `hold` |
| the release candidate failed its box check, with `pin: true` | `stopped`, waiting | nobody is asked yet: the role the row's `wake` names is woken; once a fix filed with `fixes_main` merges, the default pack's `repin` row asks you for a `repin`; a `repin`, a `hold` or the next daily ask ends the wait |
| a command of `preflight.runs` failed on your machine | `failed` | `ship` again, or `hold` |
| a command of `preflight.runs` had no answer within its `wait_min` | `stopped` | `ship` again, or `hold` |
| the deploy came back skipped or cancelled, or not within your `within_min` | `stopped` | `ship` again, or `hold` |
| the deploy failed, or a smoke check after it failed or did not end within your `within_min` | `failed` | `rollback`, `rollforward` or `hold` |
| the deploy's run shows the commit is not live: a row with `miss: not live` missed, or the run ended with no deploy | `failed` | `ship` again, or `hold` |
| the deploy's run missed another row of `deploy.steps`, or had not ended within your `within_min` | `failed` | `rollback`, `rollforward` or `hold` |
| the deploy carried a plane with `rollback: never`, and failed | `failed` | `rollforward` or `hold`. A `rollback` said anyway rolls nothing back, and one line says why |
| a job the run owes failed when it ran again, or is still owed after its last try | `shipped` | `rollforward`, `rollback` or `hold` |

The ask recommends `rollback`, or `rollforward` when your `deploy.recommend` says so.

When the `ship` was said on your control issue, as a reply to the daily ask is, these asks offer no `hold`. There
that word stops agents getting new work, so it is not an answer about one deploy. With no answer nothing more
happens, as each ask says.

With `pin: true` in `ship.yml`, a ship that waits on a failed release candidate is not rolled back: a `repin`, a `hold`
or the next daily ask ends the wait. Read [The pin](ships-and-the-daily-departure.md#the-pin).
