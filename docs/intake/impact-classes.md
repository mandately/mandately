# Impact classes

An impact class says how much a piece of work can affect. Your rules give each class whose word starts the work,
whose go its change needs to merge, and whose `ship` its deploy waits for. The classes are the `classes` key of
`classes.yml`.

## The 5 classes

A class is said by its name first, then its letter, as the app shows it: What users see (C). The default pack names
them so:

| class | for example | to start | to merge | to ship |
|---|---|---|---|---|
| Irreversible or external (A) | a production rollout, a store submission, a post, a payment | a release | a go | a ship |
| Money (B) | a paid run beyond the subscription | a release | a go | a ship |
| What users see (C) | a feature, copy, a design | a release | a go | a ship |
| Internal and reversible (D) | CI, docs, a refactor with tests | agents alone | agents alone | agents alone |
| Reading and reporting (E) | reports, monitoring, drafts | agents alone | agents alone | agents alone |

When someone is unsure of a class, the work counts one class higher. Work that names no class is C in the default
pack: the `default` key of `classes.yml`.

The people who hold `release` read every point of A and B work, the release and the acceptance of C work, and the
result of D and E work (`depth`). `autogo D+C` covers C only once its box check passed (`autogo_on_check`), and enough
D items on a sensitive path make their unit read as C (`sensitive_reads_as`). Every key is on
[classes.yml](../reference/rules/classes.md#settings).

## How work gets its class

Mandately reads each issue's class from your board, in this order: its `impact` field where the board has one, a
label such as `impact-d` (`classes.yml` `labels`), a standing row, a pattern on the first line of its description
(`text`), then your `default`. A change takes the class of the issue it names.

Before a request is released, the Planner proposes its class in its draft, with what it was proposed from. A person
who may release confirms it or changes it, and then it binds. Read [The Planner's draft](write-a-request.md#the-planner-s-draft).

## Where you see it

The app shows a class by its name, then its letter, wherever a person reads it: on the issue page, in the Inbox and on
Starting. The letter stays in your files.

<!-- figure: issue | The issue page: its class by name under its title, and the Planner's draft with the rule it reads, `classes.yml` `classes.C`. -->

## What it changes

- Whose word starts the work, and whose go merges its change. The merge check on each pull request follows it.
- Which lines the issue's [consent](consent.md) must hold, where your rules ask for them.
- Whose `ship` a deploy waits for, when it carries the class's work.

A path in `sensitive.yml` needs the owner's go whatever the class. Read [Constitution](../reference/glossary.md#constitution).

## Classes of work

An impact class says how much a piece of work can affect. A class of work says how soon it goes: expedite work still
starts under a `pause` and keeps its place in a shift, and your `selection.yml` rows admit work in class order.
Mandately reads it as the issue's metadata `class`, on the issue or above it.

A person sets it with a word on the issue: `class expedite`, or `class: expedite`. The names it takes are your
`work_classes`. A word of your own in `lifecycle.yml` may set one too, beside its command: with `expedite: {command:
release, class: expedite}`, `expedite` releases work not released yet and sets its class. On work released already it
sets the class and nothing more: no second release, and a `hold` still stands. Said on an ask issue, either counts for
the work the ask is about. Who may say `class` holds `release`, or `class` once
[people.yml](../workspace-management/people-and-rights.md#roles) names it.

The class takes effect at once: the issue's metadata `class` on the ledger, and the class of an admission it holds. The
ledger records each as `class.set`, beside the word. Then Mandately writes it on your board, as the issue's metadata
`class`, once for each word, so your board and the ledger show one class. A write your board refused is tried again on
the next pass. In the watch week, or with the board's writes off, nothing is written, and the ledger keeps the word's
class while your board still shows the class it showed then. A class someone sets on the board after that wins.

```yaml title=".mandately/classes.yml"
work_classes: [expedite, fixed_date, standard, intangible]
```

## Change it in the app

Open Settings, Company, Impact classes. Each class's row shows what it covers and whose word starts, merges and ships
it. Change opens the row; each field shows the one line it makes in `classes.yml`, and Open as a pull request opens
it. Read [Company](../workspace-management/the-app.md#company).

Or change `.mandately/classes.yml` by pull request yourself. The classes are yours: you can add a class, rename one
or remove one. Read [Change it](../reference/rules/classes.md#change-it).

## Read more

- [classes.yml](../reference/rules/classes.md): every setting in `classes.yml`, with the default pack's file.
- [Asks](asks.md): what a person sees when a class needs their word.
