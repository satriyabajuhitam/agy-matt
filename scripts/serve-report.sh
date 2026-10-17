#!/usr/bin/env bash
# scripts/serve-report.sh
# Zero-dependency entrypoint for the Antigravity Report Preview Server.
# Serves generated HTML reports and UI prototypes on a dynamic local port
# with cross-platform browser launching and idle timeout safeguards.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Verify Python 3 presence
if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required to run the Antigravity report preview server." >&2
    exit 1
fi

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || (cd "${SCRIPT_DIR}/.." && pwd))"

# Execute core preview server runner with arguments forwarded
exec python3 "${SCRIPT_DIR}/internal/report_server.py" "$@"
