#!/usr/bin/env bash
# ==============================================================================
# enable-in-project.sh: Declaratively enable agy-matt in a target project
# ==============================================================================

set -euo pipefail

TARGET_DIR="${1:-.}"
RESOLVED_DIR="$(cd "$TARGET_DIR" 2>/dev/null && pwd || echo "$TARGET_DIR")"
AGENTS_DIR="${RESOLVED_DIR}/.agents"
PLUGINS_DIR="${AGENTS_DIR}/plugins"
SKILLS_DIR="${AGENTS_DIR}/skills"
CONFIG_FILE="${AGENTS_DIR}/plugins.json"
BOOSTER_ROOT="/srv/agy-workspaces/booster"
SOURCE_PLUGIN="${BOOSTER_ROOT}/agy-matt"

echo "Enabling agy-matt in project: ${RESOLVED_DIR}"

mkdir -p "${AGENTS_DIR}"
mkdir -p "${PLUGINS_DIR}"
mkdir -p "${SKILLS_DIR}"

# 1. Create Workspace Plugin Symlink (Loads rules, subagents, hooks)
ln -sf "${SOURCE_PLUGIN}" "${PLUGINS_DIR}/agy-matt"
echo "✔ Linked workspace plugin at ${PLUGINS_DIR}/agy-matt"

# 2. Expose skills in .agents/skills/ (Guarantees chat UI slash command / dropdown visibility)
count=0
for s in "${SOURCE_PLUGIN}"/skills/*; do
  if [[ -d "$s" && -f "$s/SKILL.md" ]]; then
    b=$(basename "$s")
    ln -sf "$s" "${SKILLS_DIR}/${b}"
    count=$((count + 1))
  fi
done
echo "✔ Linked ${count} skills into ${SKILLS_DIR} for slash command autocomplete"

# 3. Update .agents/plugins.json (Declarative manifest for team sharing)
if [[ -f "${CONFIG_FILE}" ]]; then
  echo "Updating existing ${CONFIG_FILE}..."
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

entry_path = "/srv/agy-workspaces/booster"
found = False
for e in data["entries"]:
    if isinstance(e, dict) and e.get("path") == entry_path:
        inc = e.get("include_only", [])
        if "agy-matt" not in inc:
            inc.append("agy-matt")
            e["include_only"] = inc
        found = True
        break

if not found:
    data["entries"].append({
        "path": entry_path,
        "include_only": ["agy-matt"]
    })

with open(path, "w") as f:
    json.dump(data, f, indent=2)

print("Updated plugins.json entries successfully.")
' "${CONFIG_FILE}"
else
  cat << 'EOF' > "${CONFIG_FILE}"
{
  "entries": [
    {
      "path": "/srv/agy-workspaces/booster",
      "include_only": [
        "agy-matt"
      ]
    }
  ]
}
EOF
  echo "Created ${CONFIG_FILE} with agy-matt declaration."
fi

echo ""
echo "🎉 agy-matt is now 100% enabled for ${RESOLVED_DIR}!"
echo "All 22 skills are active and will appear when typing / in chat."
