#!/usr/bin/env bash
# scripts/install-git-hooks.sh
# Idempotent installer for Antigravity Plugin Git hooks.
# Configures .git/hooks/pre-commit to enforce mechanical integrity before commits.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# Safely resolve git hooks directory, supporting regular repositories, git worktrees, and submodules
HOOKS_REL_OR_ABS="$(cd "${REPO_ROOT}" && git rev-parse --git-path hooks 2>/dev/null || echo "")"

if [ -z "${HOOKS_REL_OR_ABS}" ]; then
    echo "Error: Not a valid Git repository clone at ${REPO_ROOT}." >&2
    echo "Please run this installer from within a valid Git repository clone." >&2
    exit 1
fi

if [[ "${HOOKS_REL_OR_ABS}" = /* ]]; then
    HOOKS_DIR="${HOOKS_REL_OR_ABS}"
else
    HOOKS_DIR="${REPO_ROOT}/${HOOKS_REL_OR_ABS}"
fi

mkdir -p "${HOOKS_DIR}"

PRE_COMMIT_HOOK="${HOOKS_DIR}/pre-commit"

cat << 'EOF' > "${PRE_COMMIT_HOOK}"
#!/usr/bin/env bash
# Git pre-commit hook installed by scripts/install-git-hooks.sh
# Enforces Antigravity Plugin Mechanical Integrity before commits.

set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"

if [ -f "${REPO_ROOT}/scripts/verify-plugin-integrity.sh" ]; then
    echo "🔍 [pre-commit] Verifying Antigravity plugin mechanical integrity..."
    "${REPO_ROOT}/scripts/verify-plugin-integrity.sh"
    echo "✅ [pre-commit] Plugin mechanical integrity verified."
else
    echo "⚠️ [pre-commit] Warning: scripts/verify-plugin-integrity.sh not found." >&2
fi
EOF

chmod +x "${PRE_COMMIT_HOOK}"

echo "✅ Git pre-commit hook successfully installed at ${PRE_COMMIT_HOOK}"
