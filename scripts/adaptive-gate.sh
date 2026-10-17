#!/usr/bin/env bash
# scripts/adaptive-gate.sh
# Zero-dependency entrypoint for the Adaptive Quality Gate Engine.
# Dynamically detects and executes project verification suites using Python 3 stdlib.
# Designed for Antigravity Stop lifecycle hooks (always exits 0 with protojson on stdout).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Verify Python 3 presence
if ! command -v python3 >/dev/null 2>&1; then
    # Graceful fallback: cannot run python, do not block agent
    echo "{}"
    exit 0
fi

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || echo "${PWD}")"

# Execute adaptive gate runner with stdin forwarded, defaulting root to REPO_ROOT if not overridden
exec python3 "${SCRIPT_DIR}/internal/adaptive_gate.py" --root "${REPO_ROOT}" "$@"
