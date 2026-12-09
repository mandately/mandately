# Settings and where a value comes from

Every setting is a key of one of your rules files, and its value comes from one of four layers: your team's file, the
company's, the default pack's or Mandately's own default. The app says under each setting which layer holds a value and
which one counts, with the file and the key, so you never guess where a number came from. A change is one key's, opened
as a pull request to your team's file.

<!-- figure: setting | A setting on Flows, Issues: its layers, the one line it changes and what the change does. -->

## The layers

| layer | what it is | where it is read |
|---|---|---|
| team | your team's own file | `.mandately/<file>` in your repository, as merged on main |
| company | the rules a company keeps above its teams | empty until a second team joins, and named so you see it |
| default pack | the files Mandately ships, which `mand init` starts your rules from | `packs/default/<file>` in the version you run |
| Mandately's own default | the value Mandately's code gives a key that no file sets | its file and constant, such as `core/policy.py` `ROUNDS` |

Where your folder has the file, your team's file counts. Where it has none, the default pack's file counts in its
place, as Mandately reads it. A key your file leaves out has no value there, and Mandately's own default applies, named
by its file and constant. Some keys read the default pack's value even where your file is there:

- A block Mandately reads whole from the default pack while your file leaves it out, such as `lifecycle.yml`
  `reactions` or `writes`. A change to one key in it writes the pack's whole block into your file first, with your
  change, so nothing else in the block changes.
- A key of `people.yml` your file leaves empty, such as a right with nobody under it, which reads the default
  pack's row.
- `shift.yml` is read from your folder alone. Without one, nothing counts, and the default pack's file is only where a
  change starts from.

## What a setting shows

Under each setting, the app lists the layers once: each with its value where it sets one, "no value" where it holds the
file but not the key, and "this one counts" beside the layer whose value counts. A value nothing sets says "not set"
once, with what that means. The company layer shows only where it holds a value: a screen of settings says once that it
is empty.

Change a value, and the app shows the one line it changes in the file as it is on main, what it changes in words and
what the check says: "Rounds of changes a review may ask for: 3, was 2, Mandately's own default." Open as a pull
request opens it, titled `Rules: <file> <key>`. The new value counts once the pull request merges, on the owner's go.
Where your folder has no copy of the file, the pull request writes the default pack's file with your change.

A change the check refuses, a file that changed since you opened it, or a key no loader reads yet is refused in words,
and nothing opens. `people.yml` says who may change settings: for anyone with no right, each field is switched off and
says who can.

## Every key, in Files

Settings > Files lists every rules file, and names under each key of its form the screen that holds it, or Files only
with why. A key no screen holds changes there, in the file's form, with the same layers under it.

<!-- figure: files | Settings, Files: every rules file, whose it is, its schema and its versions. -->

## Read more

- [How rules work](how-rules-work.md): the files, a change by pull request and how a file is checked.
- [The app](the-app.md#how-the-app-works): every screen's settings, words and Go to.
- [Starting points](how-rules-work.md#starting-points): the default pack, and the starter packs `mand init` offers.
