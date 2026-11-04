#!/usr/bin/env bash
# ==============================================================================
# package-bundle.sh: Author Release Package Builder for agy-matt (ADR 0012)
# ==============================================================================
# Creates a clean, lightweight runtime archive dist/agy-matt.tar.gz and SHA256
# checksum for GitHub releases, strictly filtering out test suites, evals, docs,
# and developer metadata.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

OUTPUT_DIR="${REPO_ROOT}/dist"

show_help() {
  cat << 'EOF'
Usage: ./scripts/package-bundle.sh [OPTIONS]

Build a clean standalone runtime distribution tarball for agy-matt (ADR 0012).

Options:
  -o, --output-dir <DIR>  Output directory for tarball and checksum (default: ./dist)
  -h, --help              Show this help message and exit

Artifacts Generated:
  <OUTPUT_DIR>/agy-matt.tar.gz
  <OUTPUT_DIR>/agy-matt.tar.gz.sha256

Included Runtime Assets:
  - plugin.json, hooks.json, icon.png, README.md
  - skills/ (25 standalone Matt Pocock engineering skills)
  - agents/ (8 dedicated subagent definitions)
  - rules/ (7 engineering standards rules: AGENTS.md, etc.)
  - scripts/ (Runtime executables: adaptive-gate.sh, enable-in-project.sh, etc.)
  - hooks/ (Runtime lifecycle hooks)
  - templates/ (Domain templates and starter constraints)
  - schemas/ (Workflow DAG schema & specification validation schemas)

Excluded Development Assets:
  - .git/, evals/, tests/, docs/, PROJECT_STATE.md, ARCHITECTURE.md,
    CODING_STANDARDS.md, GLOSSARY.md, .agents/, .scratch/, temporary caches
    (__pycache__, *.pyc, .DS_Store, Thumbs.db, *.swp).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -o|--output-dir)
      if [[ -z "${2:-}" ]]; then
        echo "Error: --output-dir requires a directory path." >&2
        exit 1
      fi
      OUTPUT_DIR="$2"
      shift 2
      ;;
    -h|--help)
      show_help
      exit 0
      ;;
    *)
      echo "Error: Unknown argument '$1'. Run with --help for usage." >&2
      exit 1
      ;;
  esac
done

if ! mkdir -p "${OUTPUT_DIR}" 2>/dev/null || [[ ! -w "${OUTPUT_DIR}" ]]; then
  echo "Error: Output directory '${OUTPUT_DIR}' is not writable." >&2
  exit 1
fi

STAGING_DIR=$(mktemp -d "${TMPDIR:-/tmp}/agy-matt-pkg-XXXXXX")
cleanup() {
  rm -rf "${STAGING_DIR}"
}
trap cleanup EXIT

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

# Copy strictly runtime assets into staging directory
for asset in "${RUNTIME_ASSETS[@]}"; do
  SOURCE_PATH="${REPO_ROOT}/${asset}"
  if [[ ! -e "${SOURCE_PATH}" ]]; then
    if [[ -L "${SOURCE_PATH}" ]]; then
      echo "Error: Runtime asset '${asset}' is a broken or cyclic symlink at ${SOURCE_PATH}" >&2
    else
      echo "Error: Required runtime asset '${asset}' not found at ${SOURCE_PATH}" >&2
    fi
    exit 1
  fi
  if [[ ! -r "${SOURCE_PATH}" || ( -d "${SOURCE_PATH}" && ! -x "${SOURCE_PATH}" ) ]]; then
    echo "Error: Required runtime asset '${asset}' is not readable at ${SOURCE_PATH}" >&2
    exit 1
  fi
  if ! cp -R "${SOURCE_PATH}" "${STAGING_DIR}/${asset}"; then
    echo "Error: Failed to copy runtime asset '${asset}' to staging" >&2
    exit 1
  fi
done

# Clean out developer artifacts and temporary build files from staging
find "${STAGING_DIR}" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "${STAGING_DIR}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true
rm -rf "${STAGING_DIR}/scripts/internal/__pycache__" 2>/dev/null || true

# Ensure executable permissions on runtime scripts and hooks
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

TAR_NAME="agy-matt.tar.gz"
SHA_NAME="agy-matt.tar.gz.sha256"
TAR_FILE="${OUTPUT_DIR}/${TAR_NAME}"
SHA_FILE="${OUTPUT_DIR}/${SHA_NAME}"

if ! tar -czf "${TAR_FILE}" -C "${STAGING_DIR}" "${RUNTIME_ASSETS[@]}"; then
  echo "Error: Failed to create package archive at ${TAR_FILE}" >&2
  exit 1
fi

# GNU sha256sum -> macOS shasum -> Python fallback ensures cross-platform integrity verification
if command -v sha256sum >/dev/null 2>&1; then
  (cd "${OUTPUT_DIR}" && sha256sum "${TAR_NAME}" > "${SHA_NAME}")
elif command -v shasum >/dev/null 2>&1; then
  (cd "${OUTPUT_DIR}" && shasum -a 256 "${TAR_NAME}" > "${SHA_NAME}")
else
  python3 -c '
import hashlib, sys, os
target = sys.argv[1]
with open(target, "rb") as f:
    digest = hashlib.sha256(f.read()).hexdigest()
print(f"{digest}  {os.path.basename(target)}")
' "${TAR_FILE}" > "${SHA_FILE}"
fi

ARCHIVE_SIZE=$(du -h "${TAR_FILE}" | awk '{print $1}')
FILE_COUNT=$(tar -tzf "${TAR_FILE}" | grep -v '/$' | wc -l)
CHECKSUM=$(awk '{print $1}' "${SHA_FILE}")

echo "============================================================"
echo "agy-matt Release Package Bundle Builder (ADR 0012)"
echo "============================================================"
echo "Archive:       ${TAR_FILE}"
echo "Size:          ${ARCHIVE_SIZE}"
echo "Files:         ${FILE_COUNT}"
echo "Checksum:      ${CHECKSUM}"
echo "Checksum File: ${SHA_FILE}"
echo "Status:        SUCCESS (Ready for GitHub Release)"
echo "============================================================"
