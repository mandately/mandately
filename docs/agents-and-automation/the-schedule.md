# The schedule

Every job Mandately runs again and again is a row of `schedule.yml` `jobs`: the watch, the merge check, the weekly
report, the monthly defaults. Each says how often it runs and what it runs. The same file's `limits` say when a job, or
the watch, counts as late. Loops, under Flows in the app, lists each job with its last run and its next.

## The jobs

`schedule.yml` names every job Mandately runs again and again, and how often. The file is optional. Without one,
Mandately uses the default below, and a file of your own replaces it whole. To run it on one machine, with Mandately's
own queue or with Hatchet, read [Keep the watch running](../getting-started/turn-your-rules-on.md#keep-the-watch-running).

<!-- pack: schedule.yml -->

`jobs` maps each job's name to its settings. A name is lower case letters, digits and hyphens, such as `merge-check`.

| setting | what it says |
|---|---|
| `title` | optional: the job's name as a person reads it, such as `Weekly report`. Loops shows it, and without it the job's own name. |
| `does` | optional: one line on what the job does, such as `Writes the week's report.` Loops shows it, and without it the command the job runs. |
| `every` | how often: `10 seconds`, `minute`, `10 minutes`, `hour`, `2 hours`, `day`, `week` or `month`. Seconds divide the minute evenly and are 5 at least, minutes divide the hour, and hours the day. Seconds are for a job that must follow what changed within seconds, such as the watch. Your stack's watch then starts each pass that long after the last one started. Mandately's own queue and a systemd timer keep the seconds too. Cron starts a line once a minute at most, so `mand schedule` gives the job a line for each part of the minute. Hatchet starts a job once a minute at most. |
| `at` | for a day, a week or a month: the time in quotes, such as `"09:00"`, in the machine's time. The default is `"00:00"`. |
| `day` | for a week, the weekday, such as `friday`, by default `monday`. For a month, the day from 1 to 28, by default 1. |
| `run` | the command the job runs: a `mand` command, such as `mand watch --once`, or any command of your own, such as `python3 scripts/hygiene.py`, run in your rules' checkout. Write the command and its words, with no `|`, `&&`, `;`, `>` or `$`: to chain commands, run a script. |
| `later` | for a job with no command yet: the issue that builds it. Nothing runs the job until then. |
| `with` | for a job that another job's pass does: that job's name. It runs when that job runs. A step of the watch's pass that needs less may take an `every` of its own beside `with: watch`, and `at` and `day` with it: `proposals`, `merge-check`, `steward-canary`, `boxes`, `inboxes`, `rotation` and `stays`. The first pass at or after each due time does it, and the passes between leave it out. |
| `empty` | for a job with a `run`: the exit code, from 1 to 255, with which its command says it ran and had nothing to do though it should have, such as a missing settings file. Mandately tells it at once as `job.empty`. Any other code but 0 is a failure. |
| `outside` | for a job with a `run`: `true` also gives it a timer of its own, outside the scheduler, when you run `mand schedule install`. It runs the job half a minute after each due time unless the scheduler did, so the job still runs when the scheduler has stopped. The default pack's `notices` job has it: it tells you when the watch or the scheduler stopped. |
| `must` | for a job Mandately needs, such as `watch` and the jobs its pass does: why, in one sentence. Your stack's page shows it as a must-have and refuses a change there that removes it. The default pack marks its own. |

Each job takes one of `run`, `later` and `with`. If the file has a mistake, Mandately names its line and the key.

`limits` says when Mandately tells you that something is late, on `mand health` and in your
[team chat](../integrations/team-chat.md#its-settings). Each is a length of time, such as `15 minutes` or `2 hours`, but `watch_failing`,
which is a number of passes in a length of time, and `push_missed`, a number of changes in a day. A key you leave out
keeps the default.

| limit | what it says | default |
|---|---|---|
| `silent` | a job's run this late after its due time: the job is silent. A job that has not run since it joined your schedule counts from its first due time | `15 minutes` |
| `failing` | a job whose runs have failed for this long, the last one too: the job is failing | `30 minutes` |
| `slow` | the watch's passes longer than its cadence for this long: the pass is slow. A job's run still going this long after it started: the job overran | `15 minutes` |
| `watch` | the watch's last pass this long ago: the watch is silent. The `notices` job tells it from outside the watch | `15 minutes` |
| `watch_failing` | this many of the watch's passes failed whole within this long, good passes between them or not: the watch is failing, until that long passes with none failed | `3 passes in 30 minutes` |
| `push_missed` | this many changes on your board in a day that its stream did not tell the watch of: the stream is not working. Fewer stay in the ledger mark `push:board` for the day and open nothing, as the watch reads each one on its next pass all the same | `10 changes in a day` |

The watch times every step of its pass. When passes take longer than the `watch` job's cadence for `slow`, `mand health`
names the slowest steps: give one of them an `every` of its own, or lengthen the watch's. A job's run still going `slow`
after it started is named in `mand health` too, with its start and its minutes so far.

A pass can also fail whole: your rules did not load, or the board gave no answer. One failed pass is retried at the next
pass and nobody is told. Once `watch_failing` holds, three within 30 minutes by default, `mand health` and your team
chat say so once, with what the last one said and where it failed: the last lines of its traceback, a file, a line and
a function each, never a value. A good pass between two failed ones does not end it; 30 minutes with none failed does.

A source in `connections.yml` that cannot be connected does not stop the watch. That can be a chat, an alerts source,
the cloud or a spend source whose token is not on the watch's machine. The watch leaves it out, runs the rest, and
tries it again on each pass. `mand health` and your team chat name it and say why. The board and git are different:
without them the watch has nothing to read, so it stops and says why.

A job of your own runs with the same tokens as Mandately's jobs: read [Keep the watch running](../getting-started/turn-your-rules-on.md#keep-the-watch-running). A job with `unless: recorded` runs only while no baseline is recorded, as `mand baseline --if-none` does: the default pack's `baseline` job is one. A job whose last run failed, or that missed its time by `limits.silent`, is a line in `mand health` until it runs again. `mand schedule --list` shows each job's last run with the last lines it printed, with anything shaped like a secret taken out.

The default pack's `departure` job runs `mand departure` every day at 18:30. It asks the people who hold `ship`, once,
about the merged work that waits for their word. Read [The daily ask](../work-and-ships/ships-and-the-daily-departure.md#the-daily-ask). Its time is
the machine's, so set `at` to your team's end of the day there.

The default pack's `defaults` job runs `mand defaults --propose` on the first of each month at 06:00. It reads the
numbers your rules need from your ledger and proposes them as one pull request. Read
[Numbers from your ledger](#numbers-from-your-ledger).

### How near real time

Each pass also keeps the seconds from when a change happened on the board or in git to its record on the ledger.
`mand ledger --passes` reads the last day back:

```bash
mand ledger --passes
```

It prints the median and the 95th percentile of the passes, how many ran longer than the cadence, and the same two
numbers for a board change and a git change. Each number is kept by bins, so it reads "at most 5 s". Add `--since` to
read from another day, and `--json` for a script. The dashboards write the same numbers each hour.

## Numbers from your ledger

Your rules hold numbers: how many runs a phase may take, how long work may wait in a state, how many items an agent
works on at once, how often the daily ask for a `ship` comes. The default pack's numbers are placeholders.
`mand defaults` reads yours from your own ledger, over the last 90 days (`--since` for another window), and prints each
with its evidence: how many it was read from (n), the median (p50), the 90th percentile (p90), the largest, and the
issues at the top.

| number | read from | proposed as |
|---|---|---|
| appetite | per playbook, the runs each request took in `plan` and in `build`, counted as the [appetite](../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite) counts them. Standing work is left out. | the p90, rounded up, as the phase's `appetite`, and never below yours once a request passed it |
| time limit | per state of a request and of a build, how many hours each stay in it lasted | the p90, in whole hours, as the state's `timeout_h` |
| capacity | per role that may `build` or `plan`, how many of its agent's runs ran at once, at each run's start. A run with no recorded end is left out and counted. | the p90, rounded up, as the role's [`capacity`](roles/index.md#capacity), and never below yours once a start reached it |
| ship cadence | the days between one day with a merge and the next, beside your `ship` words, trains and deploys | `day` for a median gap of a day at most, `week` for a week at most, else `month`, as the `departure` job's `every` |
| standing work | issues open at the window's end that got runs in at least 4 of its weeks, one of them in the last 2, and in 3 of every 4 weeks since their first | a [`standing`](../reference/rules/classes.md#standing) row by `issue`, with the issue's class |

A number needs history first: 5 requests with runs in a phase, 5 stays that ended in a state, 10 runs with an end, 5
days with a merge. With less, `mand defaults` says so and proposes nothing for it. A number is proposed only where your
rules hold its key already: a time limit or an appetite your rules leave out stays your choice. A standing row, and a
`departure` job your schedule lacks, are added.

Your capacity and your appetites limit what your ledger can show. An agent gets no more items than its role's capacity,
and the [appetite's hold](../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite) stops a request at the run past its appetite.
So once a start reached a role's capacity, or a request passed its appetite, `mand defaults` proposes nothing lower. Its
evidence says how often, such as `at its capacity of 2 on 3 starts: the ledger cannot show more`.

`mand defaults --propose` opens the numbers that differ from your rules as one pull request on your rules' repository,
each file edited with its comments kept, and its description listing each number's evidence. Your `.mandately/` folder
needs the owner's `go`, so a person merges what they agree with: change or remove a line on its branch first. While
that pull request is open, nothing more is opened. Once it merges or closes, the next reading proposes again, and the
monthly `defaults` job runs that reading.

## Read more

- [Loops](loops.md): every job beside every loop on an event, with its runs.
- [Keep the watch running](../getting-started/turn-your-rules-on.md#keep-the-watch-running): run the schedule on one machine.
