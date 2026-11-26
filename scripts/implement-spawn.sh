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
  --feature, --feature-slug <slug>
                              Target feature slug under .scratch/ (required when ambiguous)
  --frontier                  Spawn all unblocked frontier tickets in topological DAG order
  --limit, --batch-size <N>   Limit number of frontier tickets to spawn (requires --allow-shared-tree for >1; max: 5)
  --allow-shared-tree         Opt in to spawning >1 concurrent worker tabs on a shared working tree (max: 5)
  --single-wave               Stop after the first spawned wave resolves instead of chaining the full DAG
  --force                     Override safe concurrency threshold (>5 tabs)
  --unclaim, --reset <ticket> Release ticket claim (reset to ready-for-agent)
  --auto                      Enable autonomous reactive auto-chaining
  --watch, --watcher          Run filesystem background watcher
  --native-watch              Spawn tabs then immediately run multi-wave watch loop in-process
  --timeout <sec>             Explicit wall-clock watcher timeout in seconds (default: unbounded in multi-wave, 3600 standalone)
  --stall-timeout <sec>       Worker inactivity stall timeout in seconds (default: 600)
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
