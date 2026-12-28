---
name: box-check
description: Load when an issue's change needs checking on a running copy of the product, a test box. Says how to write its `verify` command and `shots`, how to read the verdict the Minter posts, and how to review a change by it.
---

# Box check

A change that needs a running product is checked on a test box, and the box's verdict is the evidence on the issue.
Mandately's Minter starts the box, runs the check, posts one verdict and deletes the box after.

## What an issue asks for

In the issue's metadata:

| key | what it holds |
|---|---|
| `verify` | One shell command, run in the repository's folder on the box with the product running. Exit 0 is a pass, and any other exit is a FAIL. |
| `shots` | The pages to frame, separated by `;`: `<route>[#<selector>] @ <widths>`, such as `/login @ 390,1280`. A route that fails, or a page wider than the screen, is a FAIL. |
| `recheck` | Any value. Change it to run the same commits again, after a flaky run. |
| `verify_timeout` | The seconds `verify` may run, above its 1,500 and up to 3,600. |
| `verify_with` | The issues whose check this one runs too, as keys separated by commas, such as `WX-12, WX-15`. |

A check is a list of parts, each named by its issue: its own `fixture` and `verify`, then each issue `verify_with`
names. Each part runs once, and its `verify_timeout` adds to one limit for the whole check, up to 10,800 seconds
(3 hours): no part has a limit of its own.
When a change needs another issue's check, name that issue in `verify_with`. Never paste its command into `verify`:
a release candidate that carries both issues would run it twice.

The check runs once for each head commit, `verify`, `shots` and `recheck`. A push or a changed `verify` runs it again.
A pass carries over a commit that only brings the change up to date with its base, with the change's own files the same
(`cloud.carry`, on unless the team turns it off).

## Writing `verify`

- Check the change itself: the real page, the real command, the real path the data takes.
- Write what you measured to the folder in `$CHECK_OUT`. Up to 8 of its text files go on the verdict, 1 MB each at
  most: first the ones your output names by their path, in that order, then the folder's top before its
  subfolders, by name. Print your record's path, such as `$CHECK_OUT/summary.txt`, so it goes on first.
- A picture for a person to look at goes to `$CHECK_OUT` as a PNG: it goes on the verdict as a frame, after the
  frames of `shots`, up to 20 frames of 10 MB each in all.
- Tell setup from the change. When the check's own setup fails (a service not ready, a fixture that would not load),
  print so first, so the reader knows the FAIL is the check's and not the change's.
- Prove the check can fail: run it once where the change is missing, and see it fail.
- What the box lacks, the check brings or names. A missing tool, data set or credential is a line in your hand-off,
  never a silent skip.

## Reading the verdict

The verdict is one comment on the issue. Its first line is `Verified on box: pass (exit 0) for <repo>@<commit> at
<time>`, or `FAIL` with the exit. Then come the last lines of the output, and the files and frames.

- A pass for a commit other than the change's head is not a pass for the change. A verdict for the head that says
  "Carried over from <commit>" is: the check ran at that commit, and what a check reads of the change is the same.
- A setup failure gives no verdict, only a line on the issue. The Minter tries again on a later pass.
- A frame is evidence for a person's eye, not a verdict on how the page looks. For a change people see, a person looks.

## Who does what

- **Conductor:** writes `verify` and `shots` into the brief of each item that needs a running product, and names
  in `verify_with` each issue whose check the item relies on.
- **Builder:** makes the check pass on the box, and names in the hand-off what it could not check.
- **Reviewer:** reads the verdict at the change's latest commit before passing the change.
- **Minter:** starts the box, runs the check and posts the verdict. It changes nothing in the change.
