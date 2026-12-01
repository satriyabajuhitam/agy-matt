#!/usr/bin/env bash
# ==============================================================================
# .agents/plugins/agy-matt/scripts/setup-worktree-env.sh
# Automated Worktree Environment Provisioner Utility
#
# Sets up ephemeral Git worktrees for subagents:
# 1. Copies .env.test (or fallback .env.example / .env) into worktree as .env
# 2. Symlinks node_modules / .venv from parent repository into worktree root if present
# 3. Injects isolated database identifiers (TEST_DB_NAME, DATABASE_URL, PGLITE_DATA_DIR)
#    to prevent multi-agent lock contention and redundant gigabyte package downloads.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

WORKTREE_DIR=""
PARENT_DIR=""
TICKET_ID=""
SOURCE_ENV_FILE=""
VERBOSE=false

usage() {
  cat << 'EOF'
Usage: .agents/plugins/agy-matt/scripts/setup-worktree-env.sh --worktree-dir <path> [OPTIONS]

Options:
  -w, --worktree-dir <path>   Path to the ephemeral Git worktree root (required)
  -p, --parent-dir <path>     Path to the parent repository root (default: auto-detected)
  -t, --ticket-id <id>        Ticket identifier (default: parsed from worktree dir name)
  -e, --env-file <path>       Explicit path to source environment file (default: .env.test)
  -v, --verbose               Enable verbose logging ([VERBOSE])
  -h, --help                  Display this usage information and exit

Description:
  Provisions an ephemeral subagent worktree with uncommitted runtime assets:
  - Replicates test environment configuration into <worktree-dir>/.env
  - Symlinks parent node_modules into the worktree if available
  - Injects ticket-isolated database identifiers without mutating parent workspace
EOF
}

log_verbose() {
  if [[ "${VERBOSE}" == true ]]; then
    echo "[VERBOSE] $1"
  fi
}

log_info() {
  echo "$1"
}

log_error() {
  echo "Error: $1" >&2
}

# Parse command line options
while [[ $# -gt 0 ]]; do
  case "$1" in
    -w|--worktree-dir)
      if [[ -z "${2:-}" || "${2:-}" == -* ]]; then
        log_error "--worktree-dir requires a valid path argument"
        exit 1
      fi
      WORKTREE_DIR="$2"
      shift 2
      ;;
    -p|--parent-dir)
      if [[ -z "${2:-}" || "${2:-}" == -* ]]; then
        log_error "--parent-dir requires a valid path argument"
        exit 1
      fi
      PARENT_DIR="$2"
      shift 2
      ;;
    -t|--ticket-id)
      if [[ -z "${2:-}" || "${2:-}" == -* ]]; then
        log_error "--ticket-id requires an identifier argument"
        exit 1
      fi
      TICKET_ID="$2"
      shift 2
      ;;
    -e|--env-file)
      if [[ -z "${2:-}" || "${2:-}" == -* ]]; then
        log_error "--env-file requires a file path argument"
        exit 1
      fi
      SOURCE_ENV_FILE="$2"
      shift 2
      ;;
    -v|--verbose)
      VERBOSE=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      log_error "Unknown argument: $1"
      usage
      exit 1
      ;;
  esac
done

# Validate required --worktree-dir
if [[ -z "${WORKTREE_DIR}" ]]; then
  log_error "--worktree-dir is required"
  usage
  exit 1
fi

if [[ ! -d "${WORKTREE_DIR}" ]]; then
  log_error "Worktree directory does not exist: ${WORKTREE_DIR}"
  exit 1
fi

WORKTREE_DIR="$(cd "${WORKTREE_DIR}" && pwd)"
log_verbose "Target worktree directory: ${WORKTREE_DIR}"

