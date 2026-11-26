#!/usr/bin/env bash
# ==============================================================================
# install.sh: Zero-Dependency Remote Installer for agy-matt (ADR 0012)
# ==============================================================================
# Installs or updates the clean standalone agy-matt plugin bundle directly into
# target projects (.agents/plugins/agy-matt) via GitHub release tarball or branch
# archive fallback.
#
# Usage (One-liner remote execution):
#   curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- /path/to/project
#
# Standalone execution:
#   ./scripts/install.sh [TARGET_PROJECT_DIR] [OPTIONS]
# ==============================================================================

set -euo pipefail

DEFAULT_REPO="satriyabajuhitam/agy-matt"
DEFAULT_BRANCH="main"
DEFAULT_BASE_URL="https://github.com"

TARGET_DIR=""
SCAN_ROOT=""
UPDATE_GLOBAL=false
HAS_EXPLICIT_TARGET=false
REPO="${DEFAULT_REPO}"
BRANCH="${DEFAULT_BRANCH}"
BASE_URL="${DEFAULT_BASE_URL}"
RELEASE_URL_OVERRIDE="${AGY_MATT_RELEASE_URL:-}"
BRANCH_URL_OVERRIDE="${AGY_MATT_BRANCH_URL:-}"

show_help() {
  cat << 'EOF'
Usage: install.sh [TARGET_DIR] [OPTIONS]

Zero-dependency remote installer & updater for agy-matt (ADR 0012).
Installs or updates the clean standalone plugin bundle from GitHub into
.agents/plugins/agy-matt (and optionally ~/.gemini/config/plugins/agy-matt).

Arguments:
  TARGET_DIR              Target project directory (default: current directory .)

Options:
  -t, --target <DIR>      Target project directory
  -g, --global            Install or update global plugin (~/.gemini/config/plugins/agy-matt) from GitHub
  --update-projects <DIR> Scan workspace root <DIR> and update all projects with .agents/plugins/agy-matt from GitHub
  -r, --repo <OWNER/REPO> GitHub repository (default: satriyabajuhitam/agy-matt)
  -b, --branch <BRANCH>   GitHub branch for archive fallback (default: main)
  --release-url <URL>     Direct override URL for release tarball (agy-matt.tar.gz)
  --branch-url <URL>      Direct override URL for branch archive
  --base-url <URL>        Base GitHub URL (default: https://github.com)
  -h, --help              Show this help message and exit

Examples:
  # Install or update current project from GitHub
  curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash

  # Update global plugin and all workspace projects from GitHub
  curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- --global --update-projects /srv/agy-workspaces

  # Install into specific project directory
  ./scripts/install.sh /srv/workspaces/my-app
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -t|--target)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --target requires a directory argument." >&2
        exit 1
      fi
      TARGET_DIR="$2"
      HAS_EXPLICIT_TARGET=true
      shift 2
      ;;
    -g|--global)
      UPDATE_GLOBAL=true
      shift
      ;;
    --update-projects|--scan)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --update-projects requires a workspace root directory argument." >&2
        exit 1
      fi
      SCAN_ROOT="$2"
      shift 2
      ;;
    -r|--repo)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --repo requires an owner/repo argument." >&2
        exit 1
      fi
      REPO="$2"
      shift 2
      ;;
    -b|--branch)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --branch requires a branch name argument." >&2
        exit 1
      fi
      BRANCH="$2"
      shift 2
      ;;
    --release-url)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --release-url requires a URL argument." >&2
        exit 1
      fi
      RELEASE_URL_OVERRIDE="$2"
      shift 2
      ;;
    --branch-url)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --branch-url requires a URL argument." >&2
        exit 1
      fi
      BRANCH_URL_OVERRIDE="$2"
      shift 2
      ;;
    --base-url)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --base-url requires a URL argument." >&2
        exit 1
      fi
      BASE_URL="$2"
      shift 2
      ;;
    -h|--help)
      show_help
      exit 0
      ;;
    *)
      if [[ -z "$TARGET_DIR" ]]; then
        TARGET_DIR="$1"
        HAS_EXPLICIT_TARGET=true
      else
        echo "Error: Unexpected argument '$1'. Run with --help for usage." >&2
        exit 1
      fi
      shift
      ;;
  esac
done

