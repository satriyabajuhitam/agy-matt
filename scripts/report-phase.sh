#!/usr/bin/env bash
# ==============================================================================
# scripts/report-phase.sh
# Dedicated Phase Reporting CLI Helper & Strict PR Airgap Enforcer
# ==============================================================================
# Formats phase evaluation findings, updates activePhase in session.json,
# and prints a conspicuous STOP TURN banner directing the agent
# to conclude its turn immediately with Recommend-and-Stop and report back to Command Center.
# Implements [REPT-01], [AIRGAP-01], [PRUNE-01], [SNTZ-02], [ERR-SNTZ-02], [PHASE-START-01], and [EDGE-REPT-LOCK].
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
       ./scripts/report-phase.sh <phase> --start [OPTIONS]

Dedicated Phase Reporting CLI Helper & Strict PR Airgap Enforcer.

Arguments:
  <phase>                     Evaluation phase ('code-review', 'security-audit', 'pr')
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

    HAS_START=false
    for arg in "$@"; do
        if [[ "$arg" == "--start" ]]; then
            HAS_START=true
            break
        fi
    done

    if [[ "$HAS_START" == "true" ]]; then
        pos_args=()
        skip_next=false
        for arg in "$@"; do
            if [[ "$skip_next" == "true" ]]; then
                skip_next=false
                continue
            fi
            if [[ "$arg" =~ ^--(summary|findings|axis-standards|axis-spec|critical-findings|high-findings|commits|branch|root|feature-dir|feature-slug|active-phase|commit-sha)$ ]]; then
                skip_next=true
                continue
            fi
            if [[ "$arg" != -* ]]; then
                pos_args+=("$arg")
            fi
        done
        if [[ ${#pos_args[@]} -lt 1 ]]; then
            echo "Error: <phase> is required with --start." >&2
            show_usage >&2
            exit 1
        fi
    else
        if [[ $# -lt 2 ]]; then
            echo "Error: Both <phase> and <verdict> are required positional arguments." >&2
            show_usage >&2
            exit 1
        fi
    fi

    exec python3 "${SCRIPT_DIR}/internal/report_phase.py" "${FORWARD_ARGS[@]}"
}

main "$@"
