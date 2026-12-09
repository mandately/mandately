# Voice

How Mandately sounds, on every surface: the website, the docs, the command line, an ask on the board, a report, an
error, the legal texts. The glossary (`glossary.md`) fixes the words; the claims rules (`claims.md`) keep every claim
true; `banned.txt` lists the words we never use, and the copy lint enforces it.

## Who we write for

Founders and small software teams, two to ten people, in Europe, who already build with AI coding agents. They are
technical, short of time and wary of hype. They are handing real decisions to software, so what they need from us is
calm and precise: what happens, when it happens, and what it needs from them.

## The values, and how they sound

The brand stands for five things. Each one is a set of rules, because a value nobody can check is a slogan. Grounded in
published guides (GOV.UK style guide, Microsoft Writing Style Guide, Mailchimp Content Style Guide, Atlassian voice and
tone, PostHog's handbook) and in how trusted products write (Plausible, Tailscale, Mercury), read 3 November 2026.

| Value | In copy | Example |
|---|---|---|
| **Calm.** Handing work to software should feel safe. | Say what happened, then what happens next. Name the safe default. No exclamation marks, no urgency words, no countdowns. A report leads with "nothing needs you" when that is true. | "The change is held. Nothing merged. It waits for your go." |
| **In control.** People decide; agents work inside what people decided. | The person is the subject of every decision: "you decide", "your rules decide". Agents are named as actors inside limits. Buttons are the word that decides: `go`, `hold`, `release`, `ship`. | "Your rules let agents merge internal changes alone. Anything users see waits for your go." |
| **Honest by record.** Every claim can be traced. | Every number carries its source and date. Say what we do not do. Never promise an outcome; say what was recorded. | "Mandately records decisions. It does not review your code." |
| **Respect for time.** The owner is asked rarely and completely. | Lead with the one decision needed, options after. An ask says what happens with no answer. Docs give one command, then what you will see. | "One decision needs you today: the CI workflow change. Everything else is on the record." |
| **Openness.** Readable source, plain prices, plain English. | "Source available" or "open core", never a loose "open". Prices in one line with the currency and what is not included, once they exist. Define "mandate" once, early, on every page that uses it. | "The core is source available. The adapters are open source." |

## The voice

Calm, plain, specific, confident. The operating model, running: we describe what the system does and show the record,
we do not promise a future.

1. **Say what happens.** "It merges when you say go", not "Approval workflows streamline your process".
2. **From the reader's side.** Name what they recognise (their board, their repo, their agents), not our internals.
3. **Numbers carry their unit, window and source.** "3.2 h from release to done, median of 628 issues, Stackable,
   23 September to 3 November 2026." A number without its source is not published (`claims.md`).
4. **Less autonomy, said plainly.** The product limits what agents decide. Never describe agents with the words in
   `banned.txt`, or as replacing people.
5. **Complete, then stop.** An ask says what waits, why it needs a person, the choices and what happens with no answer,
   and nothing else. A page section has one idea. Lead with the point; put the most important words first.
6. **No blame, no alarm.** Errors say what happened, what is safe, and what to do. Nothing shouts: no exclamation marks,
   no countdowns, no red unless something broke.
7. **Straight face.** Humour only where the reader has just succeeded, and rarely; never in an ask, an error or a report.

## Tone by surface

| Surface | Tone | Example |
|---|---|---|
| Website | Inviting and confident; one idea per section; proof with its source | "Write down what your agents may decide." |
| Docs | Direct instructions in the second person; numbered steps; one command per step | "Run `mand init`. It asks five questions, then opens a pull request with your rules." |
| Command line | Terse, present tense: the state, then the next step | "Watching 3 repos and 1 board. Recording, changing nothing." |
| Asks | The fixed shape; the recommended word first | "This change touches the CI workflow, which always needs the owner. It merges when you say go." |
| Reports | Neutral, numbers first, each measure named the same way every time | "Release to done, median: 3.2 h (628 issues)." |
| Errors | What happened, why if known, what to do | "Could not read the board. The token expired. Run `mand init --board` to sign in again." |
| Legal | Plain English, defined terms once, short sentences | "You keep every right in your own code." |

## Mechanics

- Sentence case for everything except the name Mandately. Buttons are verbs or the board's own words: `go`, `hold`,
  `release`, `ship`, "Install", "Read the install guide". Not "Get started": the first step is a week of watching, and
  the button should say so.
- No em-dashes. Use a full stop, a comma or a colon. Ranges take "to": "2 to 10 people", "16 to 20 November".
- Numerals for everything counted or measured, 2 to 9 included: "3 repos", "5 questions", "under 6 weeks". "One" stays a
  word where it means "a single": "one ledger", "one record". Thousands take a comma: 1,773.
- Sentences of 25 words or fewer. A longer one is split.
- No negative contractions ("do not", "cannot", "is not"): many readers read English as a second language. Positive ones
  ("you're", "it's") are fine.
- State limits plainly, phrase the rest positively: "It waits for your go", not "It will not merge without approval".
- Dates: "16 November 2026", never "16th"; times: "3.2 h" in tables and tiles, "3.2 hours" in prose; time zones only
  when they matter.
- Commands, files and keys are code: `mand watch`, `.mandately/classes.yml`. Never put a command in a sentence's
  first word.
- Links say where they go: "Read the install guide", never "click here".
- British or American spelling: British (licence as a noun, organise, colour), as the company is in Amsterdam.

## Words that are easy to get wrong

- **Open core, not open source.** The core is source available under the Business Source License, which is not an
  open source licence; this audience knows the difference. Say "open core" or "source available". Only the adapters
  (Apache-2.0) are open source.
- **Where things run.** Mandately runs on the team's machine and sends their code nowhere. Do not say code "never
  leaves" the machine: their agents send code to model providers.
- **Stackable.** "This is how we run Stackable, our own company", not "Mandately runs Stackable" and not "the same
  model": Stackable runs the control plane Mandately is cut from, and "model" reads as an AI model.

## Prefer

| Instead of | Say |
|---|---|
| leverage, utilise | use |
| empower, enable | let, allow |
| robust | tested (and say how) |
| deliver value | make, ship (the board's word when it is one) |
| unlock, supercharge | speed up, open |
| approval, sign-off | go (the word), or "your word" |
| notification, alert | ask (when a person must decide) |
| audit trail | the record, the ledger |
| guardrails | limits, the rules |

## Before it ships

1. Every term is the glossary's.
2. Every claim passes `claims.md`.
3. `scripts/check.sh` passes: the copy lint finds no em-dash and no banned word.
4. Read it aloud once. If a sentence needs a breath in the middle, split it.
