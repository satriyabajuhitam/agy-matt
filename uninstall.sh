#!/usr/bin/env bash
# ==============================================================================
# agy-matt Uninstaller: Matt Pocock Engineering Suite for Google Antigravity
# ==============================================================================

set -euo pipefail

# ANSI Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m' # No Color

PLUGIN_NAME="agy-matt"
SCOPE="project"
PROJECT_PATH="."
PURGE_GLOBAL="false"

print_header() {
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
  echo -e "${BLUE}${BOLD}   agy-matt: Uninstaller for Google Antigravity Plugin           ${NC}"
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
}

usage() {
  echo "Usage: ./uninstall.sh [options]"
  echo ""
  echo "Options:"
  echo "  --project <dir>       Uninstall from a specific project directory (.agents/plugins/) [Default: .]"
  echo "  --purge-global        Remove legacy ~/.gemini/config/plugins/agy-matt and ~/.local/bin/agy-matt"
  echo "  --help, -h            Show this help message"
  echo ""
  echo "Examples:"
  echo "  ./uninstall.sh                    # Uninstall from ./.agents/plugins/agy-matt"
  echo "  ./uninstall.sh --project ./my-app # Uninstall from ./my-app/.agents/plugins/agy-matt"
  echo "  ./uninstall.sh --purge-global     # Purge legacy global installation artifacts"
}

parse_arguments() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --global|-g)
        echo -e "${RED}Error: Global uninstallation ($1) is no longer supported.${NC}" >&2
        echo -e "Uninstall from a project workspace or purge legacy global artifacts instead:" >&2
        echo -e "  ./uninstall.sh                  # Uninstall from ./.agents/plugins/agy-matt" >&2
        echo -e "  ./uninstall.sh --project <dir>  # Uninstall from <dir>/.agents/plugins/agy-matt" >&2
        echo -e "  ./uninstall.sh --purge-global   # Remove legacy ~/.gemini/config/plugins/agy-matt and ~/.local/bin/agy-matt" >&2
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
      --purge-global)
        PURGE_GLOBAL="true"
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

purge_legacy_global() {
  local legacy_plugin="${HOME}/.gemini/config/plugins/${PLUGIN_NAME}"
  local legacy_cli="${HOME}/.local/bin/${PLUGIN_NAME}"
  local removed_count=0
  local legacy_path parent_dir

  print_header
  echo -e "${BLUE}▶ Action:${NC} Purge legacy global installation artifacts"
  echo ""

  for legacy_path in "${legacy_plugin}" "${legacy_cli}"; do
    parent_dir="$(dirname "${legacy_path}")"
    if [[ -e "${legacy_path}" || -L "${legacy_path}" ]]; then
      if [[ ! -w "${parent_dir}" ]] || ! rm -rf "${legacy_path}" 2>/dev/null; then
        echo -e "${RED}Error: Permission denied removing legacy artifact '${legacy_path}' (parent '${parent_dir}' is not writable).${NC}" >&2
        exit 1
      fi
      echo -e "${GREEN}✔ Removed legacy artifact: ${legacy_path}${NC}"
      removed_count=$((removed_count + 1))
    else
      echo -e "${YELLOW}  - Already absent: ${legacy_path}${NC}"
    fi
  done

  echo ""
  echo -e "${GREEN}✔ Legacy global purge complete (${removed_count} artifact(s) removed). Active project workspaces were not modified.${NC}"
  echo -e "${BLUE}=================================================================${NC}"
}

parse_arguments "$@"

if [[ "${PURGE_GLOBAL}" == "true" ]]; then
  purge_legacy_global
  exit 0
fi

if [[ ! -d "${PROJECT_PATH}" ]]; then
  echo -e "${RED}Error: Project directory '${PROJECT_PATH}' does not exist.${NC}" >&2
  exit 1
fi

RESOLVED_PROJECT="$(cd "$PROJECT_PATH" && pwd)"
TARGET_PARENT="${RESOLVED_PROJECT}/.agents/plugins"
TARGET_DIR="${TARGET_PARENT}/${PLUGIN_NAME}"

print_header
echo -e "${BLUE}▶ Scope:${NC}  ${BOLD}${SCOPE}${NC}"
echo -e "${BLUE}▶ Target:${NC} ${TARGET_DIR}"
echo ""

if [[ -e "${TARGET_DIR}" || -L "${TARGET_DIR}" ]]; then
  if [[ ! -w "${TARGET_PARENT}" ]] || ! rm -rf "${TARGET_DIR}" 2>/dev/null; then
    echo -e "${RED}Error: Permission denied removing '${TARGET_DIR}' (parent '${TARGET_PARENT}' is not writable).${NC}" >&2
    exit 1
  fi
  echo -e "${GREEN}✔ Successfully uninstalled ${PLUGIN_NAME} from ${TARGET_DIR}.${NC}"
  echo -e "Restart Antigravity or open a new session to apply changes."
else
  echo -e "${YELLOW}Plugin not found at ${TARGET_DIR}. Nothing to uninstall.${NC}"
fi

echo -e "${BLUE}=================================================================${NC}"
