#!/usr/bin/env python3
"""Rebuild src/mandately/admin/reads.json, the keys the loaders read (guards 5.3 and 5.16, STK-4076), from every test's
reads: tests/conftest.py writes each worker's into the folder MAND_READS_OUT names, each key by its place in its file's
schema (cli/admin.py `canonical`), and this merges them. Gather in parts, as the tests lane runs:

    MAND_READS_OUT=$TMPDIR/reads python3 -m pytest tests -q -m 'not pages' -n 6 --shard K/12    # K from 1 to 12
    python3 scripts/schema_reads.py $TMPDIR/reads           # the file is what the folder holds
    python3 scripts/schema_reads.py --add $TMPDIR/reads     # the file's keys and the folder's: after some tests only
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "src" / "mandately" / "admin" / "reads.json"


def main(argv: list[str]) -> int:
    folders = [Path(a) for a in argv if a != "--add"]
    if len(folders) != 1 or not folders[0].is_dir():
        print(__doc__, file=sys.stderr)
        return 2
    keys: dict[str, set[tuple[str, ...]]] = {}
    if "--add" in argv and FILE.is_file():
        for name, listed in json.loads(FILE.read_text()).items():
            keys.setdefault(name, set()).update(tuple(k) for k in listed)
    for part in sorted(folders[0].glob("*.json")):
        for name, key in json.loads(part.read_text()):
            keys.setdefault(name, set()).add(tuple(key))
    rows = [f"  {json.dumps(name)}: [\n" + ",\n".join(f"    {json.dumps(list(k))}" for k in sorted(keys[name]))
            + "\n  ]" for name in sorted(keys)]
    FILE.write_text("{\n" + ",\n".join(rows) + "\n}\n")
    print(f"{FILE.name}: {sum(map(len, keys.values()))} keys in {len(keys)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
