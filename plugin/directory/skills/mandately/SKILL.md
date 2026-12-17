---
name: mandately
description: Work inside your team's mandate, the rules that say what an agent decides on its own and what waits for a person. Load when the repository has a `.mandately/` folder, or when the branch names an issue on a board Mandately reads. Says how to read the brief, check a path, ask a person, file a step and leave the end note.
---

# Working inside a mandate

Your team wrote down who decides what, per kind of work, in the rules files in `.mandately/`. Mandately reads them and
gives you the rules for the issue you work on. Inside those rules, you go on alone. At their edge, a person decides.

Mandately's tools come with the full Mandately plugin. Where they are absent and `mand` is installed, `mand brief` in
the repository prints the same brief as the `brief` tool. Where neither is there, read `.mandately/` and the issue
yourself, and ask a person on the issue before anything the rules leave to them.

## Start with the brief

Call `brief` first, with the issue's key (such as `WX-12`), or with none when the branch names it. Call it again after
the conversation is compacted: a compaction drops the brief you had.

The brief says:
- the issue's state, its impact class, and whose word it needs to start and to merge
- whether it waits for a `release`, or a `hold` stands
- its consent: the paths and the keys the work may use
- the paths that always need the owner's go
- the asks on it, with their replies

While it waits for a `release`, or a `hold` stands, change nothing. If a person asked you a question, answer it. Then
stop.

## Check a path before you change it

Call `bounds` with each path the brief's consent does not name. For each one it answers: inside the consent, outside
it, or always needing the owner's go. When your change needs a path outside the consent, name it in your end note
with the reason. The merge check then decides whether a person's word is needed.

## Ask only at the edge

Call `ask` when a decision belongs to a person: a choice between real options, spend past a cap, or anything the
consent leaves out. First read the asks the brief lists. A decision already answered is acted on, not asked again.

One decision per ask, in one shape:
- `question`: one line, what they decide
- `why`: why it is theirs
- `options`: each exact reply, and what it does
- `recommended`: one of the replies, or `none` with the reason
- `if_no_answer`: what happens meanwhile

An ask over 150 words before its details, or with no clear replies, is refused with the reason. After an ask, end the
run. The reply arrives as a comment on the issue, and a new run starts from it.

## A step is what only a person can do

Some things only a person can do: give a secret, grant a permission, run a command on a machine you cannot reach. Call
`step` for it, with what to do, the command that does it on their machine, and what its output shows when it worked.
Never put a secret in a step: the command reads it on their machine. They run it with `mand runner steps`.

## The board's words are for Mandately

A comment that is only one of the board's words (`release`, `go`, `hold`, `ship`) or a reply to an ask is for
Mandately. It needs nothing from you.

## End with the note

Call `note` once, at the end: what you did, what you changed, what you checked and what stays unchecked. A check you
did not run goes under unchecked.

To change a skill or a docs page your team keeps, call `propose` with the new text and the reason. It opens a pull
request and writes nothing to main.

## What decides

The tools remind you of the rules. The merge check on each pull request decides the merge, and a person's word decides
what is theirs. The tools `plan`, `review`, `heal`, `explain`, `inbox` and `rerun` belong to the roles your team's
rules name: call one only when your role may.
