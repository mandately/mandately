# SPDX-License-Identifier: BUSL-1.1
"""The signed export: the ledger as a folder an auditor can check against the team's published key, with tools they
already have. It is what makes the ledger an audit record (evidence.chain says why the chain alone is not).

<folder>/ledger.json          the body: every row, its consent block included (the documented human oversight), with
                              a hash of its own; every entry of the hash chain in seq order, a transition with its
                              hash and its `data` (an export made before schema 4 has none: its values are read from
                              the ids, as the step to schema 4 fills them), or the seq and hash retention left of one
                              it removed; and the marks MARKS names, by name (an export made before STK-4278 has none)
<folder>/manifest.json        what the export holds: the counts, the chain's first and last hash, when it was exported,
                              who signed it, and the SHA-256 of ledger.json and of its rows
<folder>/manifest.json.sig    the manifest's signature: OpenSSH `ssh-keygen -Y sign`, namespace NAMESPACE
<folder>/agt-audit.json       the same chain in the Microsoft Agent Governance Toolkit's audit format (below); the
                              manifest holds its SHA-256 too

`verify` checks the signature against an allowed_signers file, then the rows, the chain and the body against the
signed manifest, then the toolkit's file, and names the first thing that fails. By hand, an auditor runs
    ssh-keygen -Y verify -f allowed_signers -I <signer> -n mandately-export -s manifest.json.sig < manifest.json
    sha256sum ledger.json     (the manifest's body_sha256)
and recomputes the chain by the rule in evidence.chain.

The key is the team's own: only its path is passed to ssh-keygen, and nothing here reads, copies or writes it. No
dependency beyond the standard library and the OpenSSH client.

AGT_FILE holds the chain in the Microsoft Agent Governance Toolkit's audit format (its AUDIT-COMPLIANCE spec 1.0,
§4.3 the entry, §4.4 its hash, §9 the chain and the Merkle root; what its `AuditLog.export()` writes), so an auditor
who runs the toolkit checks the record with its own `MerkleAuditChain` (docs/interoperate.md). It is a view of the
chain in ledger.json, not a second record: each entry carries the ledger's own entry, seq and hash included, in
`data`, which the toolkit's hash covers, and the same chain always gives the same file. `agt` gives it for an export
made before the file existed.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from mandately.core.ledger import Ledger, Transition
from mandately.evidence import chain

FORMAT = "mandately-export/1"
NAMESPACE = "mandately-export"
BODY, MANIFEST = "ledger.json", "manifest.json"
AGT_FILE = "agt-audit.json"
SIGNATURE = MANIFEST + ".sig"           # the name ssh-keygen -Y sign gives it
# The marks the body carries, by prefix (STK-4278): `runs:<repo>`, the commit each running system runs and since when,
# and `runs:<repo>@<commit>`, the first time it ran each commit (STK-4305) (core.waits RUNS and `runs`, kept by
# `mand up --follow`), which `after_live` and a change's `live_at` read, so a replay of the
# export reads them as the stack did; and `idle:<day>` and `idle:now` (core.idle MARK, NOW, STK-4996), the minutes each
# agent was idle with work by day and why, and held by what a person set, which are agents' ids, roles, issue keys and
# numbers. Only these: a mark is a pass's working state beside the ledger, outside the hash chain and retention's
# erasure, and others hold a person's words (a notice's text, a chat's name).
MARKS = ("runs:", "idle:")


class ExportError(Exception):
    """The export could not be written or signed; the message says why and what to do."""


def _iso(v):
    return v.astimezone(timezone.utc).isoformat() if isinstance(v, datetime) else v


def _json(doc) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def row_hash(row: dict) -> str:
    """A row's own hash in the export: SHA-256 over its fields but `hash`, as sorted compact JSON."""
    body = {k: v for k, v in row.items() if k != "hash"}
    return _sha(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())


def _rows_sha(rows: list[dict]) -> str:
    return _sha("\n".join(r.get("hash", "") for r in rows).encode())


