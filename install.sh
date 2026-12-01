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
MODE="copy"
SCOPE="project"
PROJECT_PATH="."

print_header() {
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
  echo -e "${BLUE}${BOLD}     agy-matt: Matt Pocock Engineering Plugin for Antigravity    ${NC}"
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
}

usage() {
  echo "Usage: ./install.sh [options]"
  echo ""
  echo "Options:"
  echo "  --project <dir>       Install to a specific project directory (.agents/plugins/) [Default: .]"
  echo "  --copy, -c            Copy standalone 9-asset plugin bundle physically [Default]"
  echo "  --help, -h            Show this help message"
  echo ""
  echo "Examples:"
  echo "  ./install.sh                    # Install into ./.agents/plugins/agy-matt"
  echo "  ./install.sh --project ./my-app # Install into ./my-app/.agents/plugins/agy-matt"
}

parse_arguments() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --global|-g)
        echo -e "${RED}Error: Global installation ($1) is prohibited.${NC}" >&2
        echo -e "Install strictly into a project workspace instead:" >&2
        echo -e "  ./install.sh                  # Install into ./.agents/plugins/agy-matt" >&2
        echo -e "  ./install.sh --project <dir>  # Install into <dir>/.agents/plugins/agy-matt" >&2
        echo -e "To remove legacy global artifacts, run: ./uninstall.sh --purge-global" >&2
        exit 1
        ;;
      --symlink|-s|--dev)
        echo -e "${RED}Error: Symlink/dev installation ($1) has been retired.${NC}" >&2
        echo -e "Use standalone physical copy mode instead:" >&2
        echo -e "  ./install.sh                  # Copy 9-asset bundle to ./.agents/plugins/agy-matt" >&2
        echo -e "  ./install.sh --project <dir>  # Copy 9-asset bundle to <dir>/.agents/plugins/agy-matt" >&2
        echo -e "  .agents/plugins/agy-matt/scripts/agy-matt update  # Self-update existing bundle" >&2
        exit 1
        ;;
      --project)
        SCOPE="project"
        PROJECT_PATH="${2:-}"
        if [[ -z "$PROJECT_PATH" ]]; then
          echo -e "${RED}Error: --project requires a directory path.${NC}" >&2
          exit 1
        fi
        shift 2
        ;;
      --copy|-c)
        MODE="copy"
        shift
        ;;
      --help|-h)
        usage
        exit 0
        ;;
      *)
        echo -e "${RED}Error: Unknown option: $1${NC}" >&2
        usage >&2
        exit 1
        ;;
    esac
  done
}

parse_arguments "$@"

if [[ ! -d "${PROJECT_PATH}" ]]; then
  echo -e "${RED}Error: Project directory '${PROJECT_PATH}' does not exist.${NC}" >&2
  exit 1
fi

RESOLVED_PROJECT="$(cd "$PROJECT_PATH" && pwd)"
TARGET_PARENT="${RESOLVED_PROJECT}/.agents/plugins"
TARGET_DIR="${TARGET_PARENT}/${PLUGIN_NAME}"

print_header
echo -e "${BLUE}▶ Scope:${NC}  ${BOLD}${SCOPE}${NC}"
echo -e "${BLUE}▶ Mode:${NC}   ${BOLD}${MODE}${NC}"
echo -e "${BLUE}▶ Source:${NC} ${SOURCE_DIR}"
echo -e "${BLUE}▶ Target:${NC} ${TARGET_DIR}"
echo ""

# Verify Source Contents
if [[ ! -f "${SOURCE_DIR}/plugin.json" ]]; then
  echo -e "${RED}Error: plugin.json not found in source directory: ${SOURCE_DIR}${NC}" >&2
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
  "templates"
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
done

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

if ! mkdir -p "${TARGET_DIR}" 2>/dev/null || [[ ! -w "${TARGET_DIR}" ]]; then
  echo -e "${RED}Error: Destination directory '${TARGET_DIR}' is not writable.${NC}" >&2
  exit 1
fi

for asset in "${RUNTIME_ASSETS[@]}"; do
  SOURCE_PATH="${SOURCE_DIR}/${asset}"
  if ! cp -R "${SOURCE_PATH}" "${TARGET_DIR}/${asset}"; then
    echo -e "${RED}Error: Failed to copy runtime asset '${asset}' to ${TARGET_DIR}${NC}" >&2
    exit 1
  fi
done

rm -rf "${TARGET_DIR}/.git" "${TARGET_DIR}/evals" "${TARGET_DIR}/tests" "${TARGET_DIR}/docs" \
       "${TARGET_DIR}/PROJECT_STATE.md" "${TARGET_DIR}/ARCHITECTURE.md" "${TARGET_DIR}/.agents" \
       "${TARGET_DIR}/.scratch" "${TARGET_DIR}/CODING_STANDARDS.md" "${TARGET_DIR}/GLOSSARY.md" \
       "${TARGET_DIR}/hooks" "${TARGET_DIR}/schemas"

find "${TARGET_DIR}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "${TARGET_DIR}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true

if [[ -d "${TARGET_DIR}/scripts" ]]; then
  if ! chmod -R +x "${TARGET_DIR}/scripts"; then
    echo -e "${RED}Error: Failed to set executable permissions on ${TARGET_DIR}/scripts${NC}" >&2
    exit 1
  fi
fi
echo -e "${GREEN}✔ Successfully copied ${PLUGIN_NAME} to ${TARGET_DIR}${NC}"

SKILLS_COUNT=$(find "${TARGET_DIR}/skills" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l | tr -d ' ')
AGENTS_COUNT=$(find "${TARGET_DIR}/agents" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l | tr -d ' ')
RULES_COUNT=$(find "${TARGET_DIR}/rules" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l | tr -d ' ')

echo ""
echo -e "${GREEN}${BOLD}🎉 Installation Complete!${NC}"
echo -e "Included in this plugin bundle:"
echo -e "  - ${BOLD}${SKILLS_COUNT} Standalone Skills${NC} (skills/)"
echo -e "  - ${BOLD}${AGENTS_COUNT} Dedicated Subagents${NC} (agents/)"
echo -e "  - ${BOLD}Quality Hooks${NC} (hooks.json)"
echo -e "  - ${BOLD}${RULES_COUNT} Model Guardrails & Standards${NC} (rules/)"
echo ""
echo -e "${BLUE}${BOLD}Next Steps:${NC}"
echo -e "  1. Restart Google Antigravity or open a new session in your project."
echo -e "  2. Type ${YELLOW}/ask-matt${NC} to explore and launch the right engineering flow."
echo -e "${BLUE}=================================================================${NC}"
