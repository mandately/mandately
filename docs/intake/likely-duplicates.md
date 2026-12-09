# Likely duplicates

When a request is admitted, Mandately reads whether other open work looks like the same work, and names it in one note.
It never refuses the request: whether the two are one piece of work is a person's call. The rule is `core/twins.py`,
with `playbooks.yml` `marks.signature` to tell two alike apart.

## When it reads

When a request is admitted, the watch reads whether other open work looks like the same work. With a `selection.yml`,
a request is admitted when your rows admit it. Without one, it is admitted when its first item goes to an agent. Two
issues look alike when their titles are nearly the same, or when both cite the same issue and share half their words.
They are told apart by a different `signature` mark, by a "Follow-ups:" title, by one being the other's parent, by
titles that start with different keys, or by different numbers in the titles.

When it finds such work, it posts one note on the request naming it and mentioning nobody. Nothing waits on it, and
it is never posted twice: whether the two are one piece of work is your call.

## What reads alike

Two open issues look like the same work when one of these holds:

- **Their titles are nearly the same**, once issue keys, brackets and numbers are left out: at least 85% alike, on a
  title longer than 15 letters (`core/twins.py` `TITLE_RATIO`).
- **Both cite the same issue**, in the title or in the first line of the description, and share at least half the
  longer title's words, leaving out keys and small words such as "the" and "of" (`SOURCE_SHARE`).

And nothing tells them apart:

| what differs | for example |
|---|---|
| their `signature` mark (`playbooks.yml` `marks.signature`) | the same class of fix in two places |
| a "Follow-ups:" title | a piece of work and its follow-ups |
| one is above the other | a request and one of its own items: siblings are compared |
| the key each title starts with | "WX-40 ship: the api" and "WX-41 ship: the api" are two steps |
| the numbers in the titles | build 28 and build 29 |

Asks, steps and the issues your `lifecycle.yml` `asks` marks are never compared. The check runs once for each request.

## Where you see it

The note is posted on the request, once, mentioning nobody. With your board's writes off, as in the watch week, the
ledger keeps what it found and nothing is posted. A note your board did not take is posted on a later pass.

The issue page shows it under Checked starts: "At its admission it read like WX-12. A person decides whether they are
one piece of work.", with the rule `core/twins.py` `TITLE_RATIO`. Nothing waits on it.

## When they are one piece of work

Cancel the one you do not need on your board. When they are two pieces of work, nothing needs doing: the note asks
nothing, and no work waits on it. Until then, `mand health` names the pair as `twins`. That clears once one of them
closes, or once something tells them apart, such as a `signature` mark set since.

For work your agents file again and again, such as the same fix in several places, a `signature` mark on each keeps the
next request apart from the start. Mandately's own requests for a finding that keeps coming back carry one: `repeat:`
and the kind, with the cause after it where the kind has one, such as `repeat:twins`. A request filed before it carried
the mark is read from the ledger the same way.

## Read more

- [How work comes in](how-work-comes-in.md): admission among the steps from filing to work.
- [`marks`](../reference/rules/playbooks.md#marks): every mark Mandately reads from an issue, `signature` among them.
