#!/usr/bin/env bash
# ==============================================================================
# enable-in-project.sh: Enable agy-matt as a Workspace-Level Plugin (ADR 0010, ADR 0012)
# ==============================================================================
# Conforms to Google Antigravity official specification:
# Places the plugin in .agents/plugins/agy-matt at the target project root.
# Supports Multi-Strategy Deployment:
#   1. Clean Standalone Copy (Default, ADR 0012): Physical directory copy with zero .gitignore pollution
#   2. Isolated Physical Self-Hosting: Delegates to scripts/install.sh (GitHub) by default,
#      or stages 9 runtime assets via mktemp -d with --from-local
#   3. Team Mode (--submodule): Version-controlled Git submodule for team repositories
# ==============================================================================

set -euo pipefail

_SELF_SOURCE="${BASH_SOURCE[0]}"
while [[ -L "${_SELF_SOURCE}" ]]; do
  _SELF_DIR="$(cd "$(dirname "${_SELF_SOURCE}")" && pwd -P)"
  _SELF_TARGET="$(readlink "${_SELF_SOURCE}")"
  if [[ "${_SELF_TARGET}" == /* ]]; then
    _SELF_SOURCE="${_SELF_TARGET}"
  else
    _SELF_SOURCE="${_SELF_DIR}/${_SELF_TARGET}"
  fi
done
SCRIPT_DIR="$(cd "$(dirname "${_SELF_SOURCE}")" && pwd -P)"
DEFAULT_SOURCE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd -P)"
DEFAULT_REPO_URL="https://github.com/satriyabajuhitam/agy-matt.git"

if [[ ! -f "${SCRIPT_DIR}/install.sh" ]]; then
  echo "Error: Shared installer library not found at ${SCRIPT_DIR}/install.sh" >&2
  exit 1
fi
AGY_MATT_LIB_ONLY=1 source "${SCRIPT_DIR}/install.sh"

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
  --from-local            Stage and install 9 canonical runtime assets from local checkout (opt-in)
  --submodule             Add as a Git submodule instead of a physical copy (Team mode)
  --verify                Verify plugin installation, native agy schema, and drift status in TARGET_DIR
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

resolve_agy_bin() {
  if command -v agy >/dev/null 2>&1; then
    command -v agy
    return 0
  fi
  if [[ -x "/home/agyuser/.local/bin/agy" ]]; then
    echo "/home/agyuser/.local/bin/agy"
    return 0
  fi
  return 1
}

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

      AGY_BIN="$(resolve_agy_bin || true)"
      if [[ -n "${AGY_BIN}" ]]; then
        set +e
        AGY_VAL_OUT="$("${AGY_BIN}" plugin validate --json "${PLUGIN_TARGET}" 2>&1)"
        AGY_VAL_EXIT=$?
        set -e
        if [[ "${AGY_VAL_EXIT}" -ne 0 ]]; then
          echo "Error: Native agy plugin validate --json failed for ${PLUGIN_TARGET} (exit ${AGY_VAL_EXIT}):" >&2
          echo "${AGY_VAL_OUT}" >&2
          exit 1
        fi
        echo "✓ Native validation: agy plugin validate --json passed."
      else
        echo "Note: agy CLI not found on PATH; skipping native agy plugin validate check."
      fi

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
  STAGING_TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/agy-matt-local-stage-XXXXXX")"
  local stage_bundle="${STAGING_TMP_DIR}/agy-matt"
  mkdir -p "${stage_bundle}"

  echo "Staging clean 9-asset runtime bundle externally..."
  stage_runtime_assets_from_dir "${RESOLVED_SOURCE}" "${stage_bundle}"

  if ! mkdir -p "${PLUGINS_DIR}" 2>/dev/null || [[ ! -w "${PLUGINS_DIR}" ]]; then
    echo "Error: Destination directory '${PLUGINS_DIR}' is not writable." >&2
    exit 1
  fi

  sanitize_staged_bundle "${stage_bundle}"

  # Stage onto target filesystem before mutating any destination files
  LOCAL_STAGE_TARGET="${PLUGINS_DIR}/.agy-matt.stage.$$"
  rm -rf "${LOCAL_STAGE_TARGET}" 2>/dev/null || true
  if ! cp -R "${stage_bundle}" "${LOCAL_STAGE_TARGET}"; then
    echo "Error: Failed to copy staged runtime bundle into ${PLUGINS_DIR}" >&2
    exit 1
  fi

  cleanup_legacy_plugin_declarations "${SKILLS_DIR}" "${CONFIG_FILE}" "${RESOLVED_SOURCE}" "${DEFAULT_SOURCE_DIR}"

  if [[ "${RESOLVED_SOURCE}" != "${RESOLVED_DIR}" ]]; then
    if git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
      if git -C "$RESOLVED_DIR" submodule status .agents/plugins/agy-matt >/dev/null 2>&1 || grep -q "agy-matt" "${RESOLVED_DIR}/.gitmodules" 2>/dev/null; then
        echo "Notice: De-indexing existing submodule .agents/plugins/agy-matt for transition to clean copy..."
        git -C "$RESOLVED_DIR" submodule deinit -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
        git -C "$RESOLVED_DIR" rm -f .agents/plugins/agy-matt >/dev/null 2>&1 || true
        rm -rf "${PLUGIN_TARGET}"
      fi
    fi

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

if [[ ! -f "${RESOLVED_SOURCE}/plugin.json" ]]; then
  echo "Error: Source directory '${RESOLVED_SOURCE}' does not appear to be agy-matt (plugin.json missing)." >&2
  exit 1
fi

if [[ "${RESOLVED_SOURCE}" == "${RESOLVED_DIR}" ]]; then
  if [[ "$FROM_LOCAL" == "true" ]]; then
    echo "Notice: Target directory is agy-matt itself. Installing isolated local bundle (--from-local)..."
    stage_and_install_local_bundle
  else
    echo "Notice: Target directory is agy-matt itself. Delegating to scripts/install.sh for isolated physical self-hosting..."
    AGY_MATT_LIB_ONLY=0 bash "${SCRIPT_DIR}/install.sh" "${RESOLVED_DIR}"
  fi
elif [[ "$MODE" == "submodule" ]]; then
  if ! git -C "$RESOLVED_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Target directory '$RESOLVED_DIR' is not a Git repository. Cannot use --submodule." >&2
    exit 1
  fi

  mkdir -p "${PLUGINS_DIR}"
  cleanup_legacy_plugin_declarations "${SKILLS_DIR}" "${CONFIG_FILE}" "${RESOLVED_SOURCE}" "${DEFAULT_SOURCE_DIR}"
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
  stage_and_install_local_bundle
else
  echo "Error: Unknown activation mode '$MODE'." >&2
  exit 1
fi

echo ""
echo "🎉 agy-matt successfully enabled in ${RESOLVED_DIR}!"
echo "Canonical Location: ${PLUGIN_TARGET}"
echo "Scope: Workspace-Level Plugin (Antigravity Canonical Discovery)"
