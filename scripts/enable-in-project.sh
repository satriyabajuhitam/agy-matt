#!/usr/bin/env bash
# ==============================================================================
# enable-in-project.sh: Declaratively enable agy-matt in a target project
# ==============================================================================

set -euo pipefail

TARGET_DIR="${1:-.}"
RESOLVED_DIR="$(cd "$TARGET_DIR" 2>/dev/null && pwd || echo "$TARGET_DIR")"
AGENTS_DIR="${RESOLVED_DIR}/.agents"
CONFIG_FILE="${AGENTS_DIR}/plugins.json"

echo "Enabling agy-matt declaratively in: ${RESOLVED_DIR}"

mkdir -p "${AGENTS_DIR}"

if [[ -f "${CONFIG_FILE}" ]]; then
  echo "Found existing ${CONFIG_FILE}. Merging declaration..."
  python3 -c '
import json, sys

path = sys.argv[1]
try:
    with open(path, "r") as f:
        data = json.load(f)
except Exception:
    data = {}

if "entries" not in data:
    data["entries"] = []

entry_path = "~/.gemini/config/plugins/agy-matt"
exists = any(e.get("path") == entry_path for e in data["entries"] if isinstance(e, dict))

if not exists:
    data["entries"].append({"path": entry_path})
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print("Added agy-matt to entries in " + path)
else:
    print("agy-matt is already declared in " + path)
' "${CONFIG_FILE}"
else
  cat << 'EOF' > "${CONFIG_FILE}"
{
  "entries": [
    {
      "path": "~/.gemini/config/plugins/agy-matt"
    }
  ]
}
EOF
  echo "Created ${CONFIG_FILE} with agy-matt declaration."
fi

echo "✔ Successfully enabled agy-matt in ${RESOLVED_DIR}!"
echo "Antigravity will load agy-matt exclusively for this project."