# Determine parent repository directory
if [[ -z "${PARENT_DIR}" ]]; then
  if git -C "${WORKTREE_DIR}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    COMMON_GIT_DIR=$(git -C "${WORKTREE_DIR}" rev-parse --git-common-dir 2>/dev/null || true)
    if [[ -n "${COMMON_GIT_DIR}" && -d "${COMMON_GIT_DIR}" ]]; then
      PARENT_DIR="$(cd "${COMMON_GIT_DIR}/.." && pwd)"
    else
      PARENT_DIR="$(git -C "${WORKTREE_DIR}" rev-parse --show-toplevel 2>/dev/null || pwd)"
    fi
  else
    PARENT_DIR="$(pwd)"
  fi
else
  if [[ ! -d "${PARENT_DIR}" ]]; then
    log_error "Parent directory does not exist: ${PARENT_DIR}"
    exit 1
  fi
  PARENT_DIR="$(cd "${PARENT_DIR}" && pwd)"
fi
log_verbose "Parent repository directory: ${PARENT_DIR}"

# Determine and sanitize ticket ID
if [[ -z "${TICKET_ID}" ]]; then
  WT_BASENAME="$(basename "${WORKTREE_DIR}")"
  if [[ "${WT_BASENAME}" =~ ^(ticket|worktree-ticket|subagent|wt)[-_](.+)$ ]]; then
    TICKET_ID="${BASH_REMATCH[2]}"
  else
    TICKET_ID="${WT_BASENAME}"
  fi
fi

# Sanitize ticket ID for database name safety (alphanumeric and underscores)
CLEAN_TICKET_ID=$(echo "${TICKET_ID}" | sed -E 's/[^a-zA-Z0-9_]+/_/g' | sed -E 's/^_|_$//g')
if [[ -z "${CLEAN_TICKET_ID}" ]]; then
  CLEAN_TICKET_ID="isolated_$(date +%s)"
fi
log_verbose "Sanitized ticket identifier: ${CLEAN_TICKET_ID}"

# Resolve source environment file
RESOLVED_SOURCE_ENV=""
if [[ -n "${SOURCE_ENV_FILE}" ]]; then
  if [[ -f "${SOURCE_ENV_FILE}" ]]; then
    RESOLVED_SOURCE_ENV="${SOURCE_ENV_FILE}"
  elif [[ -f "${PARENT_DIR}/${SOURCE_ENV_FILE}" ]]; then
    RESOLVED_SOURCE_ENV="${PARENT_DIR}/${SOURCE_ENV_FILE}"
  else
    log_error "Specified --env-file not found: ${SOURCE_ENV_FILE}"
    exit 1
  fi
else
  # Probe default candidates in parent directory
  for candidate in ".env.test" ".env.test.local" ".env.example" ".env.local" ".env"; do
    if [[ -f "${PARENT_DIR}/${candidate}" ]]; then
      RESOLVED_SOURCE_ENV="${PARENT_DIR}/${candidate}"
      break
    fi
  done
fi

TARGET_ENV="${WORKTREE_DIR}/.env"
ISOLATED_DB_NAME="test_wt_${CLEAN_TICKET_ID}"
PGLITE_DIR="./.pglite_wt_${CLEAN_TICKET_ID}"

log_verbose "Source env template: ${RESOLVED_SOURCE_ENV:-<none>}"
log_verbose "Target env file: ${TARGET_ENV}"
log_verbose "Isolated database name: ${ISOLATED_DB_NAME}"
log_verbose "PGlite data dir: ${PGLITE_DIR}"

# Copy source env or initialize new
TEMP_ENV="${TARGET_ENV}.tmp.$$"
rm -f "${TEMP_ENV}"

HAS_DB_URL=false
HAS_TEST_DB_NAME=false
HAS_PGLITE=false

