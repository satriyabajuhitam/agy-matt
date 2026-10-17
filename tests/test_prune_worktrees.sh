#!/usr/bin/env bash
# ==============================================================================
# tests/test_prune_worktrees.sh
# Behavioral integration test suite for scripts/prune-worktrees.sh
# Verifies worktree pruning, merged swarm branch deletion, unmerged branch
# protection, and non-destructive dry-run mode.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PRUNE_SCRIPT="${PLUGIN_ROOT}/scripts/prune-worktrees.sh"

PASSED_COUNT=0
FAILED_COUNT=0

# Helper assertion functions
pass() {
  local msg="$1"
  echo "  ✓ PASS: ${msg}"
  PASSED_COUNT=$((PASSED_COUNT + 1))
}

fail() {
  local msg="$1"
  echo "  ✗ FAIL: ${msg}" >&2
  FAILED_COUNT=$((FAILED_COUNT + 1))
}

# Temporary sandbox directory
TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/prune-worktrees-test-XXXXXX")
cleanup() {
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

ORIGINAL_PWD="$(pwd)"

echo "============================================================"
echo "Running Behavioral Tests: scripts/prune-worktrees.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Prune script must exist and be executable
echo "Test 1: Script existence and executable permission"
if [[ -f "${PRUNE_SCRIPT}" && -x "${PRUNE_SCRIPT}" ]]; then
  pass "scripts/prune-worktrees.sh exists and is executable"
else
  fail "scripts/prune-worktrees.sh does not exist or is not executable"
fi

# Test 2: Help flag (--help and -h)
echo "Test 2: --help and -h options"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  HELP_OUTPUT=$("${PRUNE_SCRIPT}" --help 2>&1 || true)
  if echo "${HELP_OUTPUT}" | grep -q "Usage:"; then
    pass "--help displays usage information"
  else
    fail "--help did not output usage information"
  fi

  SHORT_HELP=$("${PRUNE_SCRIPT}" -h 2>&1 || true)
  if echo "${SHORT_HELP}" | grep -q "Usage:"; then
    pass "-h displays usage information"
  else
    fail "-h did not output usage information"
  fi
else
  fail "--help skipped because script is missing"
fi

# Test 3: Must fail when run outside a git repository
echo "Test 3: Non-git repository rejection"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  NON_GIT_DIR="${TEST_TMP_DIR}/non-git"
  mkdir -p "${NON_GIT_DIR}"
  cd "${NON_GIT_DIR}"
  set +e
  OUT=$("${PRUNE_SCRIPT}" 2>&1)
  CODE=$?
  set -e
  cd "${ORIGINAL_PWD}"

  if [[ ${CODE} -ne 0 ]] && echo "${OUT}" | grep -qi "not.*git.*repo"; then
    pass "Fails cleanly outside a git repository with exit code ${CODE}"
  else
    fail "Expected failure outside git repository, got code ${CODE}, output: ${OUT}"
  fi
else
  fail "Non-git test skipped because script is missing"
fi

# Setup isolated Git repo for behavioral tests
REPO_DIR="${TEST_TMP_DIR}/test-repo"
mkdir -p "${REPO_DIR}"
cd "${REPO_DIR}"
git init -b main >/dev/null 2>&1 || git init >/dev/null 2>&1
git config user.email "test@example.com"
git config user.name "Test Bot"
git config commit.gpgSign false
echo "Initial commit on main" > README.md
git add README.md
git commit -m "chore: initial commit" >/dev/null 2>&1
cd "${ORIGINAL_PWD}"

# Test 4: Default dry-run mode does not delete merged branches or prune worktrees
echo "Test 4: Default mode is dry-run and non-destructive"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  cd "${REPO_DIR}"
  # Create merged swarm branches
  git branch worktree-ticket-01
  git branch subagent-alpha
  git branch ticket/101-example

  # Create a worktree and then delete its directory to simulate detached/orphaned worktree
  git worktree add --detach "${TEST_TMP_DIR}/orphan-wt" HEAD >/dev/null 2>&1
  rm -rf "${TEST_TMP_DIR}/orphan-wt"

  # Run without flags (should default to dry-run)
  OUTPUT=$("${PRUNE_SCRIPT}" 2>&1)
  
  # Verify branches still exist
  if git rev-parse --verify refs/heads/worktree-ticket-01 >/dev/null 2>&1 && \
     git rev-parse --verify refs/heads/subagent-alpha >/dev/null 2>&1 && \
     git rev-parse --verify refs/heads/ticket/101-example >/dev/null 2>&1; then
    pass "Merged swarm branches preserved under default dry-run"
  else
    fail "Default mode modified or deleted swarm branches!"
  fi

  # Verify worktree metadata still registered
  if git worktree list | grep -q "orphan-wt"; then
    pass "Detached worktree metadata preserved under default dry-run"
  else
    fail "Default mode pruned worktree metadata!"
  fi

  # Verify dry-run output contains notice
  if echo "${OUTPUT}" | grep -qi "dry-run"; then
    pass "Output indicates dry-run execution"
  else
    fail "Output did not indicate dry-run mode"
  fi
  cd "${ORIGINAL_PWD}"
else
  fail "Dry-run test skipped because script is missing"
fi

# Test 5: Forced mode (--force) removes detached worktree metadata and merged swarm branches
echo "Test 5: Forced mode (--force) cleans worktrees and deletes merged branches"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  cd "${REPO_DIR}"
  OUTPUT=$("${PRUNE_SCRIPT}" --force 2>&1)

  # Merged swarm branches must be deleted
  if ! git rev-parse --verify refs/heads/worktree-ticket-01 >/dev/null 2>&1 && \
     ! git rev-parse --verify refs/heads/subagent-alpha >/dev/null 2>&1 && \
     ! git rev-parse --verify refs/heads/ticket/101-example >/dev/null 2>&1; then
    pass "Merged swarm branches deleted under --force"
  else
    fail "Swarm branches worktree-ticket-01, subagent-alpha, or ticket/101-example were not deleted!"
  fi

  # Detached worktree must be pruned
  if ! git worktree list | grep -q "orphan-wt"; then
    pass "Detached worktree registration successfully pruned under --force"
  else
    fail "Detached worktree registration was not pruned!"
  fi
  cd "${ORIGINAL_PWD}"
else
  fail "Forced mode test skipped because script is missing"
fi

# Test 6: Unmerged swarm branch protection under --force
echo "Test 6: Unmerged swarm branch protection"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  cd "${REPO_DIR}"
  # Create unmerged swarm branch with a distinct commit
  git checkout -b subagent-unmerged-feature >/dev/null 2>&1
  echo "work in progress" > wip.txt
  git add wip.txt
  git commit -m "feat: in progress work" >/dev/null 2>&1
  git checkout main >/dev/null 2>&1

  git checkout -b ticket/102-unmerged-feature >/dev/null 2>&1
  echo "work in progress ticket" > wip2.txt
  git add wip2.txt
  git commit -m "feat: in progress ticket work" >/dev/null 2>&1
  git checkout main >/dev/null 2>&1

  # Run with --force
  OUTPUT=$("${PRUNE_SCRIPT}" --force 2>&1)

  # Verify branch was NOT deleted
  if git rev-parse --verify refs/heads/subagent-unmerged-feature >/dev/null 2>&1 && \
     git rev-parse --verify refs/heads/ticket/102-unmerged-feature >/dev/null 2>&1; then
    pass "Unmerged branches subagent-unmerged-feature and ticket/102-unmerged-feature protected from deletion"
  else
    fail "Unmerged branches were deleted!"
  fi

  # Verify warning was displayed
  if echo "${OUTPUT}" | grep -qi "unmerged.*subagent-unmerged-feature" && \
     echo "${OUTPUT}" | grep -qi "unmerged.*ticket/102-unmerged-feature"; then
    pass "Warning displayed for unmerged branches"
  else
    fail "Expected warning about unmerged branch, got: ${OUTPUT}"
  fi

  # Clean up test branch
  git branch -D subagent-unmerged-feature ticket/102-unmerged-feature >/dev/null 2>&1
  cd "${ORIGINAL_PWD}"
else
  fail "Unmerged protection test skipped because script is missing"
fi

# Test 7: Non-swarm merged branches are untouched
echo "Test 7: Non-swarm merged branches are never touched"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  cd "${REPO_DIR}"
  # Create a merged branch that doesn't match swarm prefix
  git branch feature-keep-me
  
  OUTPUT=$("${PRUNE_SCRIPT}" --force 2>&1)

  if git rev-parse --verify refs/heads/feature-keep-me >/dev/null 2>&1; then
    pass "Non-swarm branch feature-keep-me preserved untouched"
  else
    fail "Non-swarm branch feature-keep-me was deleted!"
  fi

  git branch -d feature-keep-me >/dev/null 2>&1
  cd "${ORIGINAL_PWD}"
else
  fail "Non-swarm test skipped because script is missing"
fi

# Test 8: Currently checked out swarm branch is protected
echo "Test 8: Currently checked out swarm branch is protected"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  cd "${REPO_DIR}"
  git checkout -b worktree-ticket-current >/dev/null 2>&1
  
  set +e
  OUTPUT=$("${PRUNE_SCRIPT}" --force 2>&1)
  CODE=$?
  set -e

  if git rev-parse --verify refs/heads/worktree-ticket-current >/dev/null 2>&1; then
    pass "Currently checked out swarm branch protected"
  else
    fail "Currently checked out swarm branch was deleted!"
  fi

  git checkout main >/dev/null 2>&1
  git branch -d worktree-ticket-current >/dev/null 2>&1
  cd "${ORIGINAL_PWD}"
else
  fail "Current branch protection test skipped because script is missing"
fi

# Test 9: Verbose flag output
echo "Test 9: Verbose output diagnostics (--verbose)"
if [[ -x "${PRUNE_SCRIPT}" ]]; then
  cd "${REPO_DIR}"
  VERBOSE_OUT=$("${PRUNE_SCRIPT}" --verbose 2>&1)
  if echo "${VERBOSE_OUT}" | grep -q "\[VERBOSE\]"; then
    pass "--verbose output contains diagnostic logs"
  else
    fail "--verbose did not output expected [VERBOSE] tags"
  fi
  cd "${ORIGINAL_PWD}"
else
  fail "Verbose test skipped because script is missing"
fi

echo "============================================================"
echo "Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ ${FAILED_COUNT} -gt 0 ]]; then
  exit 1
fi

exit 0
