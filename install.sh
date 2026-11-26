#!/usr/bin/env bash
# ==============================================================================
# agy-matt Installer: Matt Pocock Engineering Suite for Google Antigravity
# ==============================================================================

set -euo pipefail

# ANSI Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m' # No Color

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_NAME="agy-matt"
MODE="symlink"
SCOPE="global"
PROJECT_PATH=""

print_header() {
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
  echo -e "${BLUE}${BOLD}     agy-matt: Matt Pocock Engineering Plugin for Antigravity    ${NC}"
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
}

usage() {
  echo "Usage: ./install.sh [options]"
  echo ""
  echo "Options:"
  echo "  --global              Install globally to ~/.gemini/config/plugins/ (Default)"
  echo "  --project <dir>       Install to a specific project directory (.agents/plugins/)"
  echo "  --symlink, -s         Link source directory (Default - updates automatically on git pull)"
  echo "  --copy, -c            Copy entire plugin directory physically"
  echo "  --help, -h            Show this help message"
  echo ""
  echo "Examples:"
  echo "  ./install.sh                    # Global install via symlink (recommended)"
  echo "  ./install.sh --copy             # Global install by copying files"
  echo "  ./install.sh --project ./my-app # Install into ./my-app/.agents/plugins/agy-matt"
  exit 0
}

# Parse Arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    --global)
      SCOPE="global"
      shift
      ;;
    --project)
      SCOPE="project"
      PROJECT_PATH="${2:-}"
      if [[ -z "$PROJECT_PATH" ]]; then
        echo -e "${RED}Error: --project requires a directory path.${NC}"
        exit 1
      fi
      shift 2
      ;;
    --symlink|-s)
      MODE="symlink"
      shift
      ;;
    --copy|-c)
      MODE="copy"
      shift
      ;;
    --help|-h)
      usage
      ;;
    *)
      echo -e "${RED}Unknown option: $1${NC}"
      usage
      ;;
  esac
done

print_header

# Determine Target Directory
if [[ "$SCOPE" == "global" ]]; then
  TARGET_PARENT="${HOME}/.gemini/config/plugins"
else
  # Resolve target project absolute path
  RESOLVED_PROJECT="$(cd "$PROJECT_PATH" 2>/dev/null && pwd || echo "$PROJECT_PATH")"
  TARGET_PARENT="${RESOLVED_PROJECT}/.agents/plugins"
fi

TARGET_DIR="${TARGET_PARENT}/${PLUGIN_NAME}"

echo -e "${BLUE}▶ Scope:${NC}  ${BOLD}${SCOPE}${NC}"
echo -e "${BLUE}▶ Mode:${NC}   ${BOLD}${MODE}${NC}"
echo -e "${BLUE}▶ Source:${NC} ${SOURCE_DIR}"
echo -e "${BLUE}▶ Target:${NC} ${TARGET_DIR}"
echo ""

# Verify Source Contents
if [[ ! -f "${SOURCE_DIR}/plugin.json" ]]; then
  echo -e "${RED}Error: plugin.json not found in source directory: ${SOURCE_DIR}${NC}"
  exit 1
fi

if ! mkdir -p "${TARGET_PARENT}" 2>/dev/null || [[ ! -w "${TARGET_PARENT}" ]]; then
  echo -e "${RED}Error: Target directory '${TARGET_PARENT}' is not writable.${NC}" >&2
  exit 1
fi

# Handle existing installation
if [[ -e "${TARGET_DIR}" || -L "${TARGET_DIR}" ]]; then
  echo -e "${YELLOW}Existing installation detected at ${TARGET_DIR}.${NC}"
  echo -e "Replacing with fresh ${MODE}..."
  if ! rm -rf "${TARGET_DIR}"; then
    echo -e "${RED}Error: Failed to remove existing installation at ${TARGET_DIR}.${NC}" >&2
    exit 1
  fi
fi

# Perform Installation
if [[ "$MODE" == "symlink" ]]; then
  if ! ln -s "${SOURCE_DIR}" "${TARGET_DIR}"; then
    echo -e "${RED}Error: Failed to symlink ${SOURCE_DIR} to ${TARGET_DIR}.${NC}" >&2
    exit 1
  fi
  echo -e "${GREEN}✔ Successfully symlinked ${PLUGIN_NAME} to ${TARGET_DIR}${NC}"
