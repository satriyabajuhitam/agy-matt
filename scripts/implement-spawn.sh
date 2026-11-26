#!/usr/bin/env bash
# ==============================================================================
# scripts/implement-spawn.sh
# Thin backward-compatible delegating shim for `scripts/agy-matt spawn`.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_workspace_root() {
    local cur
    cur="$(pwd)"
    while [[ "$cur" != "/" && -n "$cur" ]]; do
        if [[ -d "$cur/.scratch" || -d "$cur/.git" || -f "$cur/plugin.json" ]]; then
            echo "$cur"
            return 0
        fi
        cur="$(dirname "$cur")"
    done
    (cd "${SCRIPT_DIR}/.." && pwd)
}

show_usage() {
    local repo_root
    repo_root="$(find_workspace_root)"
    cat << USAGE_EOF
Usage: ./scripts/implement-spawn.sh [TICKETS...] [OPTIONS]
       ./scripts/implement-spawn.sh --frontier [OPTIONS]
       ./scripts/implement-spawn.sh --unclaim <ticket-id> [OPTIONS]
       ./scripts/implement-spawn.sh --watch [OPTIONS]

Command Center Tab Spawner & One-Way Ticket Orchestration CLI (delegates to scripts/agy-matt spawn).

Arguments:
  <ticket-ids>                One or more ticket identifiers (e.g. 06, 10, #06, ticket-06)

Options:
  --frontier                  Spawn all unblocked frontier tickets in topological DAG order
  --limit, --batch-size <N>   Limit number of frontier tickets to spawn (safe concurrency: <= 5)
  --force                     Override safe concurrency threshold (>5 tabs)
  --unclaim, --reset <ticket> Release ticket claim (reset to ready-for-agent)
  --auto                      Enable autonomous reactive auto-chaining
  --watch, --watcher          Run filesystem background watcher
  --native-watch              Spawn tabs then immediately run watch loop in-process
  --timeout <sec>             Watcher timeout in seconds (default: 3600)
  --stall-timeout <sec>       Worker stall timeout in seconds (default: 300)
  --signal <msg>              Handle inbound reactive completion signal
  --model <name>              LLM model for worker tabs
  --root <path>               Workspace or repository root directory (discovered: ${repo_root})
  -h, --help                  Show this usage guide and exit
USAGE_EOF
}

for arg in "$@"; do
    if [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
        show_usage
        exit 0
    fi
done

exec "${SCRIPT_DIR}/agy-matt" spawn "$@"
