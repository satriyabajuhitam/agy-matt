#!/usr/bin/env bash
# ==============================================================================
# scripts/report-phase.sh
# Dedicated Phase Reporting CLI Helper & Strict PR Airgap Enforcer
# ==============================================================================
# Formats phase evaluation findings, updates activePhase in session.json,
# and prints a conspicuous STOP TURN banner directing the agent
# to conclude its turn immediately with Recommend-and-Stop and report back to Command Center.
# Implements [REPT-01], [AIRGAP-01], [PRUNE-01], [SNTZ-02], and [ERR-SNTZ-02].
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || (cd "${SCRIPT_DIR}/.." && pwd))"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required for report-phase.sh." >&2
    exit 1
fi

show_usage() {
    cat << 'USAGE_EOF'
Usage: ./scripts/report-phase.sh <phase> <verdict> [OPTIONS]

Dedicated Phase Reporting CLI Helper & Strict PR Airgap Enforcer.

Arguments:
  <phase>                     Evaluation phase ('code-review', 'security-audit')
  <verdict>                   Evaluation verdict ('PASS', 'FAIL')

Options:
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
  --remediated                Record remediation completion in session.json
  --commit-sha <sha>          Commit SHA of remediation commit to record in session.json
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
        if [[ "$arg" == "--root" ]]; then
            HAS_ROOT=true
            break
        fi
    done

    if [[ "$HAS_ROOT" == "false" ]]; then
        FORWARD_ARGS+=(--root "${REPO_ROOT}")
    fi

    if [[ $# -lt 2 ]]; then
        echo "Error: Both <phase> and <verdict> are required positional arguments." >&2
        show_usage >&2
        exit 1
    fi

    exec python3 "${SCRIPT_DIR}/internal/report_phase.py" "${FORWARD_ARGS[@]}"
}

main "$@"