INSTALL_SINGLE_PROJECT=true
if [[ "$HAS_EXPLICIT_TARGET" == "false" && ( "$UPDATE_GLOBAL" == "true" || -n "$SCAN_ROOT" ) ]]; then
  INSTALL_SINGLE_PROJECT=false
fi

if [[ "$INSTALL_SINGLE_PROJECT" == "true" ]]; then
  TARGET_DIR="${TARGET_DIR:-.}"

  # Normalize target directory if path already points to .agents/plugins/agy-matt
  if [[ "$TARGET_DIR" == *"/.agents/plugins/agy-matt" ]]; then
    TARGET_DIR="${TARGET_DIR%%/.agents/plugins/agy-matt}"
  elif [[ "$TARGET_DIR" == ".agents/plugins/agy-matt" ]]; then
    TARGET_DIR="."
  fi

  if [[ ! -d "$TARGET_DIR" ]]; then
    echo "Error: Target project directory '$TARGET_DIR' does not exist." >&2
    exit 1
  fi

  RESOLVED_TARGET="$(cd "$TARGET_DIR" && pwd)"
else
  RESOLVED_TARGET=""
fi

if [[ -n "$SCAN_ROOT" && ! -d "$SCAN_ROOT" ]]; then
  echo "Error: Scan root directory '$SCAN_ROOT' does not exist." >&2
  exit 1
fi

echo "============================================================"
echo "agy-matt Remote Plugin Installer & Updater (ADR 0012)"
if [[ -n "$RESOLVED_TARGET" ]]; then
  echo "Target Project:    ${RESOLVED_TARGET}"
  echo "Plugin Target:     ${RESOLVED_TARGET}/.agents/plugins/agy-matt"
fi
if [[ "$UPDATE_GLOBAL" == "true" ]]; then
  echo "Global Target:     ${HOME}/.gemini/config/plugins/agy-matt"
fi
if [[ -n "$SCAN_ROOT" ]]; then
  echo "Projects Scan:     $(cd "$SCAN_ROOT" && pwd)"
fi
echo "============================================================"

DOWNLOADER=""
if command -v curl >/dev/null 2>&1; then
  DOWNLOADER="curl"
elif command -v wget >/dev/null 2>&1; then
  DOWNLOADER="wget"
else
  echo "Error: Neither curl nor wget was found. A network download client is required." >&2
  exit 1
fi

if ! command -v tar >/dev/null 2>&1; then
  echo "Error: tar is required to extract the plugin archive." >&2
  exit 1
fi

TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/agy-matt-install-XXXXXX")
cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

# Download helper with strict bounded timeouts (connect-timeout 10, max-time 120)
fetch_url() {
  local url="$1"
  local output_file="$2"
  if [[ "$DOWNLOADER" == "curl" ]]; then
    curl -fsSL --connect-timeout 10 --max-time 120 "$url" -o "$output_file"
  else
    wget -q --timeout 120 "$url" -O "$output_file"
  fi
}

RELEASE_URL="${RELEASE_URL_OVERRIDE:-${BASE_URL}/${REPO}/releases/latest/download/agy-matt.tar.gz}"
BRANCH_URL="${BRANCH_URL_OVERRIDE:-${BASE_URL}/${REPO}/archive/refs/heads/${BRANCH}.tar.gz}"

DOWNLOAD_STRATEGY=""
ARCHIVE_FILE="${TMP_DIR}/bundle.tar.gz"
STAGING_DIR="${TMP_DIR}/staging"
mkdir -p "${STAGING_DIR}"

stage_runtime_assets_from_dir() {
  local unpacked_root="$1"
  if [[ -z "${unpacked_root}" || ! -f "${unpacked_root}/plugin.json" ]]; then
    echo "Error: Branch archive does not contain a valid agy-matt bundle (plugin.json missing)." >&2
    exit 1
  fi

  # Strictly extract only runtime assets (ADR 0012)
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
  for asset in "${RUNTIME_ASSETS[@]}"; do
    local source_path="${unpacked_root}/${asset}"
    if [[ ! -e "${source_path}" ]]; then
      if [[ -L "${source_path}" ]]; then
        echo "Error: Branch archive asset '${asset}' is a broken or cyclic symlink: ${source_path}" >&2
      else
        echo "Error: Required runtime asset '${asset}' not found in branch archive: ${source_path}" >&2
      fi
      exit 1
    fi
    if [[ ! -r "${source_path}" || ( -d "${source_path}" && ! -x "${source_path}" ) ]]; then
      echo "Error: Branch archive asset '${asset}' is not readable: ${source_path}" >&2
      exit 1
    fi
    if ! cp -R "${source_path}" "${STAGING_DIR}/${asset}"; then
      echo "Error: Failed to copy branch archive asset '${asset}' to staging" >&2
      exit 1
    fi
  done
}

