#!/usr/bin/env bash
# ==============================================================================
# scripts/verify-spec.sh
# Thin backward-compatible delegating shim for `scripts/agy-matt spec`.
# Delegates to scripts/agy-matt spec (which loads scripts/internal/verify_spec.py
# strictly from PLUGIN_ROOT; comment preserved until Ticket 08 updates ManifestValidator).
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec "${SCRIPT_DIR}/agy-matt" spec "$@"
