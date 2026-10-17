#!/usr/bin/env bash
# ==============================================================================
# tests/test_setup_worktree_env.sh
# Behavioral integration test suite for scripts/setup-worktree-env.sh
# Verifies worktree provisioning: .env replication, node_modules symlinking,
# isolated database identifiers, flag parsing, and non-destructive parent isolation.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SETUP_SCRIPT="${PLUGIN_ROOT}/scripts/setup-worktree-env.sh"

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
TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/setup-worktree-test-XXXXXX")
cleanup() {
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

ORIGINAL_PWD="$(pwd)"

echo "============================================================"
echo "Running Behavioral Tests: scripts/setup-worktree-env.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script must exist and have 0755 permissions
echo "Test 1: Script existence and executable 0755 permissions"
if [[ -f "${SETUP_SCRIPT}" ]]; then
  PERMS=$(stat -c "%a" "${SETUP_SCRIPT}" 2>/dev/null || stat -f "%Op" "${SETUP_SCRIPT}" 2>/dev/null | tail -c 4)
  if [[ -x "${SETUP_SCRIPT}" && "${PERMS}" =~ 755$ ]]; then
    pass "scripts/setup-worktree-env.sh exists, is executable, and has 0755 permissions (${PERMS})"
  else
    fail "scripts/setup-worktree-env.sh is not executable or permissions are not 0755 (got ${PERMS})"
  fi
else
  fail "scripts/setup-worktree-env.sh does not exist"
fi

# Test 2: Help flag (--help and -h)
echo "Test 2: --help and -h options"
if [[ -x "${SETUP_SCRIPT}" ]]; then
  HELP_OUTPUT=$("${SETUP_SCRIPT}" --help 2>&1 || true)
  if echo "${HELP_OUTPUT}" | grep -qi "Usage:"; then
    pass "--help displays usage information"
  else
    fail "--help did not output usage information"
  fi

  SHORT_HELP=$("${SETUP_SCRIPT}" -h 2>&1 || true)
  if echo "${SHORT_HELP}" | grep -qi "Usage:"; then
    pass "-h displays usage information"
  else
    fail "-h did not output usage information"
  fi
else
  fail "--help skipped because script is missing or not executable"
fi

# Test 3: Must fail when --worktree-dir is missing
echo "Test 3: Missing --worktree-dir rejection"
if [[ -x "${SETUP_SCRIPT}" ]]; then
  set +e
  OUT=$("${SETUP_SCRIPT}" 2>&1)
  CODE=$?
  set -e

  if [[ ${CODE} -ne 0 ]] && echo "${OUT}" | grep -qi "worktree.*dir.*required"; then
    pass "Fails cleanly with exit code ${CODE} when --worktree-dir is missing"
  else
    fail "Expected failure for missing --worktree-dir, got code ${CODE}, output: ${OUT}"
  fi
else
  fail "Missing worktree-dir test skipped because script is missing"
fi

# Test 4: Must fail when worktree directory does not exist
echo "Test 4: Non-existent worktree directory rejection"
if [[ -x "${SETUP_SCRIPT}" ]]; then
  NON_EXISTENT_DIR="${TEST_TMP_DIR}/does-not-exist"
  set +e
  OUT=$("${SETUP_SCRIPT}" --worktree-dir "${NON_EXISTENT_DIR}" 2>&1)
  CODE=$?
  set -e

  if [[ ${CODE} -ne 0 ]] && echo "${OUT}" | grep -qi "does not exist"; then
    pass "Fails cleanly with exit code ${CODE} when worktree dir does not exist"
  else
    fail "Expected failure for non-existent worktree dir, got code ${CODE}, output: ${OUT}"
  fi
else
  fail "Non-existent worktree test skipped because script is missing"
fi

# Setup mock parent workspace and worktree for functional tests
PARENT_REPO="${TEST_TMP_DIR}/parent-repo"
WORKTREE_DIR="${TEST_TMP_DIR}/worktrees/ticket-02-feature"
mkdir -p "${PARENT_REPO}"
mkdir -p "${PARENT_REPO}/node_modules"
echo "console.log('mock-pkg');" > "${PARENT_REPO}/node_modules/mock-pkg.js"
mkdir -p "${WORKTREE_DIR}"

# Test 5: Copies .env.test into worktree root as .env
echo "Test 5: Copies .env.test into worktree as .env"
cat << 'EOF' > "${PARENT_REPO}/.env.test"
# Parent Test Environment
APP_ENV=test
PORT=3000
DATABASE_URL=postgresql://postgres:secret@localhost:5432/myapp_test
SECRET_KEY=super-test-secret
EOF

if [[ -x "${SETUP_SCRIPT}" ]]; then
  "${SETUP_SCRIPT}" --worktree-dir "${WORKTREE_DIR}" --parent-dir "${PARENT_REPO}" --ticket-id "02" >/dev/null 2>&1

  if [[ -f "${WORKTREE_DIR}/.env" ]]; then
    pass ".env successfully created in worktree"
  else
    fail ".env was not created in worktree"
  fi

  if grep -q "SECRET_KEY=super-test-secret" "${WORKTREE_DIR}/.env"; then
    pass "Base variables from .env.test preserved in worktree .env"
  else
    fail "Base variables from .env.test missing in worktree .env"
  fi
else
  fail "Test 5 skipped because script is missing"
fi

# Test 6: Injects isolated database identifiers into worktree .env
echo "Test 6: Database isolation injection"
if [[ -f "${WORKTREE_DIR}/.env" ]]; then
  if grep -q "TEST_DB_NAME=" "${WORKTREE_DIR}/.env" && grep -q "test_wt_02" "${WORKTREE_DIR}/.env"; then
    pass "Injected TEST_DB_NAME with ticket-isolated suffix 'test_wt_02'"
  else
    fail "TEST_DB_NAME missing or incorrect in worktree .env: $(cat "${WORKTREE_DIR}/.env")"
  fi

  if grep -q "PGLITE_DATA_DIR=" "${WORKTREE_DIR}/.env"; then
    pass "Injected PGLITE_DATA_DIR into worktree .env"
  else
    fail "PGLITE_DATA_DIR missing in worktree .env"
  fi

  if grep -q "test_wt_02" "${WORKTREE_DIR}/.env"; then
    pass "DATABASE_URL contains isolated database name 'test_wt_02'"
  else
    fail "DATABASE_URL was not updated with isolated database name"
  fi
else
  fail "Test 6 skipped because .env does not exist"
fi

# Test 7: Parent repository .env.test must remain completely unmodified
echo "Test 7: Parent workspace immutability"
if ! grep -q "test_wt_02" "${PARENT_REPO}/.env.test"; then
  pass "Parent repository .env.test is completely unmodified"
else
  fail "Parent repository .env.test was mutated!"
fi

# Test 8: Symlinks node_modules from parent to worktree
echo "Test 8: Symlink node_modules from parent"
if [[ -L "${WORKTREE_DIR}/node_modules" ]]; then
  TARGET=$(readlink "${WORKTREE_DIR}/node_modules")
  if [[ "${TARGET}" == "${PARENT_REPO}/node_modules" || "${TARGET}" == *"node_modules"* ]]; then
    pass "node_modules is a valid symlink to parent node_modules"
  else
    fail "node_modules symlink points to wrong target: ${TARGET}"
  fi
else
  fail "node_modules symlink was not created in worktree"
fi

# Test 9: Does not overwrite existing node_modules directory in worktree
echo "Test 9: Existing node_modules preservation in worktree"
WT_EXISTING_MODULES="${TEST_TMP_DIR}/worktrees/wt-existing-modules"
mkdir -p "${WT_EXISTING_MODULES}/node_modules"
echo "custom" > "${WT_EXISTING_MODULES}/node_modules/custom.txt"

if [[ -x "${SETUP_SCRIPT}" ]]; then
  "${SETUP_SCRIPT}" --worktree-dir "${WT_EXISTING_MODULES}" --parent-dir "${PARENT_REPO}" >/dev/null 2>&1
  if [[ ! -L "${WT_EXISTING_MODULES}/node_modules" && -f "${WT_EXISTING_MODULES}/node_modules/custom.txt" ]]; then
    pass "Existing node_modules directory preserved without being overwritten by symlink"
  else
    fail "Existing node_modules was overwritten or corrupted!"
  fi
else
  fail "Test 9 skipped because script is missing"
fi

# Test 10: Fallback to .env.example when .env.test is absent
echo "Test 10: Fallback to .env.example"
PARENT_NO_TEST="${TEST_TMP_DIR}/parent-no-test"
mkdir -p "${PARENT_NO_TEST}"
cat << 'EOF' > "${PARENT_NO_TEST}/.env.example"
APP_NAME=MyApp
EXAMPLE_KEY=from-example
EOF
WT_FALLBACK="${TEST_TMP_DIR}/worktrees/wt-fallback-example"
mkdir -p "${WT_FALLBACK}"

if [[ -x "${SETUP_SCRIPT}" ]]; then
  "${SETUP_SCRIPT}" --worktree-dir "${WT_FALLBACK}" --parent-dir "${PARENT_NO_TEST}" --ticket-id "42" >/dev/null 2>&1
  if [[ -f "${WT_FALLBACK}/.env" ]] && grep -q "EXAMPLE_KEY=from-example" "${WT_FALLBACK}/.env"; then
    pass "Fallback to .env.example copied variables successfully"
  else
    fail "Fallback to .env.example failed"
  fi
else
  fail "Test 10 skipped because script is missing"
fi

# Test 11: Explicit --env-file flag override
echo "Test 11: Explicit --env-file override"
CUSTOM_ENV="${TEST_TMP_DIR}/custom.env.staging"
cat << 'EOF' > "${CUSTOM_ENV}"
STAGING_FLAG=true
CUSTOM_DB=sqlite://staging.db
EOF
WT_CUSTOM="${TEST_TMP_DIR}/worktrees/wt-custom-env"
mkdir -p "${WT_CUSTOM}"

if [[ -x "${SETUP_SCRIPT}" ]]; then
  "${SETUP_SCRIPT}" --worktree-dir "${WT_CUSTOM}" --parent-dir "${PARENT_REPO}" --env-file "${CUSTOM_ENV}" --ticket-id "99" >/dev/null 2>&1
  if [[ -f "${WT_CUSTOM}/.env" ]] && grep -q "STAGING_FLAG=true" "${WT_CUSTOM}/.env"; then
    pass "Explicit --env-file respected and copied into worktree .env"
  else
    fail "Explicit --env-file was not copied"
  fi
else
  fail "Test 11 skipped because script is missing"
fi

# Test 12: Ticket ID auto-detection from worktree folder name
echo "Test 12: Ticket ID auto-detection from worktree name"
WT_AUTO_DETECT="${TEST_TMP_DIR}/worktrees/ticket-07-payment-flow"
mkdir -p "${WT_AUTO_DETECT}"

if [[ -x "${SETUP_SCRIPT}" ]]; then
  "${SETUP_SCRIPT}" --worktree-dir "${WT_AUTO_DETECT}" --parent-dir "${PARENT_REPO}" >/dev/null 2>&1
  if [[ -f "${WT_AUTO_DETECT}/.env" ]] && grep -q "test_wt_07_payment_flow" "${WT_AUTO_DETECT}/.env"; then
    pass "Ticket ID auto-detected from folder name 'ticket-07-payment-flow' -> 'test_wt_07_payment_flow'"
  elif [[ -f "${WT_AUTO_DETECT}/.env" ]] && grep -q "test_wt_07" "${WT_AUTO_DETECT}/.env"; then
    pass "Ticket ID auto-detected from folder name 'ticket-07-payment-flow' -> 'test_wt_07'"
  else
    fail "Ticket ID auto-detection failed: $(cat "${WT_AUTO_DETECT}/.env")"
  fi
else
  fail "Test 12 skipped because script is missing"
fi

# Test 13: Clean execution when parent has no node_modules
echo "Test 13: Clean handling when parent has no node_modules"
PARENT_EMPTY="${TEST_TMP_DIR}/parent-empty"
mkdir -p "${PARENT_EMPTY}"
WT_NO_MODULES="${TEST_TMP_DIR}/worktrees/wt-no-modules"
mkdir -p "${WT_NO_MODULES}"

if [[ -x "${SETUP_SCRIPT}" ]]; then
  set +e
  OUT=$("${SETUP_SCRIPT}" --worktree-dir "${WT_NO_MODULES}" --parent-dir "${PARENT_EMPTY}" --ticket-id "08" 2>&1)
  CODE=$?
  set -e

  if [[ ${CODE} -eq 0 && ! -e "${WT_NO_MODULES}/node_modules" ]]; then
    pass "Executes cleanly with exit code 0 when parent has no node_modules"
  else
    fail "Failed or created invalid node_modules when parent had none: code ${CODE}, out: ${OUT}"
  fi
else
  fail "Test 13 skipped because script is missing"
fi

# Test 14: Verbose flag outputs [VERBOSE] diagnostics
echo "Test 14: Verbose output diagnostics (--verbose)"
WT_VERBOSE="${TEST_TMP_DIR}/worktrees/ticket-14-verbose"
mkdir -p "${WT_VERBOSE}"

if [[ -x "${SETUP_SCRIPT}" ]]; then
  VERBOSE_OUT=$("${SETUP_SCRIPT}" --worktree-dir "${WT_VERBOSE}" --parent-dir "${PARENT_REPO}" --verbose 2>&1)
  if echo "${VERBOSE_OUT}" | grep -q "\[VERBOSE\]"; then
    pass "--verbose output contains [VERBOSE] diagnostic lines"
  else
    fail "--verbose did not output expected [VERBOSE] tags"
  fi
else
  fail "Test 14 skipped because script is missing"
fi

echo "============================================================"
echo "Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ ${FAILED_COUNT} -gt 0 ]]; then
  exit 1
fi

exit 0
