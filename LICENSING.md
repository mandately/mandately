# Licensing questions

The licences themselves are in [LICENSE](LICENSE), [src/mandately/adapters/LICENSE](src/mandately/adapters/LICENSE)
and [src/mandately/packs/LICENSE](src/mandately/packs/LICENSE). This page answers the common questions in plain words.
Where it and a licence differ, the licence decides.

## Which licence covers which part?

| part | licence |
|---|---|
| the core, the `mand` command, evidence and the baseline | Business Source License 1.1, each release becoming Apache-2.0 three years after its first public distribution |
| the connections, in `src/mandately/adapters/` | Apache License 2.0 |
| the starter rules, in `src/mandately/packs/` | Zero-Clause BSD (0BSD) |
| the name, the m mark and the wordmark | not licensed: see [TRADEMARKS.md](TRADEMARKS.md) |

## May my team use Mandately at work?

Yes, in production, for your own organisation's work, including the work you do for your clients. Your organisation
includes the companies under common control with it.

## Are our rules ours?

Yes. The starter rules are under the Zero-Clause BSD licence, so the files you copy into `.mandately/` and change owe
us nothing, not even a notice.

## May I run Mandately for a client?

Yes, when you run it for a client within that client's own environment, as part of work you do for them, such as a
project. Running it for clients as a hosted or managed service is a Competing Offering and needs a commercial licence.

## May an agency host one Mandately for many clients?

Not under this licence. Offering Mandately's functions to third parties as a hosted or managed service, or embedding
it in a product offered to third parties, is a Competing Offering. Write to hello@mandately.ai about a commercial
licence.

## May I change the code?

Yes. You may copy, change and redistribute it, and use your changed copy in production on the same terms.

## When does a release become Apache-2.0?

Three years after that release's first public distribution. From then on that release is under the Apache License 2.0,
without the Competing Offering limit.

## How do I contribute?

Sign off each commit with `git commit -s`, and you license your contribution to us under the Apache License 2.0.
[CONTRIBUTING.md](CONTRIBUTING.md) has the details.