def body(ledger: Ledger) -> dict:
    """The ledger as the export holds it: rows by id, the chain in seq order, and the marks MARKS names, by name."""
    rows = []
    for r in sorted(ledger.rows(), key=lambda r: r.id):
        d = {k: _iso(v) for k, v in dataclasses.asdict(r).items()}
        d["hash"] = row_hash(d)
        rows.append(d)
    entries = []
    for seq, t in ledger.chain():
        if isinstance(t, chain.Erased):
            entries.append({"seq": seq, "erased": True, "hash": t.hash})
        else:
            entries.append({"seq": seq, **{k: _iso(v) for k, v in dataclasses.asdict(t).items()}})
    marks = {name: value for prefix in MARKS for name, value in ledger.marks(prefix).items()}
    return {"format": FORMAT, "rows": rows, "chain": entries, "marks": dict(sorted(marks.items()))}


def _manifest(doc: dict, data: bytes, agt_data: bytes, signer: str, now: datetime) -> dict:
    entries = doc["chain"]
    return {"format": FORMAT, "namespace": NAMESPACE, "signer": signer, "exported_at": _iso(now),
            "body": BODY, "body_sha256": _sha(data), "agt": AGT_FILE, "agt_sha256": _sha(agt_data),
            "rows": len(doc["rows"]), "rows_sha256": _rows_sha(doc["rows"]),
            "transitions": sum(1 for e in entries if not e.get("erased")),
            "erased": sum(1 for e in entries if e.get("erased")),
            "chain_first": entries[0]["hash"] if entries else None,
            "chain_last": entries[-1]["hash"] if entries else None}


def _ssh_keygen() -> str:
    exe = shutil.which("ssh-keygen")
    if not exe:
        raise ExportError("ssh-keygen is not installed. It comes with the OpenSSH client: install that, then run "
                          "this again.")
    return exe


def write(ledger: Ledger, folder: Path, signer: str, key: Path | None = None, now: datetime | None = None) -> dict:
    """Write the export into `folder` (new, or empty) and sign its manifest with `key`; returns the manifest. Without
    a key the export is unsigned: only tests write one. Refuses a ledger whose chain does not hold."""
    from mandately.core import migrations
    problems = chain.verify(ledger.chain(), refill=migrations.fill)
    if problems:
        raise ExportError(f"The ledger's chain does not hold ({problems[0]}), so an export of it would not verify. "
                          "Nothing was written.")
    folder = Path(folder)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ExportError(f"{folder} already holds files. Name a new folder.")
    if key is not None:
        exe = _ssh_keygen()
        if not Path(key).is_file():
            raise ExportError(f"No key at {key}. Pass the path of your team's signing key.")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    doc = body(ledger)
    data = _json(doc)
    now = now or datetime.now(timezone.utc)
    agt_data = _json(_agt(doc["chain"], _iso(now)))
    manifest = _manifest(doc, data, agt_data, signer, now)
    (folder / BODY).write_bytes(data)
    (folder / AGT_FILE).write_bytes(agt_data)
    (folder / MANIFEST).write_bytes(_json(manifest))
    if key is not None:
        r = subprocess.run([exe, "-Y", "sign", "-f", str(key), "-n", NAMESPACE, str(folder / MANIFEST)],
                           capture_output=True, text=True)
        if r.returncode != 0 or not (folder / SIGNATURE).is_file():
            detail = (r.stderr or r.stdout).strip().splitlines()
            raise ExportError(f"ssh-keygen could not sign the manifest ({detail[-1] if detail else r.returncode}). "
                              f"The export in {folder} is unsigned.")
    return manifest


def _transition(e: dict) -> Transition:
    """An entry of the chain as a transition. One with no `data`, from an export made before schema 4, reads its values
    from its event id as the step to schema 4 fills them (core.migrations `fill`)."""
    from mandately.core import migrations
    names = {f.name for f in dataclasses.fields(Transition)}
    if set(e) - {"data"} != names - {"data"} | {"seq"} or not isinstance(e.get("data", {}), dict):
        raise ValueError
    kw = {k: e[k] for k in names if k in e}
    kw["at"] = datetime.fromisoformat(kw["at"])
    t = Transition(**kw)
    if "data" not in e:
        t.data = migrations.fill(t)
    return t


