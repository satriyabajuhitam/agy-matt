#!/usr/bin/env bash
# ==============================================================================
# enable-in-project.sh: Enable agy-matt as a Workspace-Level Plugin (ADR 0010, ADR 0012)
# ==============================================================================
# Conforms to Google Antigravity official specification:
# Places the plugin in .agents/plugins/agy-matt at the target project root.
# Supports Multi-Strategy Deployment:
#   1. Clean Standalone Copy (Default, ADR 0012): Physical directory copy with zero .gitignore pollution
#   2. Local/Dev Mode (--dev, --symlink): Machine-local symbolic link with auto-git-exclusion
#   3. Team Mode (--submodule): Version-controlled Git submodule for team repositories
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_SOURCE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEFAULT_REPO_URL="https://github.com/satriyabajuhitam/agy-matt.git"

MODE="copy"
VERIFY_ONLY=false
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
  --copy                  Install as a clean standalone physical directory (Default, ADR 0012)
  --dev, --symlink        Add as a machine-local symlink with .gitignore auto-exclusion (Local/Booster mode)
  --submodule             Add as a Git submodule instead of a physical copy (Team mode)
  --verify                Verify plugin installation and initialization status in TARGET_DIR
  --repo <URL>            Repository URL for git submodule (default: https://github.com/satriyabajuhitam/agy-matt.git)
  --path <PATH>           Path to agy-matt source directory for copy/symlink mode
  -h, --help              Show this help message and exit

Examples:
  # Clean standalone distribution (Default, ADR 0012):
  ./scripts/enable-in-project.sh /path/to/my-project

  # Local development (Symlink mode):
  ./scripts/enable-in-project.sh /path/to/my-project --dev

  # Team repository (Git submodule mode):
  ./scripts/enable-in-project.sh /path/to/my-project --submodule

  # Verify plugin installation status:
  ./scripts/enable-in-project.sh /path/to/my-project --verify
EOF
}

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
    --dev|--symlink)
      MODE="symlink"
      shift
      ;;
    --copy)
      MODE="copy"
      shift
      ;;
    --verify)
      VERIFY_ONLY=true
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
RESOLVED_SOURCE="$(cd "$SOURCE_DIR" 2>/dev/null && pwd || echo "$SOURCE_DIR")"
AGENTS_DIR="${RESOLVED_DIR}/.agents"
PLUGINS_DIR="${AGENTS_DIR}/plugins"
PLUGIN_TARGET="${PLUGINS_DIR}/agy-matt"
SKILLS_DIR="${AGENTS_DIR}/skills"
CONFIG_FILE="${AGENTS_DIR}/plugins.json"
GITIGNORE_FILE="${RESOLVED_DIR}/.gitignore"
IGNORE_ENTRY=".agents/plugins/agy-matt"

is_self_hosting_repo() {
  local project_root="$1"
  local manifest="${project_root}/plugin.json"
  if [[ ! -f "${manifest}" || ! -r "${manifest}" ]]; then
    return 1
  fi
  if command -v python3 >/dev/null 2>&1; then
    python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        data = json.load(f)
    sys.exit(0 if isinstance(data, dict) and data.get("name") == "agy-matt" else 1)
except Exception:
    sys.exit(1)
' "${manifest}" 2>/dev/null
    return $?
  fi
  grep -Eq '"name"[[:space:]]*:[[:space:]]*"agy-matt"' "${manifest}" 2>/dev/null
}

