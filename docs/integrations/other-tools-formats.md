# Other tools' formats

Where another tool already has a format for the same thing, Mandately uses it instead of its own. This page names what
we read, what each covers, and what Mandately takes from it. Each source was read on 7 November 2026.

| source | read at | what it covers | what Mandately takes |
|---|---|---|---|
| Microsoft Agent Governance Toolkit | commit `fa310ff`, its audit spec 1.0 and the code behind it | a chain of hashed entries with a Merkle root, a log signed with a shared secret, a signed record per session, and a map of controls to standards | the chain and its root: every export holds the ledger in this format |
| HumanLayer, its Python SDK | version 0.7.9 | one tool call an agent wants to make, and a person's answer to it | the shape of a connection for that answer |
| `derrtaderr/multi-agent-merge-gate` | commit `11f19ba` | a check before a merge that gives one verdict from its evidence, with every reason | nothing: it describes such a check, and holds no record format |

## The ledger in Microsoft's format

Every [export](../workspace-management/keep-export-and-verify.md#export) holds `agt-audit.json`: the ledger's chain in the toolkit's audit format. It is the
same record as `ledger.json`, written a second way, so an auditor who uses the toolkit checks it with its own code.

Each transition on the ledger becomes one entry:

| the toolkit's field | from the ledger |
|---|---|
| `entry_id` | `audit_` and the transition's seq, as 16 hex digits |
| `timestamp` | when the transition was recorded |
| `event_type` | `transition`; `erasure` for a removal [retention](../reference/ledger-kinds.md) recorded; `erased` for the place a removed transition leaves |
| `agent_did` | who made it happen, as the ledger names them |
| `action` | the state it moved to |
| `resource` | the row: the issue or change it is about |
| `policy_decision` | what the rules said: `allow` for proceed, `escalate` for ask, `deny` for refuse; empty where the rules only record |
| `matched_rule` | the rule behind it |
| `data` | the transition exactly as `ledger.json` holds it, with its seq and its hash on the ledger |
| `previous_hash`, `entry_hash` | the toolkit's chain: SHA-256 over the entry's fields and the hash before it |

The file also holds the toolkit's Merkle root over every entry. The signed manifest holds the SHA-256 of the file, so
`mand verify` checks it with the rest of the export. The ledger's own hash rides inside each entry's `data`, which the
toolkit's hash covers, so the two chains vouch for each other.

### Check it with the toolkit

First check the signature, as [Verify](../workspace-management/keep-export-and-verify.md#verify) shows. Then, with the toolkit installed
(`pip install agent-governance-toolkit-core`), run this in the export's folder:

```python
import json
from agentmesh.governance.audit import AuditEntry, MerkleAuditChain

doc = json.load(open("agt-audit.json"))
chain = MerkleAuditChain()
chain._entries = [AuditEntry.model_validate(e) for e in doc["entries"]]
print(chain.verify_chain())
chain._rebuild_tree()
print(chain.get_root_hash() == doc["merkle_root"])
```

It prints `(True, None)`, then `True`. An entry changed after export prints the first entry whose hash differs. The
toolkit reads a chain it wrote itself, so the code puts the entries in place before it checks them.

The toolkit's version 5.0.0 builds its root in 2 ways that differ once a chain holds 5 entries or more. Its main branch
at `fa310ff` has the fix. The rebuild above gives the same root in both, and it matches the file.

### What Mandately leaves out

- **The log signed with a shared secret.** Anyone who can check it holds the secret, and so can sign a changed copy.
  Your export is signed with a key only your team holds, and checked with its public half.
- **The signed record per session.** It needs a signing key in a format of its own and a package of its own. Your
  export keeps one signature, made with OpenSSH. It can follow when an auditor asks for it.
- **The map of controls to standards.** Mapping rules to a standard is separate work, with its own review.

## A tool call that waits for a person

Some tools let an agent ask a person before one call runs, such as sending an invoice. Mandately's contract for that
connection takes HumanLayer's shape:

| the call | the answer |
|---|---|
| the agent run that asks | when it was asked |
| the call's own id | when the person answered |
| the tool | yes or no |
| its arguments, exactly | the person's comment, which a no always carries |
| the issue the run works on | which of the call's ways to say no the person picked, and who answered |

Two rules come from Microsoft's toolkit:

- **An answer is for one exact call.** Each answer carries a SHA-256 digest of the tool and its arguments. A yes for
  one amount lets nothing else run, even under the same call id.
- **No answer is a no.** A call waits until a person says yes. A timeout never counts as a yes.

Mandately has no HumanLayer connection yet. The contract and its check are in `src/mandately/adapters/`, in
`base.py` and `conformance.py`, so a connection is tested the way the board and git connections are.
