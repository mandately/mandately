# Answer what waits for you

The Inbox in the app lists what is blocked until you answer, the top first. Each reply is a button: your word is kept
on the ledger as you, with the same rule and the same effect as the word said on your board.

<!-- figure: inbox | The Inbox: ranked, each reply a button, each item naming the rule that puts it there. -->

::: steps
::: step Open the Inbox
Open it from the menu. The count beside its name is how many items need you, such as "3 need you".
:::

::: step Read the ask
Each item says what waits, why it needs you, whom it waits on and what happens with no answer: "If no answer: it waits
for your release." Its class is shown by name, such as "what users see (C)", and the rule that puts it there is named
with its file, such as `classes.yml` `C.start`.
:::

::: step Press your word
Each reply the item offers is a button, the recommended one first. A reply you may not give is switched off and names
who may. Mandately records your word on its next pass. In the watch week nothing is posted on your board.
:::
:::

## What each reply does

Who may say each word is a rule of `people.yml`: the owner holds every right, and `roles` names the others.

| word | what it does | who may say it |
|---|---|---|
| `release` | starts work that needs a person's release | the owner, and anyone under `people.yml` `roles.release` |
| `go` | lets a held change merge | the owner, and anyone under `people.yml` `roles.go` |
| `ship` | puts merged changes in front of users | the owner, and anyone under `people.yml` `roles.ship` |
| `hold` | stops the work until a later word | anyone `people.yml` names, or the owner and anyone under `roles.hold` once you name it |

An agent's ask offers its own replies, such as `ok` or `widen`, and only a person it asks may answer. A step for you
shows its command to run on your own machine. Read [Inbox](../workspace-management/the-app.md#inbox) for every kind of item and its replies.

Each ask goes to one person, the one `people.yml` `ask_to` names for its right, else the owner. Which asks reach your
board as well, and which stay in the app, is `lifecycle.yml` `asks`. Read [Asks](asks.md#when-mandately-asks).

## Typing it instead

The same word counts on your board. Say it in a new comment on the issue or the pull request: the word alone on the
first line, or the word, a colon and a note, such as `go: looks right`. A sentence that starts with the word decides
nothing, and neither does an edited comment.

One comment can give the word for several issues: the word, then their keys, such as `release WX-12 WX-14`. Read
[The words people use](../reference/words-and-levers.md#the-words-people-use).

## When you give the same answer 3 times

When people answer the same ask the same way on 3 issues, Mandately proposes the rule change as a pull request, so you
are asked less. The Inbox's Rules forming tab shows each one, and an item says when your answer counts toward one: "2
of 3 same answers: one more and Mandately proposes the rule." Read [Rules forming](../reviews/rules-forming.md).
