---
name: testmap
description: Load before you write or review a change, to find the checks that cover it. Holds your team's testmap (which check covers which kind of change, where it runs and what its evidence is) and what to do when no row covers your change.
---

# Testmap

Which check covers which change. A builder reads it before handing off, to run every check the change needs. A
reviewer reads it to see that each of those checks ran and left its evidence.

## Your team's map

One row for each kind of change. The rows are your team's: what your product needs checked. Fill in the blanks before
you merge this skill, and keep the map current in the change that adds a check.

| When a change touches | The check | Where it runs | Its evidence | Who looks |
|---|---|---|---|---|
| _Fill in: a path pattern, such as `api/**`, or a kind of change, such as a database migration._ | _The command._ | _Locally, in CI or on a test box._ | _What goes on the issue: the output, a report, screenshots._ | _An agent, or a person for what users see._ |
| _Fill in._ | | | | |

## How to use it

- **Builder:** before you hand off, find each row your change touches. Run the local checks after you commit, so they
  read the files you committed. Name each check and its result in your hand-off. CI's checks are CI's: the run on your
  pull request is their evidence.
- **Reviewer:** for each row the change touches, find its evidence on the issue or the pull request. A row without its
  evidence is a finding, not a pass.
- **A test box check** (`verify` and `shots` on the issue): the `box-check` skill says how.
- **No row covers the change, or a row is still blank:** say so in your hand-off instead of guessing, and propose the
  row in the same change. A map that misses a kind of change is fixed once, for every change after it.

## Rules

- Run what you touched. The whole suite is CI's: a full local run repeats CI and still misses what CI catches.
- CI runs the whole suite on every change. Choosing its tests by changed file misses the breaks across files.
- A check's result is its exit code, not its last line: a summary line can hide a failure above it.
- A check that skips without saying so has not passed. Read how many checks ran, not only that none failed.
