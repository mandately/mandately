# Write a connection

A connection reads a board or a git provider and turns what happened into the events Mandately's core understands. In
code, a connection is an adapter. The adapters are open source under Apache-2.0, so you can copy one to connect
another tool.

This page is the guide that ships beside the code, in `src/mandately/adapters/README.md`, built into these docs, so
the two always say the same. The same contracts cover the other things Mandately reads or drives: an alerts source, a
spend source, a ledger store, a scheduler, a cloud for test boxes and a tool call that waits for a person.

## The files you work with

| file | what it holds |
|---|---|
| `src/mandately/adapters/base.py` | the contracts: `Board` and `Forge`, each with its capabilities, `Alerts`, `Spend`, `Scheduler`, `Cloud` and `Approvals`, and the errors a connection raises |
| `src/mandately/adapters/conformance.py` | the checks your connection passes: `check_board`, `check_forge`, `check_alerts`, `check_spend`, `check_scheduler`, `check_cloud` and `check_approvals` |
| `src/mandately/core/events.py` | the event kinds the core understands |
| `src/mandately/adapters/http.py` | `Client`, which sends every write, and `NotConnected` |
| `src/mandately/adapters/needs.py` | how a connection declares what it needs in `NEEDS`: the permissions its calls use, its variables and its files |
| `tests/test_adapters.py` | a fake transport, to test against recorded responses |
| `tests/test_board_contract.py` | the board and forge contracts' checks, run against a small board and forge of each capability, Multica and GitHub |

<!-- if released -->
Read them in [the source](https://github.com/mandately/mandately/tree/main/src/mandately/adapters).
<!-- end -->

<!-- include: src/mandately/adapters/README.md -->
