#!/usr/bin/env bash
# ==============================================================================
# enable-in-project.sh: Enable agy-matt as a Workspace-Level Plugin (ADR 0010, ADR 0012)
# ==============================================================================
# Conforms to Google Antigravity official specification:
# Places the plugin in .agents/plugins/agy-matt at the target project root.
# Supports Multi-Strategy Deployment:
#   1. Clean Standalone Copy (Default, ADR 0012): Physical directory copy with zero .gitignore pollution
#   2. Isolated Physical Self-Hosting: Delegates to scripts/install.sh (GitHub) by default,
#      or stages 11 runtime assets via mktemp -d with --from-local
#   3. Team Mode (--submodule): Version-controlled Git submodule for team repositories
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DEFAULT_SOURCE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd -P)"
DEFAULT_REPO_URL="https://github.com/satriyabajuhitam/agy-matt.git"

MODE="copy"
EXPLICIT_COPY=false
EXPLICIT_SUBMODULE=false
FROM_LOCAL=false
VERIFY_ONLY=false
SOURCE_DIR="${DEFAULT_SOURCE_DIR}"
REPO_URL="${DEFAULT_REPO_URL}"
TARGET_DIR=""
STAGING_TMP_DIR=""
LOCAL_STAGE_TARGET=""

cleanup_staging() {
  if [[ -n "${STAGING_TMP_DIR}" && -d "${STAGING_TMP_DIR}" ]]; then
    rm -rf "${STAGING_TMP_DIR}"
  fi
  if [[ -n "${LOCAL_STAGE_TARGET}" && ( -e "${LOCAL_STAGE_TARGET}" || -L "${LOCAL_STAGE_TARGET}" ) ]]; then
    rm -rf "${LOCAL_STAGE_TARGET}" 2>/dev/null || true
  fi
}
trap cleanup_staging EXIT

show_help() {
  cat << 'EOF'
Usage: ./scripts/enable-in-project.sh [TARGET_DIR] [OPTIONS]

Enable agy-matt as a canonical Workspace-Level Plugin in a target project.

Arguments:
  TARGET_DIR              Target project directory (default: current directory ".")

Options:
  --copy                  Install as a clean standalone physical directory (Default, ADR 0012)
  --from-local            Stage and install 11 canonical runtime assets from local checkout (opt-in)
  --submodule             Add as a Git submodule instead of a physical copy (Team mode)
  --verify                Verify plugin installation and initialization status in TARGET_DIR
  --repo <URL>            Repository URL for git submodule (default: https://github.com/satriyabajuhitam/agy-matt.git)
  --path <PATH>           Path to agy-matt source directory for copy mode
  -h, --help              Show this help message and exit

Examples:
  # Clean standalone distribution (Default, ADR 0012):
  ./scripts/enable-in-project.sh /path/to/my-project

  # Self-hosting local uncommitted bundle test (agy-matt authoring checkout):
  ./scripts/enable-in-project.sh . --from-local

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
      EXPLICIT_SUBMODULE=true
      shift
      ;;
    --dev|--symlink|-s)
      echo "Error: Symlink/dev mode ($1) has been retired." >&2
      echo "Use workspace-scoped standalone physical copy mode or self-update instead:" >&2
      echo "  ./scripts/enable-in-project.sh <target>             # Workspace-scoped physical copy" >&2
      echo "  .agents/plugins/agy-matt/scripts/agy-matt update    # Self-update existing bundle" >&2
      exit 1
      ;;
    --from-local)
      FROM_LOCAL=true
      shift
      ;;
    --copy)
      MODE="copy"
      EXPLICIT_COPY=true
      shift
      ;;
    --verify)
      VERIFY_ONLY=true
      shift
      ;;
    --repo)
      if [[ -z "${2:-}" || "${2:-}" == -* ]]; then
        echo "Error: --repo requires a URL argument." >&2
        exit 1
      fi
      REPO_URL="$2"
      shift 2
      ;;
    --path)
      if [[ -z "${2:-}" || "${2:-}" == -* ]]; then
        echo "Error: --path requires a directory path argument." >&2
        exit 1
      fi
      SOURCE_DIR="$2"
      shift 2
      ;;
    -*)
      echo "Error: Unknown option $1" >&2
      show_help >&2
      exit 1
      ;;
    *)
      if [[ -z "$TARGET_DIR" ]]; then
        TARGET_DIR="$1"
      else
        echo "Error: Unexpected positional argument $1" >&2
        show_help >&2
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

