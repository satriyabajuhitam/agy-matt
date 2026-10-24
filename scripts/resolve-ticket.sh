#!/usr/bin/env bash
# ==============================================================================
# scripts/resolve-ticket.sh
# Atomic Ticket Resolution CLI Helper & Auto-Healing Signal Dispatch
# ==============================================================================
# Coordinates ticket resolution arguments, on-disk metadata updates,
# session anchor discovery, and asynchronous ConnectRPC signal dispatch.
# Implements [RES-01], [RES-02], and [RUN-01].
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || (cd "${SCRIPT_DIR}/.." && pwd))"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required for resolve-ticket.sh." >&2
    exit 1
fi

show_usage() {
    cat << 'USAGE_EOF'
Usage: ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> [OPTIONS]

Atomic Ticket Resolution CLI Helper & Auto-Healing Signal Dispatch.

Arguments:
  <ticket-id>                 Ticket identifier (e.g. "01", "#01", "ticket-01", "01-name.md")
  <commit-sha>                Git commit SHA associated with the verified slice

Options:
  --summary <text>            Optional 1-sentence summary of the completed work
  --branch <name>             Active git branch name (default: auto-detected)
  --root <path>               Repository or workspace root directory (default: auto-detected)
  --tracker-dir <path>        Explicit path to issues tracker directory
  --client-path <path>        Path to agentapi_client.py executable
  --timeout <seconds>         Timeout for ConnectRPC dispatch in seconds (default: 15.0)
  --current-conversation-id <id> Active conversation ID for Self-Conversation Guard
  --check-dag-only            Inspect DAG completion status without resolving
  -h, --help                  Show this usage guide and exit
USAGE_EOF
}

# Seam for DAG completion evaluation
check_dag_completion() {
    local args=()
    local has_flag=false
    for a in "$@"; do
        if [[ "$a" == "--check-dag-only" ]]; then
            has_flag=true
        fi
        args+=("$a")
    done
    if [[ "$has_flag" == "false" ]]; then
        args=(--check-dag-only "${args[@]}")
    fi
    python3 "${SCRIPT_DIR}/internal/resolve_ticket.py" "${args[@]}"
}

main() {
    for arg in "$@"; do
        if [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
            show_usage
            exit 0
        fi
    done

    # Forward default repository root if not explicitly provided by caller
    FORWARD_ARGS=("$@")
    HAS_ROOT=false
    for arg in "$@"; do
        if [[ "$arg" == "--root" ]]; then
            HAS_ROOT=true
            break
        fi
    done

    if [[ "$HAS_ROOT" == "false" ]]; then
        FORWARD_ARGS+=(--root "${REPO_ROOT}")
    fi

    # Inspect DAG completion status directly without requiring positional arguments
    for arg in "$@"; do
        if [[ "$arg" == "--check-dag-only" ]]; then
            check_dag_completion "${FORWARD_ARGS[@]}"
            exit $?
        fi
    done

    if [[ $# -lt 2 ]]; then
        echo "Error: Both <ticket-id> and <commit-sha> are required arguments." >&2
        show_usage >&2
        exit 1
    fi

    exec python3 "${SCRIPT_DIR}/internal/resolve_ticket.py" "${FORWARD_ARGS[@]}"
}

main "$@"