# Strategy 1: Attempt official release tarball
echo "Attempting download: ${RELEASE_URL}"
if fetch_url "${RELEASE_URL}" "${ARCHIVE_FILE}" 2>/dev/null && [[ -s "${ARCHIVE_FILE}" ]]; then
  DOWNLOAD_STRATEGY="release"
  echo "✓ Successfully downloaded official release tarball."
  tar -xzf "${ARCHIVE_FILE}" -C "${STAGING_DIR}"
else
  # Strategy 2: Fall back to branch source archive
  echo "Release tarball unavailable; falling back to branch archive: ${BRANCH_URL}"
  BRANCH_ARCHIVE="${TMP_DIR}/branch.tar.gz"
  if fetch_url "${BRANCH_URL}" "${BRANCH_ARCHIVE}" 2>/dev/null && [[ -s "${BRANCH_ARCHIVE}" ]]; then
    DOWNLOAD_STRATEGY="branch"
    echo "✓ Successfully downloaded branch source archive."
    EXTRACT_TMP="${TMP_DIR}/branch_extract"
    mkdir -p "${EXTRACT_TMP}"
    tar -xzf "${BRANCH_ARCHIVE}" -C "${EXTRACT_TMP}"
    UNPACKED_ROOT=$(find "${EXTRACT_TMP}" -mindepth 1 -maxdepth 1 -type d | head -n 1)
    stage_runtime_assets_from_dir "${UNPACKED_ROOT}"
  elif [[ -z "${RELEASE_URL_OVERRIDE}" && -z "${BRANCH_URL_OVERRIDE}" ]]; then
    # Strategy 3: Authenticated GitHub CLI / Git fallback (for private GitHub repositories)
    EXTRACT_TMP="${TMP_DIR}/gh_extract"
    mkdir -p "${EXTRACT_TMP}"
    if command -v gh >/dev/null 2>&1 && gh api "repos/${REPO}/tarball/${BRANCH}" > "${BRANCH_ARCHIVE}" 2>/dev/null && [[ -s "${BRANCH_ARCHIVE}" ]]; then
      DOWNLOAD_STRATEGY="gh-api"
      echo "✓ Successfully downloaded branch archive via authenticated GitHub CLI."
      tar -xzf "${BRANCH_ARCHIVE}" -C "${EXTRACT_TMP}"
      UNPACKED_ROOT=$(find "${EXTRACT_TMP}" -mindepth 1 -maxdepth 1 -type d | head -n 1)
      stage_runtime_assets_from_dir "${UNPACKED_ROOT}"
    elif command -v git >/dev/null 2>&1 && git clone --depth 1 --branch "${BRANCH}" "${BASE_URL}/${REPO}.git" "${EXTRACT_TMP}/repo" >/dev/null 2>&1; then
      DOWNLOAD_STRATEGY="git-clone"
      echo "✓ Successfully cloned branch archive from GitHub."
      stage_runtime_assets_from_dir "${EXTRACT_TMP}/repo"
    else
      echo "Error: Failed to download agy-matt archive from GitHub (release, branch, gh-api, and git-clone all failed)." >&2
      exit 1
    fi
  else
    echo "Error: Failed to download agy-matt archive via both release tarball and branch fallback." >&2
    exit 1
  fi
fi

# Verify plugin manifest exists in staging
if [[ ! -f "${STAGING_DIR}/plugin.json" ]]; then
  echo "Error: Extracted archive does not contain plugin.json." >&2
  exit 1
fi

# Clean out developer artifacts and caches from staging
rm -rf "${STAGING_DIR}/.git" "${STAGING_DIR}/evals" "${STAGING_DIR}/tests" "${STAGING_DIR}/docs" \
       "${STAGING_DIR}/PROJECT_STATE.md" "${STAGING_DIR}/ARCHITECTURE.md" "${STAGING_DIR}/.agents" \
       "${STAGING_DIR}/.scratch" "${STAGING_DIR}/CODING_STANDARDS.md" "${STAGING_DIR}/GLOSSARY.md"