RESOLVED_DIR="$(cd "$TARGET_DIR" && pwd -P)"
RESOLVED_SOURCE="$(cd "$SOURCE_DIR" 2>/dev/null && pwd -P || echo "$SOURCE_DIR")"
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
    echo "Error: UNHEALTHY — Symbolic link detected at ${PLUGIN_TARGET} (pointing to ${link_target})." >&2
    echo "Symlink-based plugin activation is retired. Migrate to a standalone physical bundle:" >&2
    echo "  .agents/plugins/agy-matt/scripts/agy-matt update" >&2
    echo "  # or reinstall via:" >&2
    echo "  ./scripts/install.sh ${RESOLVED_DIR}" >&2
    exit 1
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

cleanup_legacy_declarations() {
  # 1. Clean up legacy skill symlinks in .agents/skills/ (prevents skill duplication)
  if [[ -d "${SKILLS_DIR}" ]]; then
    for f in "${SKILLS_DIR}"/*; do
      if [[ -L "$f" ]]; then
        local target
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

if not isinstance(data, dict):
    sys.exit(0)

entries = data.get("entries", [])
if not isinstance(entries, list):
    sys.exit(0)

new_entries = []
modified = False

for e in entries:
    if isinstance(e, dict):
        inc = e.get("include_only", [])
        if isinstance(inc, list) and "agy-matt" in inc:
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
}

prune_gitignore_entry() {
  local mode_label="$1"
  if [[ -f "${GITIGNORE_FILE}" ]] && grep -Fxq "${IGNORE_ENTRY}" "${GITIGNORE_FILE}" 2>/dev/null; then
    echo "Notice: Pruning ${IGNORE_ENTRY} from ${GITIGNORE_FILE} for ${mode_label}..."
    python3 -c '
import sys
path, entry = sys.argv[1], sys.argv[2]
with open(path, "r") as f:
    lines = f.readlines()
new_lines = []
for line in lines:
    if line.strip() == entry:
        if new_lines and new_lines[-1].lstrip().startswith("#") and "agy-matt" in new_lines[-1]:
            new_lines.pop()
        continue
    new_lines.append(line)
with open(path, "w") as f:
    f.writelines(new_lines)
' "${GITIGNORE_FILE}" "${IGNORE_ENTRY}"
  fi
}

stage_and_install_local_bundle() {
  # Strictly validate and stage the 11 canonical runtime assets per ADR 0012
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

  local asset=""
  local source_path=""
  for asset in "${RUNTIME_ASSETS[@]}"; do
    source_path="${RESOLVED_SOURCE}/${asset}"
    if [[ ! -e "${source_path}" ]]; then
      if [[ -L "${source_path}" ]]; then
        echo "Error: Runtime asset '${asset}' is a broken or cyclic symlink: ${source_path}" >&2
      else
        echo "Error: Required runtime asset '${asset}' not found in source directory: ${source_path}" >&2
      fi
      exit 1
    fi
    if [[ ! -r "${source_path}" || ( -d "${source_path}" && ! -x "${source_path}" ) ]]; then
      echo "Error: Required runtime asset '${asset}' is not readable: ${source_path}" >&2
      exit 1
    fi
  done

  if ! mkdir -p "${PLUGINS_DIR}" 2>/dev/null || [[ ! -w "${PLUGINS_DIR}" ]]; then
    echo "Error: Destination directory '${PLUGINS_DIR}' is not writable." >&2
    exit 1
  fi

  STAGING_TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/agy-matt-local-stage-XXXXXX")"
  local stage_bundle="${STAGING_TMP_DIR}/agy-matt"
  mkdir -p "${stage_bundle}"

  echo "Staging clean 11-asset runtime bundle externally..."
  for asset in "${RUNTIME_ASSETS[@]}"; do
    source_path="${RESOLVED_SOURCE}/${asset}"
    if ! cp -R "${source_path}" "${stage_bundle}/${asset}"; then
      echo "Error: Failed to stage runtime asset '${asset}' from ${source_path}" >&2
      exit 1
    fi
  done

  # Strictly ensure developer/authoring artifacts and bytecode caches are excluded
  rm -rf "${stage_bundle}/.git" "${stage_bundle}/evals" "${stage_bundle}/tests" "${stage_bundle}/docs" \
         "${stage_bundle}/PROJECT_STATE.md" "${stage_bundle}/ARCHITECTURE.md" "${stage_bundle}/.agents" \
         "${stage_bundle}/.scratch" "${stage_bundle}/CODING_STANDARDS.md" "${stage_bundle}/GLOSSARY.md"

  find "${stage_bundle}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "${stage_bundle}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true

  # Ensure executable permissions on runtime scripts and hooks
  if [[ -d "${stage_bundle}/scripts" ]]; then
    if ! chmod -R +x "${stage_bundle}/scripts"; then
      echo "Error: Failed to set executable permissions on ${stage_bundle}/scripts" >&2
      exit 1
    fi
  fi
  if [[ -d "${stage_bundle}/hooks" ]]; then
    if ! chmod -R +x "${stage_bundle}/hooks"; then
      echo "Error: Failed to set executable permissions on ${stage_bundle}/hooks" >&2
      exit 1
    fi
  fi

  # Stage onto target filesystem before mutating any destination files
  LOCAL_STAGE_TARGET="${PLUGINS_DIR}/.agy-matt.stage.$$"
  rm -rf "${LOCAL_STAGE_TARGET}" 2>/dev/null || true
  if ! cp -R "${stage_bundle}" "${LOCAL_STAGE_TARGET}"; then
    echo "Error: Failed to copy staged runtime bundle into ${PLUGINS_DIR}" >&2
    exit 1
  fi

  cleanup_legacy_declarations

  if [[ "${RESOLVED_SOURCE}" != "${RESOLVED_DIR}" ]]; then
    # Clean de-index if transitioning consumer from Git submodule mode
    if git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
      if git -C "$RESOLVED_DIR" submodule status .agents/plugins/agy-matt >/dev/null 2>&1 || grep -q "agy-matt" "${RESOLVED_DIR}/.gitmodules" 2>/dev/null; then
        echo "Notice: De-indexing existing submodule .agents/plugins/agy-matt for transition to clean copy..."
        git -C "$RESOLVED_DIR" submodule deinit -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
        git -C "$RESOLVED_DIR" rm -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
        rm -rf "${PLUGIN_TARGET}"
      fi
    fi

    # Auto-prune from .gitignore if transitioning from legacy symlink mode (ADR 0012 zero pollution)
    prune_gitignore_entry "clean copy mode"
  fi

  local backup_target=""
  if [[ -e "${PLUGIN_TARGET}" || -L "${PLUGIN_TARGET}" ]]; then
    if [[ -L "${PLUGIN_TARGET}" ]]; then
      echo "Notice: Replacing legacy symlink at ${PLUGIN_TARGET} with isolated physical bundle..."
    fi
    backup_target="${PLUGINS_DIR}/.agy-matt.bak.$$"
    rm -rf "${backup_target}" 2>/dev/null || true
    if ! mv "${PLUGIN_TARGET}" "${backup_target}"; then
      echo "Error: Failed to move existing target at ${PLUGIN_TARGET}" >&2
      exit 1
    fi
  fi

  if ! mv "${LOCAL_STAGE_TARGET}" "${PLUGIN_TARGET}"; then
    if [[ -n "${backup_target}" && ( -e "${backup_target}" || -L "${backup_target}" ) ]]; then
      rm -rf "${PLUGIN_TARGET}" 2>/dev/null || true
      mv "${backup_target}" "${PLUGIN_TARGET}" 2>/dev/null || true
    fi
    echo "Error: Failed to install runtime bundle into ${PLUGIN_TARGET}" >&2
    exit 1
  fi
  LOCAL_STAGE_TARGET=""

  if [[ -n "${backup_target}" ]]; then
    if [[ -L "${backup_target}" ]]; then
      rm -f "${backup_target}"
    elif [[ -e "${backup_target}" ]]; then
      rm -rf "${backup_target}"
    fi
  fi

  echo "Installed clean standalone physical bundle into ${PLUGIN_TARGET}"
}

if [[ "$EXPLICIT_COPY" == "true" && "$EXPLICIT_SUBMODULE" == "true" ]]; then
  echo "Error: --copy and --submodule cannot be combined." >&2
  exit 1
fi

if [[ "$FROM_LOCAL" == "true" && "$MODE" == "submodule" ]]; then
  echo "Error: --from-local cannot be combined with --submodule." >&2
  exit 1
fi

if [[ "${RESOLVED_SOURCE}" == "${RESOLVED_DIR}" && "$MODE" == "submodule" ]]; then
  echo "Error: Cannot configure agy-matt as a Git submodule inside the agy-matt authoring repository itself." >&2
  exit 1
fi

echo "=================================================================="
echo "Enabling agy-matt in: ${RESOLVED_DIR}"
echo "Activation Mode:     ${MODE}"
echo "=================================================================="

# 3. Apply Activation Strategy
if [[ ! -f "${RESOLVED_SOURCE}/plugin.json" ]]; then
  echo "Error: Source directory '${RESOLVED_SOURCE}' does not appear to be agy-matt (plugin.json missing)." >&2
  exit 1
fi

# Isolated Physical Self-Hosting in authoring repository
if [[ "${RESOLVED_SOURCE}" == "${RESOLVED_DIR}" ]]; then
  if [[ "$FROM_LOCAL" == "true" ]]; then
    echo "Notice: Target directory is agy-matt itself. Installing isolated local bundle (--from-local)..."
    stage_and_install_local_bundle
  else
    if [[ ! -f "${SCRIPT_DIR}/install.sh" ]]; then
      echo "Error: Installer script not found at ${SCRIPT_DIR}/install.sh" >&2
      exit 1
    fi
    echo "Notice: Target directory is agy-matt itself. Delegating to scripts/install.sh for isolated physical self-hosting..."
    bash "${SCRIPT_DIR}/install.sh" "${RESOLVED_DIR}"
  fi
elif [[ "$MODE" == "submodule" ]]; then
  # Team / Submodule Mode
  if ! git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Target directory '$RESOLVED_DIR' is not a Git repository. Cannot use --submodule." >&2
    exit 1
  fi

  mkdir -p "${PLUGINS_DIR}"
  cleanup_legacy_declarations

  # Auto-prune from .gitignore if transitioning from legacy symlink mode (ADR 0011)
  prune_gitignore_entry "submodule mode"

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

elif [[ "$MODE" == "copy" ]]; then
  # Clean Standalone Copy Mode (Default, ADR 0012)
  stage_and_install_local_bundle
else
  echo "Error: Unknown activation mode '$MODE'." >&2
  exit 1
fi

echo ""
echo "🎉 agy-matt successfully enabled in ${RESOLVED_DIR}!"
echo "Canonical Location: ${PLUGIN_TARGET}"
echo "Scope: Workspace-Level Plugin (Antigravity Canonical Discovery)"