check_consumer_script_drift() {
  local project_root="$1"
  if is_self_hosting_repo "${project_root}"; then
    return 0
  fi

  local scripts_dir="${project_root}/scripts"
  local internal_dir="${scripts_dir}/internal"
  if [[ -d "${scripts_dir}" && ( ! -r "${scripts_dir}" || ! -x "${scripts_dir}" ) ]]; then
    echo "Advisory: Unable to inspect ${scripts_dir} for legacy script drift (permission denied)." >&2
    return 0
  fi
  if [[ -d "${internal_dir}" && ( ! -r "${internal_dir}" || ! -x "${internal_dir}" ) ]]; then
    echo "Advisory: Unable to inspect ${internal_dir} for legacy script drift (permission denied)." >&2
    return 0
  fi

  local legacy_scripts=(
    "scripts/internal/resolve_ticket.py"
    "scripts/internal/verify_integrity.py"
    "scripts/internal/implement_spawn.py"
    "scripts/internal/report_phase.py"
  )
  local stale_files=()
  local rel_path=""
  for rel_path in "${legacy_scripts[@]}"; do
    local full_path="${project_root}/${rel_path}"
    if [[ -e "${full_path}" || -L "${full_path}" ]]; then
      stale_files+=("${rel_path}")
    fi
  done

  if [[ ${#stale_files[@]} -gt 0 ]]; then
    echo "[DRIFT-WARNING] Stale legacy agy-matt plugin scripts detected outside .agents/plugins/agy-matt/ in ${project_root}:" >&2
    for rel_path in "${stale_files[@]}"; do
      echo "  - ${rel_path}" >&2
    done
    echo "  Remediation: Remove the shadowed legacy copies above and invoke .agents/plugins/agy-matt/scripts/agy-matt instead." >&2
  fi
  return 0
}

# Verification Diagnostic Mode (--verify) (ADR 0011, ADR 0012)
if [[ "$VERIFY_ONLY" == "true" ]]; then
  echo "=================================================================="
  echo "Verifying agy-matt in: ${RESOLVED_DIR}"
  echo "=================================================================="
  if [[ ! -e "${PLUGIN_TARGET}" && ! -L "${PLUGIN_TARGET}" ]]; then
    echo "Error: agy-matt is not installed in ${RESOLVED_DIR} (${PLUGIN_TARGET} missing)." >&2
    exit 1
  fi

  if [[ -L "${PLUGIN_TARGET}" ]]; then
    link_target="$(readlink "${PLUGIN_TARGET}" || true)"
    if [[ -f "${PLUGIN_TARGET}/plugin.json" ]]; then
      echo "✓ Healthy: agy-matt is canonically enabled as a symbolic link."
      echo "  Location: ${PLUGIN_TARGET} -> ${link_target}"
      check_consumer_script_drift "${RESOLVED_DIR}"
      exit 0
    else
      echo "Error: Broken symlink at ${PLUGIN_TARGET} (pointing to ${link_target})." >&2
      exit 1
    fi
  elif [[ -d "${PLUGIN_TARGET}" ]]; then
    if [[ -f "${PLUGIN_TARGET}/plugin.json" ]]; then
      echo "✓ Healthy: agy-matt is canonically enabled as a standalone physical directory."
      echo "  Location: ${PLUGIN_TARGET}"
      check_consumer_script_drift "${RESOLVED_DIR}"
      exit 0
    else
      echo "Error: Uninitialized or empty Git submodule / plugin directory detected at ${PLUGIN_TARGET}." >&2
      echo "Action Required: Initialize the submodule by running:" >&2
      echo "  git submodule update --init --recursive .agents/plugins/agy-matt" >&2
      exit 1
    fi
  else
    echo "Error: Unknown file type at ${PLUGIN_TARGET}." >&2
    exit 1
  fi
fi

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
      if [[ "$target" == *"agy-matt/skills"* || "$target" == "${RESOLVED_SOURCE}/skills"* || "$target" == "${DEFAULT_SOURCE_DIR}/skills"* ]]; then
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
elif [[ "$MODE" == "submodule" ]]; then
  # Team / Submodule Mode
  if ! git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Target directory '$RESOLVED_DIR' is not a Git repository. Cannot use --submodule." >&2
    exit 1
  fi

  # Auto-prune from .gitignore if transitioning from symlink mode (ADR 0011)
  if [[ -f "${GITIGNORE_FILE}" ]] && grep -Fxq "${IGNORE_ENTRY}" "${GITIGNORE_FILE}"; then
    echo "Notice: Pruning ${IGNORE_ENTRY} from ${GITIGNORE_FILE} for submodule mode..."
    python3 -c '
import sys
path, entry = sys.argv[1], sys.argv[2]
with open(path, "r") as f:
    lines = f.readlines()
new_lines = []
for line in lines:
    if entry in line:
        if new_lines and "agy-matt" in new_lines[-1]:
            new_lines.pop()
        continue
    new_lines.append(line)
with open(path, "w") as f:
    f.writelines(new_lines)
' "${GITIGNORE_FILE}" "${IGNORE_ENTRY}"
  fi

  if [[ -L "${PLUGIN_TARGET}" ]]; then
    rm -f "${PLUGIN_TARGET}"
  elif [[ -d "${PLUGIN_TARGET}" && ! -d "${PLUGIN_TARGET}/.git" && ! -f "${PLUGIN_TARGET}/.git" ]]; then
    echo "Notice: Removing existing non-submodule directory at ${PLUGIN_TARGET} for transition to submodule..."
    rm -rf "${PLUGIN_TARGET}"
  fi

  if [[ -d "${PLUGIN_TARGET}/.git" || -f "${PLUGIN_TARGET}/.git" ]]; then
    echo "Submodule .agents/plugins/agy-matt already present. Updating..."
    git -C "$RESOLVED_DIR" -c protocol.file.allow=always submodule update --init --recursive .agents/plugins/agy-matt
  elif [[ -d "${PLUGIN_TARGET}" ]]; then
    echo "Warning: Directory ${PLUGIN_TARGET} already exists and is not a submodule."
  else
    echo "Adding Git submodule from ${REPO_URL} into .agents/plugins/agy-matt..."
    git -C "$RESOLVED_DIR" -c protocol.file.allow=always submodule add "${REPO_URL}" .agents/plugins/agy-matt
    git -C "$RESOLVED_DIR" -c protocol.file.allow=always submodule update --init --recursive .agents/plugins/agy-matt
  fi

elif [[ "$MODE" == "symlink" ]]; then
  # Local / Dev Mode (--dev / --symlink) (ADR 0010, ADR 0012)
  # Clean de-index if transitioning from Git submodule mode (ADR 0011)
  if git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    if git -C "$RESOLVED_DIR" submodule status .agents/plugins/agy-matt >/dev/null 2>&1 || [[ -f "${RESOLVED_DIR}/.gitmodules" && $(grep -c "agy-matt" "${RESOLVED_DIR}/.gitmodules" || true) -gt 0 ]]; then
      echo "Notice: De-indexing existing submodule .agents/plugins/agy-matt for transition to symlink..."
      git -C "$RESOLVED_DIR" submodule deinit -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
      git -C "$RESOLVED_DIR" rm -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
      rm -rf "${PLUGIN_TARGET}"
    fi
  fi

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

elif [[ "$MODE" == "copy" ]]; then
  # Clean Standalone Copy Mode (Default, ADR 0012)
  # Clean de-index if transitioning from Git submodule mode
  if git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    if git -C "$RESOLVED_DIR" submodule status .agents/plugins/agy-matt >/dev/null 2>&1 || [[ -f "${RESOLVED_DIR}/.gitmodules" && $(grep -c "agy-matt" "${RESOLVED_DIR}/.gitmodules" || true) -gt 0 ]]; then
      echo "Notice: De-indexing existing submodule .agents/plugins/agy-matt for transition to clean copy..."
      git -C "$RESOLVED_DIR" submodule deinit -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
      git -C "$RESOLVED_DIR" rm -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
      rm -rf "${PLUGIN_TARGET}"
    fi
  fi

  # Replace existing symlink if transitioning from symlink mode
  if [[ -L "${PLUGIN_TARGET}" ]]; then
    echo "Notice: Removing existing symlink at ${PLUGIN_TARGET} for transition to clean copy..."
    rm -f "${PLUGIN_TARGET}"
  fi

  # Auto-prune from .gitignore if transitioning from symlink mode (ADR 0012 zero pollution)
  if [[ -f "${GITIGNORE_FILE}" ]] && grep -Fxq "${IGNORE_ENTRY}" "${GITIGNORE_FILE}"; then
    echo "Notice: Pruning ${IGNORE_ENTRY} from ${GITIGNORE_FILE} for clean copy mode..."
    python3 -c '
import sys
path, entry = sys.argv[1], sys.argv[2]
with open(path, "r") as f:
    lines = f.readlines()
new_lines = []
for line in lines:
    if entry in line:
        if new_lines and "agy-matt" in new_lines[-1]:
            new_lines.pop()
        continue
    new_lines.append(line)
with open(path, "w") as f:
    f.writelines(new_lines)
' "${GITIGNORE_FILE}" "${IGNORE_ENTRY}"
  fi

  if ! mkdir -p "${PLUGIN_TARGET}" 2>/dev/null || [[ ! -w "${PLUGIN_TARGET}" ]]; then
    echo "Error: Destination directory '${PLUGIN_TARGET}' is not writable." >&2
    exit 1
  fi

  # Strictly copy runtime assets per ADR 0012
  RUNTIME_ASSETS=(
    "plugin.json"
    "hooks.json"
    "icon.png"
    "README.md"
    "skills"
    "agents"
    "rules"
    "scripts"
    "hooks"
    "templates"
    "schemas"
  )
  echo "Copying clean runtime bundle into ${PLUGIN_TARGET}..."
  for asset in "${RUNTIME_ASSETS[@]}"; do
    SOURCE_PATH="${RESOLVED_SOURCE}/${asset}"
    if [[ ! -e "${SOURCE_PATH}" ]]; then
      if [[ -L "${SOURCE_PATH}" ]]; then
        echo "Error: Runtime asset '${asset}' is a broken or cyclic symlink: ${SOURCE_PATH}" >&2
      else
        echo "Error: Required runtime asset '${asset}' not found in source directory: ${SOURCE_PATH}" >&2
      fi
      exit 1
    fi
    if [[ ! -r "${SOURCE_PATH}" || ( -d "${SOURCE_PATH}" && ! -x "${SOURCE_PATH}" ) ]]; then
      echo "Error: Required runtime asset '${asset}' is not readable: ${SOURCE_PATH}" >&2
      exit 1
    fi
    rm -rf "${PLUGIN_TARGET}/${asset}"
    if ! cp -R "${SOURCE_PATH}" "${PLUGIN_TARGET}/${asset}"; then
      echo "Error: Failed to copy runtime asset '${asset}' to ${PLUGIN_TARGET}" >&2
      exit 1
    fi
  done

  # Strictly ensure developer/authoring artifacts are excluded
  rm -rf "${PLUGIN_TARGET}/.git" "${PLUGIN_TARGET}/evals" "${PLUGIN_TARGET}/tests" "${PLUGIN_TARGET}/docs" \
         "${PLUGIN_TARGET}/PROJECT_STATE.md" "${PLUGIN_TARGET}/ARCHITECTURE.md" "${PLUGIN_TARGET}/.agents" \
         "${PLUGIN_TARGET}/.scratch" "${PLUGIN_TARGET}/CODING_STANDARDS.md" "${PLUGIN_TARGET}/GLOSSARY.md"

  find "${PLUGIN_TARGET}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "${PLUGIN_TARGET}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true

  # Ensure executable permissions on runtime scripts and hooks
  if [[ -d "${PLUGIN_TARGET}/scripts" ]]; then
    if ! chmod -R +x "${PLUGIN_TARGET}/scripts"; then
      echo "Error: Failed to set executable permissions on ${PLUGIN_TARGET}/scripts" >&2
      exit 1
    fi
  fi
  if [[ -d "${PLUGIN_TARGET}/hooks" ]]; then
    if ! chmod -R +x "${PLUGIN_TARGET}/hooks"; then
      echo "Error: Failed to set executable permissions on ${PLUGIN_TARGET}/hooks" >&2
      exit 1
    fi
  fi

  echo "Installed clean standalone physical bundle into ${PLUGIN_TARGET}"
else
  echo "Error: Unknown activation mode '$MODE'." >&2
  exit 1
fi

echo ""
echo "🎉 agy-matt successfully enabled in ${RESOLVED_DIR}!"
echo "Canonical Location: ${PLUGIN_TARGET}"
echo "Scope: Workspace-Level Plugin (Antigravity Canonical Discovery)"