find "${STAGING_DIR}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "${STAGING_DIR}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true

# Ensure executable permissions on scripts and hooks
if [[ -d "${STAGING_DIR}/scripts" ]]; then
  if ! chmod -R +x "${STAGING_DIR}/scripts" 2>/dev/null; then
    echo "Error: Failed to set executable permissions on ${STAGING_DIR}/scripts" >&2
    exit 1
  fi
fi
if [[ -d "${STAGING_DIR}/hooks" ]]; then
  if ! chmod -R +x "${STAGING_DIR}/hooks" 2>/dev/null; then
    echo "Error: Failed to set executable permissions on ${STAGING_DIR}/hooks" >&2
    exit 1
  fi
fi

install_bundle_to_project() {
  local project_root="$1"
  local agents_dir="${project_root}/.agents"
  local plugins_dir="${agents_dir}/plugins"
  local plugin_target="${plugins_dir}/agy-matt"
  local skills_dir="${agents_dir}/skills"
  local config_file="${agents_dir}/plugins.json"

  # 1. Automatic cleanup of legacy symlink at .agents/plugins/agy-matt
  if [[ -L "${plugin_target}" ]]; then
    echo "Pruning legacy symlink at ${plugin_target}..."
    rm -f "${plugin_target}"
  fi

  # 2. Automatic cleanup of legacy skill symlinks in .agents/skills/
  if [[ -d "${skills_dir}" ]]; then
    for f in "${skills_dir}"/*; do
      if [[ -L "$f" ]]; then
        local target
        target="$(readlink "$f" || true)"
        if [[ "$target" == *"agy-matt/skills"* ]]; then
          echo "Pruning legacy skill symlink: $(basename "$f")"
          rm -f "$f"
        fi
      fi
    done
  fi

  # 3. Automatic cleanup of obsolete plugins.json declarations
  if [[ -f "${config_file}" ]]; then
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
' "${config_file}" 2>/dev/null || true
  fi

  # 4. Install physical runtime bundle into destination
  if ! mkdir -p "${plugins_dir}" 2>/dev/null || [[ ! -w "${plugins_dir}" ]]; then
    echo "Error: Target plugins directory '${plugins_dir}' is not writable." >&2
    exit 1
  fi

  if [[ -d "${plugin_target}" ]]; then
    if ! rm -rf "${plugin_target}"; then
      echo "Error: Failed to remove existing directory at ${plugin_target}" >&2
      exit 1
    fi
  fi

  if ! cp -R "${STAGING_DIR}" "${plugin_target}"; then
    echo "Error: Failed to copy runtime bundle to destination '${plugin_target}'" >&2
    exit 1
  fi

  echo "Updated project bundle: ${plugin_target}"
  check_consumer_script_drift "${project_root}"
}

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

link_global_cli() {
  local global_target="$1"
  local local_bin_dir="${HOME}/.local/bin"
  local cli_symlink="${local_bin_dir}/agy-matt"
  local cli_target="${global_target}/scripts/agy-matt"

  if mkdir -p "${local_bin_dir}" 2>/dev/null && [[ -d "${local_bin_dir}" && -w "${local_bin_dir}" ]] && ln -sfn "${cli_target}" "${cli_symlink}" 2>/dev/null; then
    echo "Linked global CLI: ${cli_symlink} -> ${cli_target}"
  else
    echo "Warning: Unable to create global CLI symlink at ${cli_symlink} (${local_bin_dir} is not writable)." >&2
    echo "Advisory: Add ${global_target}/scripts to your PATH (e.g. export PATH=\"${global_target}/scripts:\$PATH\") to run 'agy-matt' globally." >&2
  fi
  return 0
}

update_global_plugin() {
  local global_plugins_dir="${HOME}/.gemini/config/plugins"
  local global_target="${global_plugins_dir}/agy-matt"

  if [[ -L "${global_target}" ]]; then
    echo "Notice: Global plugin at ${global_target} is a symlink ($(readlink "${global_target}" || true)); skipping physical overwrite."
    link_global_cli "${global_target}"
    return 0
  fi

  if [[ -d "${global_target}/.git" && -z "${RELEASE_URL_OVERRIDE}" && -z "${BRANCH_URL_OVERRIDE}" ]]; then
    echo "Updating global GitHub clone at ${global_target}..."
    if git -C "${global_target}" pull --ff-only origin "${BRANCH}"; then
      echo "Updated global GitHub clone: ${global_target}"
      link_global_cli "${global_target}"
      return 0
    else
      echo "Error: Failed to fast-forward global GitHub clone at ${global_target}." >&2
      return 1
    fi
  fi

  if ! mkdir -p "${global_plugins_dir}" 2>/dev/null || [[ ! -w "${global_plugins_dir}" ]]; then
    echo "Error: Global plugins directory '${global_plugins_dir}' is not writable." >&2
    exit 1
  fi

  if [[ -d "${global_target}" ]]; then
    rm -rf "${global_target}"
  fi
  cp -R "${STAGING_DIR}" "${global_target}"
  echo "Updated global bundle: ${global_target}"
  link_global_cli "${global_target}"
}

update_scanned_projects() {
  local scan_dir
  scan_dir="$(cd "$1" && pwd)"
  local updated_count=0
  local skipped_count=0

  while IFS= read -r plugin_path; do
    [[ -z "$plugin_path" ]] && continue
    local proj_root
    proj_root="$(dirname "$(dirname "$(dirname "$plugin_path")")")"
    if [[ -L "$plugin_path" ]]; then
      echo "Skipped symlinked project plugin: ${plugin_path} -> $(readlink "$plugin_path" || true)"
      check_consumer_script_drift "$proj_root"
      skipped_count=$((skipped_count + 1))
    elif [[ -d "${plugin_path}/.git" || -f "${plugin_path}/.git" ]]; then
      echo "Updating Git submodule in ${proj_root} from GitHub..."
      if git -C "$proj_root" submodule update --remote --merge .agents/plugins/agy-matt; then
        check_consumer_script_drift "$proj_root"
        updated_count=$((updated_count + 1))
      else
        echo "Warning: Failed to update submodule in ${proj_root}" >&2
        skipped_count=$((skipped_count + 1))
      fi
    else
      install_bundle_to_project "$proj_root"
      updated_count=$((updated_count + 1))
    fi
  done < <(find "$scan_dir" -maxdepth 6 -name "agy-matt" -path "*/.agents/plugins/agy-matt" -not -path "*/.git/*" -not -path "*/node_modules/*" -not -path "*/.scratch/*" 2>/dev/null | sort)

  echo "Projects Scan Summary: ${updated_count} updated, ${skipped_count} skipped."
}

LAST_PLUGIN_TARGET=""

if [[ -n "$RESOLVED_TARGET" ]]; then
  install_bundle_to_project "$RESOLVED_TARGET"
  LAST_PLUGIN_TARGET="${RESOLVED_TARGET}/.agents/plugins/agy-matt"
fi

if [[ "$UPDATE_GLOBAL" == "true" ]]; then
  update_global_plugin
  if [[ -z "$LAST_PLUGIN_TARGET" && -d "${HOME}/.gemini/config/plugins/agy-matt" ]]; then
    LAST_PLUGIN_TARGET="${HOME}/.gemini/config/plugins/agy-matt"
  fi
fi

if [[ -n "$SCAN_ROOT" ]]; then
  update_scanned_projects "$SCAN_ROOT"
fi

if [[ -n "$LAST_PLUGIN_TARGET" && -d "$LAST_PLUGIN_TARGET" ]]; then
  SKILLS_COUNT=$(find "${LAST_PLUGIN_TARGET}/skills" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)
  AGENTS_COUNT=$(find "${LAST_PLUGIN_TARGET}/agents" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l)
  RULES_COUNT=$(find "${LAST_PLUGIN_TARGET}/rules" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l)
  SUMMARY_DEST="${LAST_PLUGIN_TARGET}"
  SUMMARY_ASSETS="${SKILLS_COUNT} Skills, ${AGENTS_COUNT} Subagents, ${RULES_COUNT} Rules"
else
  SUMMARY_DEST="${SCAN_ROOT:-global}"
  SUMMARY_ASSETS="Bundle synchronized from GitHub"
fi

echo "============================================================"
echo "Installation Complete!"
echo "Destination:   ${SUMMARY_DEST}"
echo "Strategy:      ${DOWNLOAD_STRATEGY}"
echo "Assets:        ${SUMMARY_ASSETS}"
echo "Status:        SUCCESS"
echo "============================================================"
