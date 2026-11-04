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
REPO="${DEFAULT_REPO}"
BRANCH="${DEFAULT_BRANCH}"
BASE_URL="${DEFAULT_BASE_URL}"
RELEASE_URL_OVERRIDE="${AGY_MATT_RELEASE_URL:-}"
BRANCH_URL_OVERRIDE="${AGY_MATT_BRANCH_URL:-}"

show_help() {
  cat << 'EOF'
Usage: install.sh [TARGET_DIR] [OPTIONS]

Zero-dependency remote installer for agy-matt (ADR 0012).
Installs or updates the clean standalone plugin bundle into .agents/plugins/agy-matt.

Arguments:
  TARGET_DIR              Target project directory (default: current directory .)

Options:
  -t, --target <DIR>      Target project directory
  -r, --repo <OWNER/REPO> GitHub repository (default: satriyabajuhitam/agy-matt)
  -b, --branch <BRANCH>   GitHub branch for archive fallback (default: main)
  --release-url <URL>     Direct override URL for release tarball (agy-matt.tar.gz)
  --branch-url <URL>      Direct override URL for branch archive
  --base-url <URL>        Base GitHub URL (default: https://github.com)
  -h, --help              Show this help message and exit

Examples:
  # Install into current project
  curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash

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
      else
        echo "Error: Unexpected argument '$1'. Run with --help for usage." >&2
        exit 1
      fi
      shift
      ;;
  esac
done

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
AGENTS_DIR="${RESOLVED_TARGET}/.agents"
PLUGINS_DIR="${AGENTS_DIR}/plugins"
PLUGIN_TARGET="${PLUGINS_DIR}/agy-matt"
SKILLS_DIR="${AGENTS_DIR}/skills"
CONFIG_FILE="${AGENTS_DIR}/plugins.json"

echo "============================================================"
echo "agy-matt Remote Plugin Installer (ADR 0012)"
echo "Target Project:    ${RESOLVED_TARGET}"
echo "Plugin Target:     ${PLUGIN_TARGET}"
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
  if fetch_url "${BRANCH_URL}" "${BRANCH_ARCHIVE}" && [[ -s "${BRANCH_ARCHIVE}" ]]; then
    DOWNLOAD_STRATEGY="branch"
    echo "✓ Successfully downloaded branch source archive."
    EXTRACT_TMP="${TMP_DIR}/branch_extract"
    mkdir -p "${EXTRACT_TMP}"
    tar -xzf "${BRANCH_ARCHIVE}" -C "${EXTRACT_TMP}"

    # Locate unpacked archive root (e.g. agy-matt-main)
    UNPACKED_ROOT=$(find "${EXTRACT_TMP}" -mindepth 1 -maxdepth 1 -type d | head -n 1)
    if [[ -z "${UNPACKED_ROOT}" || ! -f "${UNPACKED_ROOT}/plugin.json" ]]; then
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
      SOURCE_PATH="${UNPACKED_ROOT}/${asset}"
      if [[ ! -e "${SOURCE_PATH}" ]]; then
        if [[ -L "${SOURCE_PATH}" ]]; then
          echo "Error: Branch archive asset '${asset}' is a broken or cyclic symlink: ${SOURCE_PATH}" >&2
        else
          echo "Error: Required runtime asset '${asset}' not found in branch archive: ${SOURCE_PATH}" >&2
        fi
        exit 1
      fi
      if [[ ! -r "${SOURCE_PATH}" || ( -d "${SOURCE_PATH}" && ! -x "${SOURCE_PATH}" ) ]]; then
        echo "Error: Branch archive asset '${asset}' is not readable: ${SOURCE_PATH}" >&2
        exit 1
      fi
      if ! cp -R "${SOURCE_PATH}" "${STAGING_DIR}/${asset}"; then
        echo "Error: Failed to copy branch archive asset '${asset}' to staging" >&2
        exit 1
      fi
    done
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
find "${STAGING_DIR}" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "${STAGING_DIR}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true
rm -rf "${STAGING_DIR}/scripts/internal/__pycache__" 2>/dev/null || true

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

# 1. Automatic cleanup of legacy symlink at .agents/plugins/agy-matt
if [[ -L "${PLUGIN_TARGET}" ]]; then
  echo "Pruning legacy symlink at ${PLUGIN_TARGET}..."
  rm -f "${PLUGIN_TARGET}"
fi

# 2. Automatic cleanup of legacy skill symlinks in .agents/skills/
if [[ -d "${SKILLS_DIR}" ]]; then
  for f in "${SKILLS_DIR}"/*; do
    if [[ -L "$f" ]]; then
      target="$(readlink "$f" || true)"
      if [[ "$target" == *"agy-matt/skills"* ]]; then
        echo "Pruning legacy skill symlink: $(basename "$f")"
        rm -f "$f"
      fi
    fi
  done
fi

# 3. Automatic cleanup of obsolete plugins.json declarations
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
' "${CONFIG_FILE}" 2>/dev/null || true
fi

# 4. Install physical runtime bundle into destination
if ! mkdir -p "${PLUGINS_DIR}" 2>/dev/null || [[ ! -w "${PLUGINS_DIR}" ]]; then
  echo "Error: Target plugins directory '${PLUGINS_DIR}' is not writable." >&2
  exit 1
fi

if [[ -d "${PLUGIN_TARGET}" ]]; then
  if ! rm -rf "${PLUGIN_TARGET}"; then
    echo "Error: Failed to remove existing directory at ${PLUGIN_TARGET}" >&2
    exit 1
  fi
fi

if ! cp -R "${STAGING_DIR}" "${PLUGIN_TARGET}"; then
  echo "Error: Failed to copy runtime bundle to destination '${PLUGIN_TARGET}'" >&2
  exit 1
fi

SKILLS_COUNT=$(find "${PLUGIN_TARGET}/skills" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)
AGENTS_COUNT=$(find "${PLUGIN_TARGET}/agents" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l)
RULES_COUNT=$(find "${PLUGIN_TARGET}/rules" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l)

echo "============================================================"
echo "Installation Complete!"
echo "Destination:   ${PLUGIN_TARGET}"
echo "Strategy:      ${DOWNLOAD_STRATEGY}"
echo "Assets:        ${SKILLS_COUNT} Skills, ${AGENTS_COUNT} Subagents, ${RULES_COUNT} Rules"
echo "Status:        SUCCESS"
echo "============================================================"