if [[ -n "${RESOLVED_SOURCE_ENV}" && -f "${RESOLVED_SOURCE_ENV}" ]]; then
  log_verbose "Copying base environment from ${RESOLVED_SOURCE_ENV}"
  while IFS= read -r line || [[ -n "${line}" ]]; do
    if [[ "${line}" =~ ^[[:space:]]*DATABASE_URL=(.*)$ ]]; then
      HAS_DB_URL=true
      RAW_URL="${BASH_REMATCH[1]}"
      # Strip outer quotes if present
      RAW_URL="${RAW_URL%\"}"
      RAW_URL="${RAW_URL#\"}"
      RAW_URL="${RAW_URL%\'}"
      RAW_URL="${RAW_URL#\'}"

      if [[ "${RAW_URL}" =~ ^(postgres(ql)?://[^/]+/)([^?#]*)(.*)$ ]]; then
        PREFIX="${BASH_REMATCH[1]}"
        SUFFIX="${BASH_REMATCH[4]}"
        echo "DATABASE_URL=\"${PREFIX}${ISOLATED_DB_NAME}${SUFFIX}\"" >> "${TEMP_ENV}"
      elif [[ "${RAW_URL}" =~ ^(file:|sqlite:).*$ ]]; then
        echo "DATABASE_URL=\"file:./${ISOLATED_DB_NAME}.db\"" >> "${TEMP_ENV}"
      else
        echo "DATABASE_URL=\"${RAW_URL}_${ISOLATED_DB_NAME}\"" >> "${TEMP_ENV}"
      fi
    elif [[ "${line}" =~ ^[[:space:]]*TEST_DB_NAME=.*$ ]]; then
      HAS_TEST_DB_NAME=true
      echo "TEST_DB_NAME=\"${ISOLATED_DB_NAME}\"" >> "${TEMP_ENV}"
    elif [[ "${line}" =~ ^[[:space:]]*PGLITE_DATA_DIR=.*$ ]]; then
      HAS_PGLITE=true
      echo "PGLITE_DATA_DIR=\"${PGLITE_DIR}\"" >> "${TEMP_ENV}"
    else
      echo "${line}" >> "${TEMP_ENV}"
    fi
  done < "${RESOLVED_SOURCE_ENV}"
else
  log_verbose "No source env template found; generating baseline environment"
  cat << EOF > "${TEMP_ENV}"
# Generated by agy-matt setup-worktree-env.sh
APP_ENV=test
EOF
fi

# Ensure database isolation parameters are appended if not already present
if [[ "${HAS_DB_URL}" == false ]]; then
  echo "DATABASE_URL=\"file:./${ISOLATED_DB_NAME}.db\"" >> "${TEMP_ENV}"
fi
if [[ "${HAS_TEST_DB_NAME}" == false ]]; then
  echo "TEST_DB_NAME=\"${ISOLATED_DB_NAME}\"" >> "${TEMP_ENV}"
fi
if [[ "${HAS_PGLITE}" == false ]]; then
  echo "PGLITE_DATA_DIR=\"${PGLITE_DIR}\"" >> "${TEMP_ENV}"
fi

mv "${TEMP_ENV}" "${TARGET_ENV}"
log_info "✓ Configured worktree environment: ${TARGET_ENV} (DB: ${ISOLATED_DB_NAME})"

# Symlink node_modules from parent repository if available
PARENT_MODULES="${PARENT_DIR}/node_modules"
WT_MODULES="${WORKTREE_DIR}/node_modules"

if [[ -d "${PARENT_MODULES}" ]]; then
  if [[ -e "${WT_MODULES}" || -L "${WT_MODULES}" ]]; then
    log_verbose "Worktree node_modules already exists at ${WT_MODULES}; skipping symlink"
  else
    ln -s "${PARENT_MODULES}" "${WT_MODULES}"
    log_info "✓ Symlinked node_modules: ${PARENT_MODULES} -> ${WT_MODULES}"
  fi
else
  log_verbose "Parent repository has no node_modules directory at ${PARENT_MODULES}; skipping symlink"
fi

# Symlink Python .venv from parent repository if available
PARENT_VENV="${PARENT_DIR}/.venv"
WT_VENV="${WORKTREE_DIR}/.venv"

if [[ -d "${PARENT_VENV}" ]]; then
  if [[ -e "${WT_VENV}" || -L "${WT_VENV}" ]]; then
    log_verbose "Worktree .venv already exists at ${WT_VENV}; skipping symlink"
  else
    ln -s "${PARENT_VENV}" "${WT_VENV}"
    log_info "✓ Symlinked .venv: ${PARENT_VENV} -> ${WT_VENV}"
  fi
fi

exit 0
