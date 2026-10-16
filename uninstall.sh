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
SCOPE="global"
PROJECT_PATH=""

print_header() {
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
  echo -e "${BLUE}${BOLD}   agy-matt: Uninstaller for Google Antigravity Plugin           ${NC}"
  echo -e "${BLUE}${BOLD}=================================================================${NC}"
}

usage() {
  echo "Usage: ./uninstall.sh [options]"
  echo ""
  echo "Options:"
  echo "  --global              Uninstall from global plugins (~/.gemini/config/plugins/) (Default)"
  echo "  --project <dir>       Uninstall from a specific project directory (.agents/plugins/)"
  echo "  --help, -h            Show this help message"
  echo ""
  echo "Examples:"
  echo "  ./uninstall.sh                    # Global uninstall"
  echo "  ./uninstall.sh --project ./my-app # Project-level uninstall"
  exit 0
}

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

if [[ "$SCOPE" == "global" ]]; then
  TARGET_PARENT="${HOME}/.gemini/config/plugins"
else
  RESOLVED_PROJECT="$(cd "$PROJECT_PATH" 2>/dev/null && pwd || echo "$PROJECT_PATH")"
  TARGET_PARENT="${RESOLVED_PROJECT}/.agents/plugins"
fi

TARGET_DIR="${TARGET_PARENT}/${PLUGIN_NAME}"

echo -e "${BLUE}▶ Target:${NC} ${TARGET_DIR}"
echo ""

if [[ -e "${TARGET_DIR}" || -L "${TARGET_DIR}" ]]; then
  rm -rf "${TARGET_DIR}"
  echo -e "${GREEN}✔ Successfully uninstalled ${PLUGIN_NAME} from ${TARGET_DIR}.${NC}"
  echo -e "Restart Antigravity or open a new session to apply changes."
else
  echo -e "${YELLOW}Plugin not found at ${TARGET_DIR}. Nothing to uninstall.${NC}"
fi

echo -e "${BLUE}=================================================================${NC}"
