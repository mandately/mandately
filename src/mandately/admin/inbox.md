<!-- area: 200 Inbox what waits for you, ranked, with your words as buttons -->
<!-- counted: 10 Inbox -->
<!-- read again: 50 the Inbox -->
<!-- in docs/workspace-management/the-app.md: app 30 -->
## Inbox

The Inbox lists what waits for you, and nothing else. It reads your ledger, so it comes from your stack, on its page or through `mand admin`, and
says when it was read: "As of 10:42", with Read again. The count beside its name in the menu is how many items need
you. It has four sections, each at its own address, such as `/inbox?tab=settles`, and a fifth for a person `people.yml`
gives a deputy. Each reads on its own; the rules forming take longest, so they show their shape in grey until they land:

| section | what it shows |
|---|---|
| Blocked until you answer | each item that waits for your word, ranked: problems first, then what most open issues wait on, more impact, and the longest wait. Each says why it sits where it does, such as "blocks 2 issues". |
| Settles on its own | what goes on without you, and when: work Mandately put to the Reviewer, a release by delegation (the Reviewer's agree starts it; an objection, or no answer by its time, asks you), work that comes after an open issue (it starts once that closes), and late work that closes on its own |
| Rules forming | the rule changes your repeated answers are forming, as above. One Mandately proposed names its pull request, which Pull requests shows with its `go`. |
| Ran from the page | what your runner did with each Run whose step has closed since, for a day |
| Your deputy | each ask that went to your deputy in the last 7 days, any older one that still waits, and each word it said on no ask, newest first: what it said, or why it left the ask for you. A word it said carries Hold while the work is open: Hold holds the work and sets your deputy back until its row in people.yml changes, as the line over the cards says. Its count is the asks it left for you that still wait, shown only while one does. Older acts are on the Record, which the line links to. |

Choose an item's title to open its issue beside the list (`/inbox?open=WX-7`): where it stands now, its state and
class and its open asks, with Open the full page. On a phone it covers the list, and Back returns to the list where it
was. On a keyboard, J and K move between cards, Enter opens the card's issue beside the list, and while it is open J
and K open the next or the one before there. A reply's number opens that reply's question on the card the keyboard is
on. When only one issue changed, the Inbox reads that issue's items alone and puts them in place, so the list keeps
where you are.

Each issue is listed once, and only while it is yours now. These stay off it:

- standing work, which a `standing` row in `classes.yml` names, and your control issue;
- an issue with an open ask on its own ask issue: the ask is the one item;
- work that comes `after` an open issue, but for host-session work, which stays listed;
- parked work;
- work that waits on someone else, on another issue, or on a day to come, even when the wait names you: your part is
  the ask or the step it waits for, listed once it is your turn. Work that waits on you is listed, from its start date when
  that is still to come.

Each item is one card, ranked by its place in the list. Every card has the same parts in the same order, whatever its
kind, and leaves out a part that has nothing to say:

- its kind (Release, Your go, Ship, Ask, Step or Problem), its issue, the agent that asked, where one did, its class by
  name (such as "what users see") and how long it has waited;
- its title;
- what it needs from you and why, and where it stands once it is more than open: not posted (`core/asks.py
  turned_away`), or asked again while an earlier ask still stood (`core/health.py _repeated_asks`);
- the one box its kind needs: a step's command, with Copy; the steps of a fix; what a ship deploys; the rule your
  answers are forming; or, for an act of your deputy's, the line that decided it and what it checked, folded;
- "If no answer: ..." in the ask's own words, and for an ask its deadline: when the work it asks about passes its
  state's time limit and is asked about again, each naming the key that sets it, such as
  `lifecycle.yml request.states.backlog.timeout_h`;
- its replies, the main one first; then why it sits where it does, such as "blocks 2 issues", the rule that puts it
  there behind an info mark, which shows its file and key, such as `classes.yml C.merge` or `lifecycle.yml step`, and
  whom it waits on, each person by name. The order itself is `core/needs_you.py rank`, named above the list.

Every reply is a button, given through the pattern above on the item's own issue. A reply you may not give is switched
off and names who may:

| item | your replies |
|---|---|
| An ask for `release`, `go` or `ship` | the ask's own replies, the recommended one first, and `hold`. An ask for `ship` shows what the ship deploys above them: the requests and changes in it, each change's looks and who gave them, a person or their deputy, each change to a path that always needs the owner's go or to a workflow, and the changes that came back in the last 30 days |
| An agent's ask | the replies it offers, such as `widen` or `keep it out`, and `hold`. Only a person it asks may answer. A look (an ask of the kind `test`) also has Open the look kit: read [The look kit](#the-look-kit). |
| A request ready for your release | `release` or `hold`. A request whose `release` would be refused now is not ready: it says the note the word would say, and one its phase's exit check refuses, while the Planner may still draft it, offers `draft` instead. With 2 or more that nothing would refuse, one card on top names them all, such as "Release 3 ready: WX-1, WX-2, WX-3: each confirmed by the Planner's draft.", and its one `release` starts each. |
| Past its appetite | a number of agent runs, then Allow; or `release`, or `hold` |
| The quiet period | `project` or `debt`, on your control issue |
| Rework past its line, or a shift that started or ended | the ask's own replies, such as `zoom` and `ok`, or `ok` and `shift end` on your control issue. Only a person who may `release` can answer. |
| A ship that failed | Roll back or Roll forward |
| A step for you | `mand runner steps`, with Copy: run it on your own machine, where the step's secret stays. A step with no command also takes Done here, and Mandately closes it on its next pass, as your reply on the board would. A step with a command closes from the runner only, which runs it: this page runs no command. While your runner watches for you (`mand runner steps --watch`), a step with a command has Run: once you confirm, your runner runs it on its next look as your yes. While it runs, the step shows Running, with the machine and the time it started. What it did shows on the step as soon as it lands, then under Ran from the page for a day. A run that did not work stands out on the step, with its exit code and whether its output held the expected text. Its output stays on your machine, so run the command in your own terminal to see what it printed. A step that sends files back names them under its command, and in Run's question, with the issue they go to: after a run that worked, your runner attaches those files, and nothing else, to that issue. Take back withdraws a Run your runner has not taken. A Run your runner has not taken within 10 minutes lapses, and the step says so: press Run again. Not now takes the step out of your Inbox for 1 hour, 4 hours, 1 day or 3 days. Its due time still counts, so a late step is still asked about. |
| A run that failed on the model's sign-in | Show the steps: how to make the token again and prove it with `mand ready`. Rerun: once you confirm, the setup check on the daemon's machine proves the sign-in, then the agent's run starts again. A failed check starts nothing and says why |
| An ask issue, work assigned to you that is neither an ask nor a step, and host-session work | a link to it on your board |
| An ask your deputy left for you | the ask's own replies, as above. Its box says "Your deputy left this for you:" with the reason, the first line of the deputy's comment. |

On Your deputy, each ask is one card, the same card: its tag says where it stands.

| tag | what it means | its box | its replies |
|---|---|---|---|
| Said `<word>` | your deputy's word counted as yours | the standing consent line in `people.yml` that let it count | `hold`, which holds the work and sets your deputy back until its row in `people.yml` changes |
| Did not count | your deputy said a word, and it counted for nothing: the ask stays yours | the rule that refused it (`core/deputies.py judge`) | |
| Left for you | your deputy commented on the ask without a word: a decline | its comment's first line, the reason | Answer it, which opens the ask's card in Blocked until you answer |
| With your deputy | the ask waits on your deputy, and it has said nothing yet | | |
| Set back | a person sent back what your deputy passed, so its words count for nothing until its row in `people.yml` changes | the escape that set it back | |

Each card also has Open on the board, on the issue the ask was asked on.

A reply here is the same word as on your board: Mandately records it with the same rule, the same data and the same
effect, as you. The one difference is the answer Mandately posts under a first `release` said on the board: a word
given here is answered by the watch's own echo of it.

Where an answer of yours counts toward a rule, the item says so: "2 of 3 same answers: one more and Mandately proposes
the rule."

Above the list, the Inbox says what stands:

| what stands | what it says |
|---|---|
| Nothing waits | "Nothing waits for you.", with what settles on its own and by when, such as "2 items settle on their own by 18:30. None needs you." |
| The watch week | "It is your watch week, so Mandately posts nothing.", with how many asks would have reached you. Each stays here, unposted, until rules are on. |
| A hold | who said `hold` and when. Your answers are still kept, and work goes on after a later word. |
| An ask your board did not take | "Your board did not take this ask, so it is only here.", naming its issue |
| You hold no right in `people.yml` | what waits for the owner, every reply switched off, each item naming whom it asks |

An ask your board did not take says so, and Mandately posts it again on each pass. Try again now posts it at once,
through the watch's own board connection, and says what happened: posted, or why your board refused it again, in which
case it stays here. It posts nothing twice: a second press, or the watch's next pass, finds the ask posted already.

Below the sections, how asks reach you: how your rules mark an ask issue (`asks` in `lifecycle.yml`), how long a closed
ask is kept, and the asks your board did not take, which Mandately posts again on each pass. Under it, two folds
hold the Inbox's rules, each value a setting. Change how asks reach you: which asks reach a person, the words that say
no, how long after a close on the board an ask counts as answered, the roles an agent may ask, the role told of a
reply and when, and for each right the other words that answer its ask (`asks` in `lifecycle.yml`; its old `quiet`
stays in Files). Change what the step tool refuses: the commands an agent's step may not hold, and the waits a step
needs a mark for (`step.refuse`, `step.conditions`). Edit on a release opens the Planner's draft on the issue page,
ready to edit.

Only the step's own person answers it. Done and Not now are kept on the ledger as you, and nothing is posted on your
board. A step answered here stays open on your board, and `mand runner steps` offers it no more on a machine that
reads the ledger.
