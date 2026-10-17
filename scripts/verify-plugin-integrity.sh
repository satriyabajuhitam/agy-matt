#!/usr/bin/env bash
# scripts/verify-plugin-integrity.sh
# Zero-dependency entrypoint for the Antigravity Plugin Mechanical Integrity Validator.
# Enforces YAML frontmatter, strict naming invariants, schema conformance, and link integrity.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# Verify Python 3 presence
if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required to run the Antigravity plugin integrity validator." >&2
    exit 1
fi

# Execute core validator runner with arguments forwarded
exec python3 "${SCRIPT_DIR}/internal/verify_integrity.py" --root "${REPO_ROOT}" "$@"
