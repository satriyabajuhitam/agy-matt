#!/usr/bin/env bash
# ==============================================================================
# enable-in-project.sh: Enable agy-matt as a Workspace-Level Plugin (ADR 0010)
# ==============================================================================
# Conforms to Google Antigravity official specification:
# Places the plugin in .agents/plugins/agy-matt at the target project root.
# Supports Dual-Strategy:
#   1. Local/Booster Mode (Default): Machine-local symbolic link with auto-git-exclusion
#   2. Team Mode (--submodule): Version-controlled Git submodule for team repositories
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_SOURCE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEFAULT_REPO_URL="https://github.com/satriyabajuhitam/agy-matt.git"

MODE="symlink"
SOURCE_DIR="${DEFAULT_SOURCE_DIR}"
REPO_URL="${DEFAULT_REPO_URL}"
TARGET_DIR=""

show_help() {
  cat << 'EOF'
Usage: ./scripts/enable-in-project.sh [TARGET_DIR] [OPTIONS]

Enable agy-matt as a canonical Workspace-Level Plugin in a target project.

Arguments:
  TARGET_DIR              Target project directory (default: current directory ".")

Options:
  --submodule             Add as a Git submodule instead of a local symlink (Team mode)
  --repo <URL>            Repository URL for git submodule (default: https://github.com/satriyabajuhitam/agy-matt.git)
  --path <PATH>           Path to agy-matt source directory for symlink mode
  -h, --help              Show this help message and exit

Examples:
  # Local development (Symlink mode - default):
  ./scripts/enable-in-project.sh /path/to/my-project

  # Team repository (Git submodule mode):
  ./scripts/enable-in-project.sh /path/to/my-project --submodule
EOF
}

# Parse options
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      show_help
      exit 0
      ;;
    --submodule)
      MODE="submodule"
      shift
      ;;
    --repo)
      REPO_URL="$2"
      shift 2
      ;;
    --path)
      SOURCE_DIR="$2"
      shift 2
      ;;
    -*)
      echo "Error: Unknown option $1" >&2
      show_help
      exit 1
      ;;
    *)
      if [[ -z "$TARGET_DIR" ]]; then
        TARGET_DIR="$1"
      else
        echo "Error: Unexpected positional argument $1" >&2
        show_help
        exit 1
      fi
      shift
      ;;
  esac
done

TARGET_DIR="${TARGET_DIR:-.}"
if [[ ! -d "$TARGET_DIR" ]]; then
  echo "Error: Target directory '$TARGET_DIR' does not exist." >&2
  exit 1
fi

RESOLVED_DIR="$(cd "$TARGET_DIR" && pwd)"
AGENTS_DIR="${RESOLVED_DIR}/.agents"
PLUGINS_DIR="${AGENTS_DIR}/plugins"
PLUGIN_TARGET="${PLUGINS_DIR}/agy-matt"
SKILLS_DIR="${AGENTS_DIR}/skills"
CONFIG_FILE="${AGENTS_DIR}/plugins.json"
GITIGNORE_FILE="${RESOLVED_DIR}/.gitignore"

echo "=================================================================="
echo "Enabling agy-matt in: ${RESOLVED_DIR}"
echo "Activation Mode:     ${MODE}"
echo "=================================================================="

mkdir -p "${PLUGINS_DIR}"

