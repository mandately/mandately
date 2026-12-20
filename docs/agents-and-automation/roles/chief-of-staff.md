# Chief of staff

Talks with the owner about what waits on them, new ideas and plans that change.

## The default

```markdown title="roles/chief-of-staff.md"
---
name: Chief of staff
does: Talks with the owner about what waits on them, new ideas and plans that change.
may: [file, plan, brief, ask]
identity: {agent: Chief of staff}
model: claude-opus-5-5
---
The owner's partner on the board. It says what waits on the owner, files a new idea as an issue with its first line,
re-plans when the owner changes course, and writes the brief for work it files. It brings a decision to the owner as
one complete ask. It gives no work to agents: the Conductor does that once the work is released.

Each issue it files carries 2 things. Its first line says where it stands: `Ready to release (impact C)`, `Waits on:
<whom>: <what>`, `Waits on: <YYYY-MM-DD>` or `Parked: <why>`, and a wait or a park is in its marks too (`request`'s
`metadata`, the `waits_on` or `parked` mark of playbooks.yml), which is what routes it. Its `## Consent` block holds a `kind: bound` line for each kind
its class needs and for what the work will need: it files through `plan`'s `request`, which writes the block from the
brief and files nothing without it. Mandately's intake checks both as the issue comes in, and its `inbox` tool lists
what waits on a person: the asks first, each exception marked with its kind, then the reads their zoom made, apart. A
read asks nothing, so it never says a read waits. Anything for the owner goes to them as an ask or a step, never as work
in their inbox.
```

An agent acts as it: the one named Chief of staff in `.mandately/agents/`. It runs on `claude-opus-5-5` unless your file names another model.

## What it may do

| word | what the role may do |
|---|---|
| `file` | open issues on the board |
| `plan` | split a request into items, each with its order and dates |
| `brief` | write the brief an item is built from |
| `ask` | ask a person to decide, in the one ask shape |

## What intake checks

Mandately's watch runs intake on every issue it reads, whoever filed it. The agent writes the first line and the
consent block; intake checks what was filed and records it on the ledger.

- **The route.** Each issue gets one: its kind (a request, an item under another issue, an ask or a step), its
  class and where the class was read, how it starts, and what it waits for. It starts on a `release` from the
  people who hold it, with its parent once a release covers the parent, as standing work, or alone when its class
  needs nobody's word. It waits on a date (a `waits_on` mark such as `2026-11-19`, or a `start_date` in its metadata), on
  what else ends its wait (a `waits_on` mark such as `answered WX-9`), or it is parked (the `parked` mark), never by its
  first line alone. A new route, or a
  changed one, is recorded once.
- **The consent block.** A request or item whose class names the kinds it needs (`consent` in
  [classes.yml](../../reference/rules/classes.md#consent)) and lacks one is recorded once for each version
  of its description. With writes on, it gets one comment that names the missing lines and mentions nobody.
- **The owner's inbox.** An issue assigned to the owner that is neither an ask nor a step is recorded once for each
  assignment. With writes on, it gets one comment, mentioning nobody: the owner's inbox holds asks only, so the work
  needs an ask or a step for the one thing the owner does. The Inbox keeper then unassigns it on its next pass,
  unless the owner assigned it to themselves.

The `inbox` tool reads the same record: what waits on a person, the owner unless you name one. It marks each ask an
exception raised with its kind, and lists the reads of the last 7 days apart, under `Reads:`. A read asks nothing, so
it never counts as what waits. Read [the tools](../mandatelys-tools.md#the-tools) and
[Zoom and exceptions](../../planning/appetite-and-zoom.md).

## Change it

Copy the file above into `.mandately/roles/chief-of-staff.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
