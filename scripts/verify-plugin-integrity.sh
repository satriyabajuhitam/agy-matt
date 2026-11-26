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

# Parse optional flags
RUN_TESTS=false
SKIP_ROUTING=false
FORWARD_ARGS=()

for arg in "$@"; do
    if [[ "$arg" == "--run-tests" || "$arg" == "--with-tests" ]]; then
        RUN_TESTS=true
    elif [[ "$arg" == "--skip-routing" ]]; then
        SKIP_ROUTING=true
    else
        FORWARD_ARGS+=("$arg")
    fi
done

# Execute core validator runner with forwarded arguments
if [ ${#FORWARD_ARGS[@]} -eq 0 ]; then
    python3 "${SCRIPT_DIR}/internal/verify_integrity.py" --root "${REPO_ROOT}"
else
    python3 "${SCRIPT_DIR}/internal/verify_integrity.py" --root "${REPO_ROOT}" "${FORWARD_ARGS[@]}"
fi

# Execute lexical routing evaluator and collision gate unless explicitly bypassed
if [[ "$SKIP_ROUTING" == "false" ]]; then
    python3 "${SCRIPT_DIR}/internal/verify_routing.py" \
        --skills-dir "${REPO_ROOT}/skills" \
        --evals-dir "${REPO_ROOT}/evals/cases"
fi

# Execute research note validator self-test suite
python3 "${SCRIPT_DIR}/internal/verify_research.py" --self-test

# Execute static typing verification on agy_matt, research, swarm, and gate modules ([TYPE-01])
if command -v mypy >/dev/null 2>&1 || python3 -m mypy --version >/dev/null 2>&1; then
    python3 -m mypy --strict --explicit-package-bases \
        "${REPO_ROOT}/scripts/agy_matt/" \
        "${REPO_ROOT}/scripts/internal/search_provider.py" \
        "${REPO_ROOT}/scripts/internal/verify_research.py" \
        "${REPO_ROOT}/scripts/internal/adaptive_gate.py" \
        "${REPO_ROOT}/tests/test_research_swarm.py" \
        "${REPO_ROOT}/tests/test_dual_scope_github.py" >/dev/null 2>&1 || {
            echo "Error: Static typing verification failed under mypy --strict ([TYPE-01])." >&2
            python3 -m mypy --strict --explicit-package-bases \
                "${REPO_ROOT}/scripts/agy_matt/" \
                "${REPO_ROOT}/scripts/internal/search_provider.py" \
                "${REPO_ROOT}/scripts/internal/verify_research.py" \
                "${REPO_ROOT}/scripts/internal/adaptive_gate.py" \
                "${REPO_ROOT}/tests/test_research_swarm.py" \
                "${REPO_ROOT}/tests/test_dual_scope_github.py" >&2
            exit 1
        }
    echo "✓ Verified static typing under mypy --strict for agy_matt, research, swarm & gate modules ([TYPE-01])"
fi


# Execute automated test suites if requested
if [[ "$RUN_TESTS" == "true" ]]; then
    echo ""
    echo "=== Running Automated Regression Test Suites ==="
    echo "1. Python Unit Test Suite:"
    if [ ${#FORWARD_ARGS[@]} -gt 0 ]; then
        python3 -m unittest "${FORWARD_ARGS[@]}"
    else
        python3 -m unittest "${REPO_ROOT}/tests/test_research_swarm.py" "${REPO_ROOT}/tests/test_verify_integrity.py"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_setup_worktree_env.sh" ]]; then
        echo ""
        echo "2. Worktree Environment Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_setup_worktree_env.sh"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_prune_worktrees.sh" ]]; then
        echo ""
        echo "3. Worktree Pruner Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_prune_worktrees.sh"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_research_cache.sh" ]]; then
        echo ""
        echo "4. Research Cache Hook Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_research_cache.sh"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_enable_in_project.sh" ]]; then
        echo ""
        echo "5. Project Activator Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_enable_in_project.sh"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_package_bundle.sh" ]]; then
        echo ""
        echo "6. Package Bundle Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_package_bundle.sh"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_install.sh" ]]; then
        echo ""
        echo "7. Remote Installer Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_install.sh"
    fi

    if [[ -x "${REPO_ROOT}/tests/test_spec_reconciliation.sh" ]]; then
        echo ""
        echo "8. Spec Reconciliation Behavioral Test Suite:"
        "${REPO_ROOT}/tests/test_spec_reconciliation.sh"
    fi
    echo ""
    echo "Status: ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED."
fi