# 1. Clean up legacy skill symlinks in .agents/skills/ (prevents skill duplication)
if [[ -d "${SKILLS_DIR}" ]]; then
  for f in "${SKILLS_DIR}"/*; do
    if [[ -L "$f" ]]; then
      target="$(readlink "$f" || true)"
      if [[ "$target" == *"agy-matt/skills"* ]]; then
        rm -f "$f"
      fi
    fi
  done
fi

# 2. Clean up legacy .agents/plugins.json declarations (ADR 0010 migration)
if [[ -f "${CONFIG_FILE}" ]]; then
  python3 -c '
import json, sys, os

path = sys.argv[1]
try:
    with open(path, "r") as f:
        data = json.load(f)
except Exception:
    sys.exit(0)

entries = data.get("entries", [])
new_entries = []
modified = False

for e in entries:
    if isinstance(e, dict):
        inc = e.get("include_only", [])
        if "agy-matt" in inc:
            inc = [x for x in inc if x != "agy-matt"]
            modified = True
            if inc:
                e["include_only"] = inc
                new_entries.append(e)
            # if inc is now empty and entry only existed for agy-matt, drop it
        else:
            new_entries.append(e)
    else:
        new_entries.append(e)

if modified:
    if new_entries:
        data["entries"] = new_entries
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        print("Cleaned up legacy agy-matt declaration from plugins.json.")
    else:
        os.remove(path)
        print("Removed obsolete plugins.json (was only declaring agy-matt).")
' "${CONFIG_FILE}"
fi

# 3. Apply Activation Strategy
if [[ "$MODE" == "submodule" ]]; then
  # Team / Submodule Mode
  if ! git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Target directory '$RESOLVED_DIR' is not a Git repository. Cannot use --submodule." >&2
    exit 1
  fi

  if [[ -L "${PLUGIN_TARGET}" ]]; then
    rm -f "${PLUGIN_TARGET}"
  fi

  if [[ -d "${PLUGIN_TARGET}/.git" || -f "${PLUGIN_TARGET}/.git" ]]; then
    echo "Submodule .agents/plugins/agy-matt already present. Updating..."
    git -C "$RESOLVED_DIR" submodule update --init --recursive .agents/plugins/agy-matt
  elif [[ -d "${PLUGIN_TARGET}" ]]; then
    echo "Warning: Directory ${PLUGIN_TARGET} already exists and is not a submodule."
  else
    echo "Adding Git submodule from ${REPO_URL} into .agents/plugins/agy-matt..."
    git -C "$RESOLVED_DIR" submodule add "${REPO_URL}" .agents/plugins/agy-matt
    git -C "$RESOLVED_DIR" submodule update --init --recursive .agents/plugins/agy-matt
  fi
else
  # Local / Symlink Mode (Default)
  RESOLVED_SOURCE="$(cd "$SOURCE_DIR" 2>/dev/null && pwd || echo "$SOURCE_DIR")"
  if [[ ! -f "${RESOLVED_SOURCE}/plugin.json" ]]; then
    echo "Error: Source directory '${RESOLVED_SOURCE}' does not appear to be agy-matt (plugin.json missing)." >&2
    exit 1
  fi

  # Self-hosting / dogfooding mode: link to self via relative symlink
  if [[ "${RESOLVED_SOURCE}" == "${RESOLVED_DIR}" ]]; then
    echo "Notice: Target directory is agy-matt itself. Setting up self-hosting dogfooding symlink..."
    ln -sfn ../.. "${PLUGIN_TARGET}"
    echo "Created canonical self-hosting symlink:"
    echo "  ${PLUGIN_TARGET} -> ../.."
  else
    if [[ -d "${PLUGIN_TARGET}" && ! -L "${PLUGIN_TARGET}" ]]; then
      echo "Warning: ${PLUGIN_TARGET} exists as a directory. Replacing with symlink..."
      rm -rf "${PLUGIN_TARGET}"
    fi

    ln -sfn "${RESOLVED_SOURCE}" "${PLUGIN_TARGET}"
    echo "Created canonical plugin symlink:"
    echo "  ${PLUGIN_TARGET} -> ${RESOLVED_SOURCE}"

    # Auto-exclude in .gitignore to avoid committing machine-local symlink
    IGNORE_ENTRY=".agents/plugins/agy-matt"
    if [[ -f "${GITIGNORE_FILE}" ]]; then
      if ! grep -Fxq "${IGNORE_ENTRY}" "${GITIGNORE_FILE}"; then
        echo "" >> "${GITIGNORE_FILE}"
        echo "# Machine-local agy-matt plugin symlink (ADR 0010)" >> "${GITIGNORE_FILE}"
        echo "${IGNORE_ENTRY}" >> "${GITIGNORE_FILE}"
        echo "Added ${IGNORE_ENTRY} to ${GITIGNORE_FILE}"
      fi
    else
      cat << EOF > "${GITIGNORE_FILE}"
# Machine-local agy-matt plugin symlink (ADR 0010)
${IGNORE_ENTRY}
EOF
      echo "Created ${GITIGNORE_FILE} with ${IGNORE_ENTRY}"
    fi
  fi
fi

echo ""
echo "🎉 agy-matt successfully enabled in ${RESOLVED_DIR}!"
echo "Canonical Location: ${PLUGIN_TARGET}"
echo "Scope: Workspace-Level Plugin (Antigravity Canonical Discovery)"
