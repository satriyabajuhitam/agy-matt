#!/usr/bin/env bash
# ==============================================================================
# scripts/resolve-ticket.sh
# Thin backward-compatible delegating shim for `scripts/agy-matt resolve`.
# Forwards commit references un-truncated so state.py records canonical 40-char SHAs.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

show_usage() {
    cat << 'USAGE_EOF'
Usage: ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> [OPTIONS]

Atomic Ticket Resolution CLI Helper (delegates to scripts/agy-matt resolve).

Arguments:
  <ticket-id>                 Ticket identifier (e.g. "01", "#01", "ticket-01", "01-name.md")
  <commit-sha>                Git commit SHA or ref associated with the verified slice

Options:
  --summary <text>            Optional 1-sentence summary of the completed work
  --branch <name>             Active git branch name (default: auto-detected)
  --root <path>               Repository or workspace root directory (default: auto-detected)
  --tracker-dir <path>        Explicit path to issues tracker directory
  --feature-dir <path>        Explicit path to feature scratch directory
  --feature <slug>            Explicit feature slug identifier
  --claim                     Claim a ticket atomically (mark in-progress)
  --unclaim, --reset          Release ticket claim (reset to ready-for-agent)
  --reconcile                 Reconcile ticket status against Git commit evidence on HEAD
  --batch                     Batch reconciliation of tickets
  --dashboard, --render-dashboard Render unidirectional task-graph.md dashboard
  --recover-dashboard, --heal-dashboard Regenerate task-graph.md from state.json
  --validate-phase-prerequisites <phase> Validate phase boundary preconditions
  --validate-concurrency <ticket-id>     Validate ticket concurrency protection
  --check-dag-only            Inspect DAG completion status without resolving
  --validate-flags-only       Validate CLI flags mutual exclusion and exit
  --auto                      Full autonomous pipeline advancement
  --step                      Single-step ticket execution mode
  -h, --help                  Show this usage guide and exit
USAGE_EOF
}

for arg in "$@"; do
    if [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
        show_usage
        exit 0
    fi
done

exec "${SCRIPT_DIR}/agy-matt" resolve "$@"
