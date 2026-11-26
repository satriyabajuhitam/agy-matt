#!/usr/bin/env bash
# ==============================================================================
# scripts/report-phase.sh
# Thin backward-compatible delegating shim for `scripts/agy-matt report`.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

show_usage() {
    cat << 'USAGE_EOF'
Usage: ./scripts/report-phase.sh <phase> <verdict> [OPTIONS]
       ./scripts/report-phase.sh <phase> --start [OPTIONS]

Dedicated Phase Reporting CLI Helper (delegates to scripts/agy-matt report).

Arguments:
  <phase>                     Evaluation phase ('code-review', 'security-audit', 'pr', 'retro')
  <verdict>                   Evaluation verdict ('PASS', 'FAIL')

Options:
  --start                     Atomically claim phase start and transition to in-progress
  --summary <text>            Summary of evaluation outcome
  --findings <text>           Detailed findings or bulleted summary
  --axis-standards <verdict>  Standards review axis verdict (PASS or FAIL)
  --axis-spec <verdict>       Spec conformance review axis verdict (PASS or FAIL)
  --critical-findings <count> Count of critical findings (security-audit)
  --high-findings <count>     Count of high findings (security-audit)
  --commits <shas>            Commit SHA(s) reviewed
  --branch <name>             Active git branch name (default: auto-detected)
  --root <path>               Repository or workspace root directory (default: auto-detected)
  --feature-dir <path>        Explicit path to feature scratch directory
  --feature-slug <name>       Explicit feature slug identifier
  --remediated                Record remediation completion in state.json
  --commit-sha <sha>          Commit SHA of remediation commit to record in state.json
  -h, --help                  Show this usage guide and exit
USAGE_EOF
}

for arg in "$@"; do
    if [[ "$arg" == "-h" || "$arg" == "--help" ]]; then
        show_usage
        exit 0
    fi
done

exec "${SCRIPT_DIR}/agy-matt" report "$@"