def verify(folder: Path, allowed_signers: Path | None) -> list[str]:
    """The first thing that fails in the export at `folder`, or an empty list when it verifies. Without
    `allowed_signers` the signature is not checked: only tests do that."""
    folder = Path(folder)
    for name in (MANIFEST, BODY) + ((SIGNATURE,) if allowed_signers is not None else ()):
        if not (folder / name).is_file():
            return [f"{name} is missing from {folder}"]
    raw = (folder / MANIFEST).read_bytes()
    try:
        manifest = json.loads(raw)
        signer = str(manifest["signer"])
    except (ValueError, KeyError, TypeError):
        return [f"{MANIFEST} is not a manifest this version reads: it changed after export"]

    if allowed_signers is not None:
        if not Path(allowed_signers).is_file():
            return [f"no allowed signers file at {allowed_signers}"]
        r = subprocess.run([_ssh_keygen(), "-Y", "verify", "-f", str(allowed_signers), "-I", signer,
                            "-n", NAMESPACE, "-s", str(folder / SIGNATURE)], input=raw, capture_output=True)
        if r.returncode != 0:
            detail = (r.stderr or r.stdout).decode(errors="replace").strip().splitlines()
            return [f"the signature does not hold: {MANIFEST} changed after it was signed, or the key that signed it "
                    f"is not {signer}'s in {Path(allowed_signers).name}"
                    + (f" (ssh-keygen: {detail[-1]})" if detail else "")]

    data = (folder / BODY).read_bytes()
    doc = None
    try:
        doc = json.loads(data)
        rows, entries = doc["rows"], doc["chain"]
    except (ValueError, KeyError, TypeError):
        rows = entries = None
    marks = doc.get("marks", {}) if isinstance(doc, dict) else None
    if not isinstance(rows, list) or not isinstance(entries, list) or not isinstance(marks, dict) or \
            not all(isinstance(k, str) and isinstance(v, str) for k, v in marks.items()):
        return [f"{BODY} is not readable as an export: it changed after export"]

    for i, r in enumerate(rows):
        if not isinstance(r, dict) or r.get("hash") != row_hash(r):
            return [f"row {r.get('id') if isinstance(r, dict) else i + 1} changed after export"]
    if len(rows) != manifest.get("rows"):
        return [f"the manifest says {manifest.get('rows')} rows, and {BODY} holds {len(rows)}"]
    if _rows_sha(rows) != manifest.get("rows_sha256"):
        return [f"the rows in {BODY} differ from the signed ones: a row was added, removed or changed with its hash"]

    links = []
    for i, e in enumerate(entries):
        try:
            seq = int(e["seq"])
            if e.get("erased") is True and set(e) == {"seq", "erased", "hash"}:
                links.append((seq, chain.Erased(str(e["hash"]))))
            else:
                links.append((seq, _transition(e)))
        except (ValueError, KeyError, TypeError, AttributeError):
            return [f"entry {i + 1} of the chain in {BODY} is not in the exported form: it changed after export"]
    from mandately.core import migrations
    problems = chain.verify(links, refill=migrations.fill)
    if problems:
        return [f"{BODY}: {problems[0]}"]
    kept = sum(1 for _, t in links if not isinstance(t, chain.Erased))
    if (kept, len(links) - kept) != (manifest.get("transitions"), manifest.get("erased")):
        return [f"the manifest says {manifest.get('transitions')} transitions and {manifest.get('erased')} removed, "
                f"and {BODY} holds {kept} and {len(links) - kept}"]
    ends = (links[0][1].hash, links[-1][1].hash) if links else (None, None)
    if ends != (manifest.get("chain_first"), manifest.get("chain_last")):
        return [f"the chain in {BODY} starts or ends at a different hash than the signed one: an entry changed and "
                "the chain was recomputed after export"]

    if _sha(data) != manifest.get("body_sha256"):
        return [f"{BODY} changed after export: its SHA-256 differs from the signed one"]
    if "agt_sha256" in manifest:            # an export made before the file existed has none
        if not (folder / AGT_FILE).is_file():
            return [f"{AGT_FILE} is missing from {folder}"]
        agt_data = (folder / AGT_FILE).read_bytes()
        if _sha(agt_data) != manifest["agt_sha256"]:
            return [f"{AGT_FILE} changed after export: its SHA-256 differs from the signed one"]
        if agt_data != _json(_agt(entries, manifest.get("exported_at"))):
            return [f"{AGT_FILE} is not the chain in {BODY}"]
    return []


