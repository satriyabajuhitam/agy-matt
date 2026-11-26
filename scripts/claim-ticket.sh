#!/usr/bin/env bash
# ==============================================================================
# scripts/claim-ticket.sh
# Thin backward-compatible delegating shim for `scripts/agy-matt claim`.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

show_usage() {
    cat << 'USAGE_EOF'
Usage: ./scripts/claim-ticket.sh <ticket-id> [OPTIONS]

Atomic Ticket Claiming CLI Helper (delegates to scripts/agy-matt claim).

Arguments:
  <ticket-id>                 Ticket identifier (e.g. "01", "#01", "ticket-01", "01-name.md")

Options:
  --unclaim, --reset          Release ticket claim (reset to ready-for-agent on disk)
  --branch <name>             Active git branch name (default: auto-detected)
  --root <path>               Repository or workspace root directory (default: auto-detected)
  --tracker-dir <path>        Explicit path to issues tracker directory
  --feature-dir <path>        Explicit path to feature scratch directory
  -h, --help                  Show this usage guide and exit
USAGE_EOF
}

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

exec "${SCRIPT_DIR}/agy-matt" claim "$@"
