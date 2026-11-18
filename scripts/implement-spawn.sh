#!/usr/bin/env bash
# ==============================================================================
# scripts/implement-spawn.sh
# Command Center Tab Spawner & One-Way Ticket Orchestration CLI Helper
# ==============================================================================
# Dispatches ticket implementation tasks into isolated Antigravity tabs
# via agentapi new-conversation, enforcing pre-flight reconciliation, blocker
# validation gates, atomic frontmatter claims, and ultra-lean prompt contracts.
# Implements [FOUNDATION-01], [FOUNDATION-02], [ING-01], [ING-02], [GATE-01],
# [GATE-02], [CLAIM-01], [SPAWN-01], [CONC-01], and [FEED-01].
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_workspace_root() {
    local cur="$(pwd)"
    while [ "$cur" != "/" ] && [ -n "$cur" ]; do
        if [ -d "$cur/.scratch" ] || [ -d "$cur/.git" ] || [ -f "$cur/plugin.json" ]; then
            echo "$cur"
            return 0
        fi
        cur="$(dirname "$cur")"
    done
    if [ -d "${SCRIPT_DIR}/../../../../.scratch" ]; then
        (cd "${SCRIPT_DIR}/../../../.." && pwd)
        return 0
    fi
    git rev-parse --show-toplevel 2>/dev/null || (cd "${SCRIPT_DIR}/.." && pwd)
}

REPO_ROOT="$(find_workspace_root)"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required for implement-spawn.sh." >&2
    exit 1
fi

show_usage() {
    cat << USAGE_EOF
Usage: ./scripts/implement-spawn.sh [TICKETS...] [OPTIONS]
       ./scripts/implement-spawn.sh --frontier [OPTIONS]
       ./scripts/implement-spawn.sh --unclaim <ticket-id> [OPTIONS]
       ./scripts/implement-spawn.sh --watch [OPTIONS]

Command Center Tab Spawner & One-Way Ticket Orchestration CLI.

Arguments:
  <ticket-ids>                One or more ticket identifiers (e.g. 06, 10, #06, ticket-06)
                              Or quoted conversational text in Quote Mode.

Options:
  --frontier                  Spawn all unblocked frontier tickets in topological DAG order
  --limit, --batch-size <N>   Limit number of frontier tickets to spawn (safe concurrency: <= 5)
  --force                     Override safe concurrency threshold (>5 tabs)
  --unclaim, --reset <ticket> Release ticket claim (reset to ready-for-agent)
  --auto                      Enable autonomous reactive auto-chaining (auto-uses in-process Antigravity watch when ANTIGRAVITY_AGENT=1)
  --watch, --watcher          Run filesystem background watcher (or watch in-process after spawning when paired with --frontier/tickets)
  --native-watch              Spawn tabs then immediately run watch loop in-process for native Antigravity backgrounding (default stall-timeout: 900s)
  --timeout <sec>             Watcher timeout in seconds (default: 3600)
  --signal <msg>              Handle inbound reactive completion signal (e.g. 'DONE:16 commit=...')
  --model <name>              LLM model for worker tabs (default: inherit or AGY_WORKER_MODEL)
  --root <path>               Workspace or repository root directory (discovered: ${REPO_ROOT})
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

    FORWARD_ARGS=("$@")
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

    exec python3 "${SCRIPT_DIR}/internal/implement_spawn.py" "${FORWARD_ARGS[@]}"
}

main "$@"