# --- Microsoft's format ---------------------------------------------------------------------------------------------
AGT = "agt-audit/1.0"
# The toolkit's decision words (spec §2.4) for the ledger's verdicts; `record` judges nothing, so it has none.
AGT_DECISION = {"proceed": "allow", "ask": "escalate", "refuse": "deny"}
AGT_EMPTY = "0" * 64                    # the toolkit's padding leaf in its Merkle tree


def agt_hash(entry: dict) -> str:
    """An entry's hash by the toolkit's rule (spec §4.4, `AuditEntry.compute_hash`): SHA-256 over these nine fields
    as JSON with sorted keys, in Python's default layout, which is the toolkit's own."""
    fields = ("entry_id", "event_type", "agent_did", "action", "resource", "data", "outcome", "previous_hash")
    doc = {k: entry[k] for k in fields}
    doc["timestamp"] = datetime.fromisoformat(entry["timestamp"]).isoformat()
    return _sha(json.dumps(doc, sort_keys=True).encode())


def agt_root(hashes: list[str]) -> str | None:
    """The toolkit's Merkle root over the entry hashes (spec §9.3): leaves padded with AGT_EMPTY to a power of two,
    each parent SHA-256 over its two children's hex digests."""
    if not hashes:
        return None
    level = list(hashes)
    while len(level) & (len(level) - 1):
        level.append(AGT_EMPTY)
    while len(level) > 1:
        level = [_sha((level[i] + level[i + 1]).encode()) for i in range(0, len(level), 2)]
    return level[0]


def agt(folder: Path) -> dict:
    """The export at `folder` in the toolkit's format, what AGT_FILE holds. Checks the export first, without its
    signature: run `verify` with the team's allowed signers for that. Raises ExportError when it does not hold."""
    folder = Path(folder)
    problems = verify(folder, None)
    if problems:
        raise ExportError(f"The export does not verify ({problems[0]}), so it was not converted.")
    manifest = json.loads((folder / MANIFEST).read_bytes())
    return _agt(json.loads((folder / BODY).read_bytes())["chain"], manifest["exported_at"])


def _agt(entries: list[dict], exported_at: str | None) -> dict:
    """The chain `entries`, as ledger.json holds it, in the toolkit's format."""
    removed_at = {}                     # an erased seq -> when the record that removed it was made
    for e in entries:
        if not e.get("erased"):
            for s in chain.erased_seqs(_transition(e)):
                removed_at[s] = e["at"]
    out, prev = [], ""
    for e in entries:
        if e.get("erased"):
            fields = {"timestamp": removed_at[e["seq"]], "event_type": "erased", "agent_did": "", "action": "erased",
                      "resource": None, "policy_decision": None, "matched_rule": None}
        else:
            fields = {"timestamp": e["at"], "event_type": "erasure" if e["to_state"] == chain.ERASED else "transition",
                      "agent_did": e["actor"], "action": e["to_state"], "resource": e["row_id"],
                      "policy_decision": AGT_DECISION.get(e["verdict"]), "matched_rule": e["rule"] or None}
        entry = {"entry_id": f"audit_{e['seq']:016x}", **fields, "data": e, "outcome": "success",
                 "previous_hash": prev}
        entry["entry_hash"] = prev = agt_hash(entry)
        out.append(entry)
    root = agt_root([x["entry_hash"] for x in out])
    return {"format": AGT, "exported_at": exported_at, "merkle_root": root, "chain_root": root,
            "entry_count": len(out), "entries": out}


def agt_verify(doc: dict) -> list[str]:
    """The first thing that fails in a document in the toolkit's format, by its rule (spec §9.7, then the root of
    §9.3), or an empty list when it holds. What the toolkit's own check finds, for a machine without it."""
    try:
        entries = list(doc["entries"])
        prev = ""
        for i, e in enumerate(entries):
            if e["entry_hash"] != agt_hash(e):
                return [f"entry {i} changed after it was hashed"]
            if e["previous_hash"] != prev:
                return [f"the chain breaks at entry {i}"]
            prev = e["entry_hash"]
    except (KeyError, TypeError, ValueError):
        return ["the document is not in the toolkit's format"]
    if doc.get("entry_count") != len(entries):
        return [f"entry_count says {doc.get('entry_count')}, and the document holds {len(entries)}"]
    if doc.get("merkle_root") != agt_root([e["entry_hash"] for e in entries]):
        return ["merkle_root is not the root of these entries"]
    return []
