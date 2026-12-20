# How work comes in

Work comes in on your board, as an issue, or through a host session: a person working with an agent in their own
session. Nothing else files work. There is no intake from team chat, email or forms, and no public API or webhooks:
Mandately runs on your stack, and a team that wants another way in builds its own.

## On your board

A person or an agent files an issue on your board. An issue that asks for a piece of work is a request: it names its
project, its playbook, its class and its consent. Read [Write a request](write-a-request.md) for each part.

The first line of the description can carry what your rules read from it:

- its class, such as "Ready to release (impact D)", with a pattern in `classes.yml` `text`. Read
  [Impact classes](impact-classes.md#how-work-gets-its-class).
- host-session work, such as "Host session: try the new login", with a pattern in `lifecycle.yml` `hosts.first_line`.

An agent files new work with its `plan` tool, which writes the consent block as it files. Read
[New work an agent files](write-a-request.md#new-work-an-agent-files).

## Through a host session

Host-session work is work a person does in their own session with an agent. Your rules mark it with a board field or
a first line (`lifecycle.yml` `hosts`). It starts when the session takes it, with a note or by moving it to your start
state, without a `release`. Nobody plans it, and the ledger records the take with whoever the board names. Read
[Host sessions](../reference/rules/lifecycle.md#hosts).

## From filing to work

1. **Filed.** Mandately checks the request when it is filed and each time it is edited, and names every part it
   lacks in one comment. The work waits until each part is there. It waits in your board's backlog: once its filing
   settles, work that landed in `todo`, the board's default, goes back to backlog with one note. So does a move to
   `todo` before its `release`, by anyone. A plan's item filed ahead of its request's release goes back with no note
   of its own: the request's note says it. Work a person holds stays where it is: it is theirs to do.
2. **Drafted.** Someone who may release says `draft` on the request. The Planner proposes its playbook, class, kind
   of work and consent, each with what it was proposed from, in one comment. Read
   [The Planner's draft](write-a-request.md#the-planner-s-draft).
3. **Confirmed and released.** A person who may release (`people.yml` `release`) confirms the draft in place, on the
   issue page with **Confirm and release**, or says `release` in a comment with the block. Their word binds the
   draft. Work of a class that starts alone, such as internal and reversible (D) in the default pack, needs no
   release.
4. **Planned.** A released request goes to the role that plans, which splits it into items, each with its role. Read
   [Plans and items](../planning/plans-and-items.md).
5. **Admitted.** The request takes its place in what starts first. If other open work reads like it, one note names
   that work. Read [Likely duplicates](likely-duplicates.md).

Where a step needs a person's word, Mandately asks them, once, in the shape every ask takes. Read
[Asks](asks.md), and [Answer what waits for you](answer-what-waits-for-you.md) for your Inbox.
