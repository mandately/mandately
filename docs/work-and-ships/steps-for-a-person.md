# Steps for a person

The **person runner** is the same runner on a person's laptop, doing the steps only a person can. A step is one thing
that needs a person's own sign-in or hand, such as signing in to a service or entering a secret. Your board marks a
step with the metadata your board connection's `steps` names, and a person's standing consent in people.yml
(`consent`, an `action: run` line) lets the runner run one without a typed `yes`.

## Where steps come from

An agent files a step with Mandately's `step` tool, under the issue it works on. The step says what to do, the command
that does it, the text its output shows when it worked, and the word to reply. It names the person the agent names,
one of your rules' people. When the agent names nobody, it names the owner, unless the row for `*` in `people.yml`
[`ask_to`](../workspace-management/people-and-rights.md#ask-to) names `filer`. Then it names the work's person, else
the next match in that row, then the owner. A step is filed unassigned: it shows in its person's Inbox, never as an
assignment. To hand a step to someone else, set its person on your board, in the metadata your board names it in, such
as Multica's `step_person`: the next pass moves the step to their Inbox, and their reply closes it. Its command is one line the shell can read: the tool refuses a command of several lines, or one that `bash
-n` cannot read, and one the runner would read back otherwise, and files nothing, so the agent fixes it while it still
works on the issue. The command is written in backticks and read back as it stands, its backslashes included. Read
[Mandately's tools](../agents-and-automation/mandatelys-tools.md#the-tools).

When the agent needs a file the command makes, such as a report read from a server only the person reaches, the step
names it in `returns`: up to 8 files, each up to 10 MB. The command itself never attaches or posts a file: the tool
refuses one that does, so every file that leaves the person's machine is one they saw named first.

When the step carries out an action the work's consent names in an `action:` line, such as starting a release run,
the agent sets `action` and the step says `action: yes`. Work whose consent names an action stays open after its merge
until such a step is done. A rehearsal or a setup step before the act leaves `action` out, so doing it does not close
the work. Read [`landing`](../reference/rules/lifecycle.md#landing).

## A step that waits

Some steps can only be done after something else: a change has merged, its code runs, or a day has come. The agent
names that with the step, as it names it for work:

- `after`: the issues the step waits for, such as `WX-12, WX-13`. Each one is done first. For the issue the step is
  filed under, or one above it, its change has merged: that issue stays open while its step does.
- `after_kind: code`: it waits for their code to be live where it runs, not only merged.
- `day`: the day it can be done from.

Until then, the step is in no Inbox, `mand runner steps` neither lists nor runs it, and its time limit waits. The
request's page shows it as waiting, with what it waits for, such as "waits: after WX-12". On the first pass after that
is met, it reaches its person as any step does, and its due time counts from then.

The marks are the step issue's metadata on your board (`after`, `after_kind` and `start_date`), so a person can set or
change them there too, and the next pass reads them. The tool refuses a step whose `do` opens with a condition, such
as "Once WX-12 has merged", when it names no `after` and no day. The refusal says which mark to set. The patterns it
reads are rows of [`step.conditions`](../reference/rules/lifecycle.md#step-conditions), so a new phrasing is a row.

The runner reads whether an `after` is met on the stack's ledger. On a machine without it, the runner leaves each step
with an `after` for later and says so. Point `MANDATELY_LEDGER_URL` at your stack's ledger to run them there. A step
with only a day waits for that day, ledger or not.

## How a person works through them

On their own machine, the person runs:

```bash
mand runner steps
```

It works through the open steps that name them, one at a time:

1. It shows the one thing to do, who filed it and who last changed its description.
2. It refuses a step whose description was changed by someone your rules give no role.
3. It runs the command only when the person types `yes`, in their own shell, where its secret is read and stays.
   Each command runs in a checkout of its own: a git worktree of the repository's main branch, made for it and removed
   after it, so a step never changes a checkout anyone works in.
4. It runs the command in a terminal of its own, 250 columns wide, so it prints what it prints when the person types
   it. Some commands print a line only to a terminal, such as `gh run rerun`. Its input is empty, so nothing it runs
   can ask a question and wait. Pagers and colour are off.
5. It checks the output for the expected text, and shows the output there.
6. When the step names files it sends back, it says which before it runs, and the issue they go to. After a run that
   worked, it attaches those files, and only those, to the request the step serves. A file that is missing, over 10
   MB, or holds what looks like a credential is not sent, and the run counts as not done.
7. It posts only the reply: the word, or `Not done` when the command failed, its output lacked the expected text or a
   file was not sent, then the exit code and whether the expected text was there.

What the command prints never leaves the person's machine, even when the command fails, because it may hold what the
command read. It is not posted on the board, nor kept on the stack's ledger, even with its secrets cut out. When the reply says
it worked, the step moves to done on a board that offers it, and it is never offered again. When it did not work, the
step stays open: your part is not done yet. The Inbox marks the failed run on the step, and the agent that filed it is
woken to fix its command. To see what it printed, run the command in your own terminal. Fix what it checks and run it
again. To give a step up, reply `failed` yourself: that closes it.

A person can also do the step by hand and reply on the board. The reply word counts as the step prints it: in
backticks, in bold, or as the board's editor escapes it. When the step names the text its output shows, its last line
asks for that output: paste it with the reply word. A reply without that text leaves the step open, and Mandately says
once, under the reply, what was missing. The stack's Inbox has no output to check, so such a step closes on the board only.

## Without a typed yes

Two modes run a step without a typed `yes`. Each works for anyone, with or without a deputy:

```bash
mand runner steps --watch
mand runner steps --auto
```

- `--watch` keeps looking, every 30 seconds unless `--every` says otherwise. It takes the person's Run on the stack's
  page as their `yes`: the page keeps the Run on the ledger, with the command they pressed Run on, and the runner
  takes it before it runs anything, so it runs once. Runs go side by side, up to three at once, so a long command
  holds up no other; a fourth waits for a later look. A Run no runner took within 10 minutes lapses, and the step says
  so, so a runner started later never runs it on an old yes; until then its person can take it back. Ctrl-C stops the
  runner and ends the commands still going, and their steps get no reply. While it watches, the page offers Run on that
  person's steps. A Run the runner took shows as Running, with the machine and the time, until its reply lands; if
  the runner stops before it replies, the step says so and offers Run again. What the runner did shows on the step as
  soon as it lands: its exit code, whether its output
  held the expected text, or why it was not run or its reply not posted. A look that fails, such as a board that does
  not answer, is said, and the next look goes on. Once a newer Mandately is installed on that machine, such as a main
  the stack's follow-main job installs or a `pipx upgrade`, the runner starts again on it by itself, as the same
  command, after the Runs going have ended. It needs the stack's ledger, through `MANDATELY_LEDGER_URL`.
- `--auto` runs each step whose command the person's standing consent runs: an `action: run <command>` line of their
  [`consent`](../workspace-management/people-and-rights.md#consent) in people.yml, read word by word. Its reply names that line. It leaves every
  other step, and a step that sends files back, since its person sees those named before it runs. A step it ran that
  did not work, it runs again only on the person's Run, or when the runner starts again.

Both can run together. A step with no command is a person's hand, so neither mode runs it.

A person's [deputy](../workspace-management/people-and-rights.md#deputy) runs their steps with `--for <person>`, under its own board account,
from its key among those `MANDATELY_DEPUTY_TOKENS` names. Its reply counts as theirs where their standing consent
runs the command, and the deputy's row on the ledger names that line.

## Why it refuses an edited step, or a broken command

The command comes from the board, and anyone who can edit the issue can change it. So a step changed after it was
filed, by someone your rules give no role, is refused before anything runs. Each change counts, not only the last: a
change by someone with a role after it leaves the first change in place. A Run whose step's command is no longer the
one its person pressed Run on is refused too, and so is one whose files it sends back changed since.

A command the shell cannot read is refused too, in every mode: the runner reads it with `bash -n` first, which runs
nothing. A step written on the board by hand can still hold one, such as a stray backtick at its start. Fix the
step's `run:` line, then run it again.

## Read more

- [Your team's machines](../getting-started/your-teams-machines.md): installing Mandately where people do their steps.
- [Connections](../integrations/multica.md#its-settings): `steps`, the metadata that marks a step on your board.
- [Builders and the runner](builders-and-the-runner.md): the runner that takes your agents' jobs.
