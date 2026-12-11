#!/usr/bin/env bash
# The skills-only archive for OpenAI's plugin directory (Codex and ChatGPT): its portal takes a plugin's skills and
# its manifest, and refuses hooks and local MCP servers. The archive holds one folder, `mandately/`, with
# `.claude-plugin/plugin.json` less its `hooks` key, and `skills/`. The portal converts the manifest itself.
#   plugin/scripts/codex_archive.sh [OUT_DIR]    writes OUT_DIR/mandately-<version>-skills.zip (default: .)
set -euo pipefail
plugin=$(cd "$(dirname "$0")/.." && pwd)
out=$(cd "${1:-.}" && pwd)
python3 - "$plugin" "$out" <<'PY'
import json
import sys
import zipfile
from pathlib import Path

plugin, out = Path(sys.argv[1]), Path(sys.argv[2])
manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_text())
for key in ("hooks", "mcpServers"):
    manifest.pop(key, None)
# Without the hook and the server, the archive holds the skill alone, and its description says so.
manifest["description"] = ("Work inside your team's mandate: a skill that says how to read the brief, check a path, "
                           "ask a person and leave the end note.")
name, version = manifest["name"], manifest["version"]
path = out / f"{name}-{version}-skills.zip"
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr(f"{name}/.claude-plugin/plugin.json", json.dumps(manifest, indent=2) + "\n")
    for f in sorted((plugin / "skills").rglob("*")):
        if f.is_file():
            z.write(f, f"{name}/{f.relative_to(plugin)}")
print(path)
PY