else
  if ! mkdir -p "${TARGET_DIR}" 2>/dev/null || [[ ! -w "${TARGET_DIR}" ]]; then
    echo -e "${RED}Error: Destination directory '${TARGET_DIR}' is not writable.${NC}" >&2
    exit 1
  fi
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
    SOURCE_PATH="${SOURCE_DIR}/${asset}"
    if [[ ! -e "${SOURCE_PATH}" ]]; then
      if [[ -L "${SOURCE_PATH}" ]]; then
        echo -e "${RED}Error: Runtime asset '${asset}' is a broken or cyclic symlink: ${SOURCE_PATH}${NC}" >&2
      else
        echo -e "${RED}Error: Required runtime asset '${asset}' not found in source directory: ${SOURCE_PATH}${NC}" >&2
      fi
      exit 1
    fi
    if [[ ! -r "${SOURCE_PATH}" || ( -d "${SOURCE_PATH}" && ! -x "${SOURCE_PATH}" ) ]]; then
      echo -e "${RED}Error: Required runtime asset '${asset}' is not readable: ${SOURCE_PATH}${NC}" >&2
      exit 1
    fi
    if ! cp -R "${SOURCE_PATH}" "${TARGET_DIR}/${asset}"; then
      echo -e "${RED}Error: Failed to copy runtime asset '${asset}' to ${TARGET_DIR}${NC}" >&2
      exit 1
    fi
  done

  rm -rf "${TARGET_DIR}/.git" "${TARGET_DIR}/evals" "${TARGET_DIR}/tests" "${TARGET_DIR}/docs" \
         "${TARGET_DIR}/PROJECT_STATE.md" "${TARGET_DIR}/ARCHITECTURE.md" "${TARGET_DIR}/.agents" \
         "${TARGET_DIR}/.scratch" "${TARGET_DIR}/CODING_STANDARDS.md" "${TARGET_DIR}/GLOSSARY.md"

  find "${TARGET_DIR}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "${TARGET_DIR}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true

  if [[ -d "${TARGET_DIR}/scripts" ]]; then
    if ! chmod -R +x "${TARGET_DIR}/scripts"; then
      echo -e "${RED}Error: Failed to set executable permissions on ${TARGET_DIR}/scripts${NC}" >&2
      exit 1
    fi
  fi
  if [[ -d "${TARGET_DIR}/hooks" ]]; then
    if ! chmod -R +x "${TARGET_DIR}/hooks"; then
      echo -e "${RED}Error: Failed to set executable permissions on ${TARGET_DIR}/hooks${NC}" >&2
      exit 1
    fi
  fi
  echo -e "${GREEN}✔ Successfully copied ${PLUGIN_NAME} to ${TARGET_DIR}${NC}"
fi

if [[ "$SCOPE" == "global" ]]; then
  LOCAL_BIN_DIR="${HOME}/.local/bin"
  CLI_SYMLINK="${LOCAL_BIN_DIR}/agy-matt"
  CLI_TARGET="${TARGET_DIR}/scripts/agy-matt"
  if mkdir -p "${LOCAL_BIN_DIR}" 2>/dev/null && [[ -d "${LOCAL_BIN_DIR}" && -w "${LOCAL_BIN_DIR}" ]] && ln -sfn "${CLI_TARGET}" "${CLI_SYMLINK}" 2>/dev/null; then
    echo -e "${GREEN}✔ Linked global CLI: ${CLI_SYMLINK} -> ${CLI_TARGET}${NC}"
  else
    echo -e "${YELLOW}Warning: Unable to create global CLI symlink at ${CLI_SYMLINK} (${LOCAL_BIN_DIR} is not writable).${NC}" >&2
    echo -e "${YELLOW}Advisory: Add ${TARGET_DIR}/scripts to your PATH (e.g. export PATH=\"${TARGET_DIR}/scripts:\$PATH\") to run 'agy-matt' globally.${NC}" >&2
  fi
fi

echo ""
echo -e "${GREEN}${BOLD}🎉 Installation Complete!${NC}"
echo -e "Included in this plugin bundle:"
echo -e "  - ${BOLD}25 Standalone Skills${NC} across 6 categories (getting-started, main-flow, shaping, engineering, reference, productivity)"
echo -e "  - ${BOLD}8 Dedicated Subagents${NC} (spec-implementer, code-reviewer, bug-diagnoser, primary-researcher, design-explorer, prototype-builder, issue-triager, security-auditor)"
echo -e "  - ${BOLD}Quality Hooks${NC} (hooks.json)"
echo -e "  - ${BOLD}Model Guardrails & Standards${NC} (rules/: AGENTS.md, prompt-engineering-discipline, subagent-orchestration, gemini-guardrails, typescript, tdd, architecture)"
echo ""
echo -e "${BLUE}${BOLD}Next Steps:${NC}"
echo -e "  1. Restart Google Antigravity or open a new session in your project."
echo -e "  2. Type ${YELLOW}/ask-matt${NC} to explore and launch the right engineering flow."
echo -e "${BLUE}=================================================================${NC}"
