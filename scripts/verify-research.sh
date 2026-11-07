#!/usr/bin/env bash
# scripts/verify-research.sh
# Zero-dependency entrypoint for the Mechanical Research Note Validator.
# Validates research notes for schema completeness, Tier 1/2 citations, snippet tagging, and grounding evidence.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required to execute the research note validator." >&2
    exit 1
fi

validate_note() {
    exec python3 "${REPO_ROOT}/scripts/internal/verify_research.py" "$@"
}

validate_note "$@"
