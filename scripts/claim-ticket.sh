#!/usr/bin/env bash
# ==============================================================================
# scripts/claim-ticket.sh
# Atomic Ticket Claiming CLI Helper
# ==============================================================================
# Claims a ticket on disk by updating frontmatter status to in-progress
# and synchronizing .scratch/<feature-slug>/task-graph.md.
# Implements [CLAIM-01] and [ERR-CLAIM-01].
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_scratch_root() {
    local cur="$(pwd)"
    while [ "$cur" != "/" ] && [ -n "$cur" ]; do
        if [ -d "$cur/.scratch" ]; then
            echo "$cur"
            return 0
        fi
        cur="$(dirname "$cur")"
    done
    if [ -d "${SCRIPT_DIR}/../../../../.scratch" ]; then
        (cd "${SCRIPT_DIR}/../../../.." && pwd)
        return 0
    fi
    return 1
}

REPO_ROOT="$(find_scratch_root 2>/dev/null || git rev-parse --show-toplevel 2>/dev/null || (cd "${SCRIPT_DIR}/.." && pwd))"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required for claim-ticket.sh." >&2
    exit 1
fi

show_usage() {
    cat << 'USAGE_EOF'
Usage: ./scripts/claim-ticket.sh <ticket-id> [OPTIONS]

Atomic Ticket Claiming CLI Helper.

Arguments:
  <ticket-id>                 Ticket identifier (e.g. "01", "#01", "ticket-01", "01-name.md")

Options:
  --unclaim, --reset          Release ticket claim (reset to ready-for-agent on disk)
  --branch <name>             Active git branch name (default: auto-detected)
  --root <path>               Repository or workspace root directory (default: auto-detected)
  --tracker-dir <path>        Explicit path to issues tracker directory
  -h, --help                  Show this usage guide and exit
USAGE_EOF
}

main() {
    for arg in "$@"; do
        if [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
            show_usage
            exit 0
        fi
    done

    if [[ $# -lt 1 ]]; then
        echo "Error: <ticket-id> is a required argument." >&2
        show_usage >&2
        exit 1
    fi

    IS_UNCLAIM=false
    CLEAN_ARGS=()
    for arg in "$@"; do
        if [[ "$arg" == "--unclaim" || "$arg" == "--reset" ]]; then
            IS_UNCLAIM=true
        else
            CLEAN_ARGS+=("$arg")
        fi
    done

    if [[ "$IS_UNCLAIM" == "true" ]]; then
        FORWARD_ARGS=(--unclaim "${CLEAN_ARGS[@]}")
    else
        FORWARD_ARGS=(--claim "$@")
    fi
    HAS_ROOT=false
    for arg in "$@"; do
        if [[ "$arg" == "--root" || "$arg" == --root=* ]]; then
            HAS_ROOT=true
            break
        fi
    done

    if [[ "$HAS_ROOT" == "false" ]]; then
        FORWARD_ARGS+=(--root "${REPO_ROOT}")
    fi

    exec python3 "${SCRIPT_DIR}/internal/resolve_ticket.py" "${FORWARD_ARGS[@]}"
}

main "$@"
