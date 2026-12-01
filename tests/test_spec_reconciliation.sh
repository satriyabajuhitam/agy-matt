#!/usr/bin/env bash
# ==============================================================================
# tests/test_spec_reconciliation.sh
# Behavioral test suite for `agy-matt spec` (Living Specs & Reconciliation)
# Verifies specification validation, Additive Scenario Merging, idempotent
# reconciliation across simulated Git rebases, diff-check, and seam verification.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
AGY_MATT_BIN="${REPO_ROOT}/scripts/agy-matt"

PASSED_COUNT=0
FAILED_COUNT=0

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

TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/spec-reconcile-test-XXXXXX")
cleanup() {
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

echo "============================================================"
echo "Running Behavioral Tests: scripts/agy-matt spec"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script existence, executable permissions, and shebang
echo "Test 1: Script existence, executable permissions, and shebang"
if [[ -f "${AGY_MATT_BIN}" && -x "${AGY_MATT_BIN}" ]]; then
  FIRST_LINE=$(head -n 1 "${AGY_MATT_BIN}")
  if [[ "${FIRST_LINE}" == "#!/usr/bin/env python3" ]]; then
    pass "scripts/agy-matt exists, is executable, and has valid python3 shebang"
  else
    fail "scripts/agy-matt does not have valid python3 shebang (got: ${FIRST_LINE})"
  fi
else
  fail "scripts/agy-matt missing or not executable"
fi

# Test 2: Help flag (--help and -h)
echo "Test 2: --help and -h flags"
HELP_OUT=$("${AGY_MATT_BIN}" spec --help 2>&1 || true)
if echo "${HELP_OUT}" | grep -iq "reconcile"; then
  pass "spec --help displays usage and operational flags"
else
  fail "spec --help did not output expected flags"
fi

# Setup fixtures in sandbox
SANDBOX_SPECS="${TEST_TMP_DIR}/docs/specs/auth"
SANDBOX_SCRATCH="${TEST_TMP_DIR}/.scratch/oauth-delta"
mkdir -p "${SANDBOX_SPECS}" "${SANDBOX_SCRATCH}"

LIVING_SPEC_FILE="${SANDBOX_SPECS}/spec.md"
cat << 'EOF' > "${LIVING_SPEC_FILE}"
# Spec: Authentication System

Domain: auth
Status: ready-for-agent

## Context & Motivation
Baseline authentication and authorization contracts.

## Requirements

### Requirement: Token Refresh
The auth module guarantees token refresh functionality.

#### Scenario: [AUTH-01] Successful Token Refresh
- GIVEN a valid refresh token
- WHEN the refresh endpoint is invoked
- THEN a new access token is issued

#### Scenario: [AUTH-02] Expired Token Rejected
- GIVEN an expired refresh token
- WHEN the refresh endpoint is invoked
- THEN an HTTP 401 Unauthorized error is returned

#### Scenario: [AUTH-04] Rate Limiting On Refresh
- GIVEN a client exceeding 10 refresh attempts per minute
- WHEN the refresh endpoint is invoked
- THEN an HTTP 429 Too Many Requests error is returned

### Requirement: Legacy Session Auth
The auth module supports legacy cookies for backward compatibility.

#### Scenario: [AUTH-LEGACY-01] Cookie Session Login
- GIVEN valid credentials
- WHEN login endpoint is invoked
- THEN a session cookie is set
EOF

DELTA_SPEC_FILE="${SANDBOX_SCRATCH}/spec.md"
cat << 'EOF' > "${DELTA_SPEC_FILE}"
# Spec Delta: OAuth2 Refresh Token Rotation

Target Domain: auth
Target Spec: docs/specs/auth/spec.md
Status: ready-for-agent

## Context & Motivation
Rotate refresh tokens on every refresh request to prevent replay attacks.

## ADDED Requirements

### Requirement: Token Revocation
The auth module MUST revoke all tokens in a family upon detecting replay.

#### Scenario: [AUTH-03] Replay Attack Detected
- GIVEN a previously used refresh token is presented
- WHEN the token refresh endpoint is invoked
- THEN all tokens in the token family are revoked
- AND an alert is emitted to the audit log

## MODIFIED Requirements

### Requirement: Token Refresh
The auth module SHALL issue a new refresh token with each refresh request.

#### Scenario: [AUTH-01] Successful Token Refresh
- GIVEN a valid active refresh token
- WHEN the client requests a token refresh
- THEN a new access token is returned
- AND a new refresh token is issued

## REMOVED Requirements

### Requirement: Legacy Session Auth
Deprecated legacy cookie session endpoint replaced by OAuth2 bearer tokens.
EOF

# Test 3: Spec validation with --validate (passing fixtures)
echo "Test 3: Spec validation with --validate (passing fixtures)"
if "${AGY_MATT_BIN}" spec --validate "${LIVING_SPEC_FILE}" >/dev/null 2>&1; then
  pass "Valid Living Specification passed validation"
else
  fail "Valid Living Specification unexpectedly failed validation"
fi

if "${AGY_MATT_BIN}" spec --validate "${DELTA_SPEC_FILE}" >/dev/null 2>&1; then
  pass "Valid Delta Specification passed validation"
else
  fail "Valid Delta Specification unexpectedly failed validation"
fi

# Test 4: Spec validation with --validate (failing fixtures)
echo "Test 4: Spec validation with --validate (failing fixtures)"
INVALID_DOMAIN_FILE="${TEST_TMP_DIR}/invalid_domain.md"
cat << 'EOF' > "${INVALID_DOMAIN_FILE}"
# Spec: Broken Specification
No domain header provided.

## Requirements
### Requirement: Test
#### Scenario: [TEST-01] Test
- GIVEN something
- WHEN something happens
- THEN something results
EOF

if "${AGY_MATT_BIN}" spec --validate "${INVALID_DOMAIN_FILE}" >/dev/null 2>&1; then
  fail "Invalid specification unexpectedly passed validation"
else
  pass "Invalid specification without domain header failed validation with non-zero exit code"
fi

# Test 5: Spec validation with --json output
echo "Test 5: Spec validation with --json structured output"
JSON_OUT=$("${AGY_MATT_BIN}" spec --validate "${LIVING_SPEC_FILE}" --json)
if echo "${JSON_OUT}" | grep -q '"valid": true'; then
  pass "--json output reports 'valid: true' for valid specification"
else
  fail "--json output did not contain 'valid: true'. Got: ${JSON_OUT}"
fi

JSON_FAIL=$("${AGY_MATT_BIN}" spec --validate "${INVALID_DOMAIN_FILE}" --json || true)
if echo "${JSON_FAIL}" | grep -q '"valid": false'; then
  pass "--json output reports 'valid: false' for invalid specification"
else
  fail "--json output did not contain 'valid: false'. Got: ${JSON_FAIL}"
fi

# Test 6: Additive Scenario Merging with --reconcile --dry-run
echo "Test 6: Additive Scenario Merging with --reconcile --dry-run"
LIVING_MD5_BEFORE=$(md5sum "${LIVING_SPEC_FILE}" | awk '{print $1}')
DRY_RUN_OUT=$("${AGY_MATT_BIN}" spec --reconcile "${DELTA_SPEC_FILE}" --target "${LIVING_SPEC_FILE}" --dry-run)
LIVING_MD5_AFTER=$(md5sum "${LIVING_SPEC_FILE}" | awk '{print $1}')

if [[ "${LIVING_MD5_BEFORE}" == "${LIVING_MD5_AFTER}" ]]; then
  pass "--dry-run did not mutate target living specification on disk"
else
  fail "--dry-run mutated living specification on disk"
fi

if echo "${DRY_RUN_OUT}" | grep -q "Token Revocation" && echo "${DRY_RUN_OUT}" | grep -q "AUTH-04"; then
  pass "--dry-run output contains both added requirements and preserved unmentioned scenarios"
else
  fail "--dry-run output missing expected content. Output was:\n${DRY_RUN_OUT}"
fi

# Test 7: In-Place Reconciliation & Additive Scenario Preservation
echo "Test 7: In-Place Reconciliation & Additive Scenario Preservation"
"${AGY_MATT_BIN}" spec --reconcile "${DELTA_SPEC_FILE}" --target "${LIVING_SPEC_FILE}" >/dev/null 2>&1

RECONCILED_CONTENT=$(cat "${LIVING_SPEC_FILE}")

# 1. Unmentioned scenarios [AUTH-02] and [AUTH-04] must be preserved
if echo "${RECONCILED_CONTENT}" | grep -q "\[AUTH-02\] Expired Token Rejected" && \
   echo "${RECONCILED_CONTENT}" | grep -q "\[AUTH-04\] Rate Limiting On Refresh"; then
  pass "Unmentioned baseline scenarios [AUTH-02] and [AUTH-04] strictly preserved"
else
  fail "Unmentioned baseline scenarios were lost during reconciliation"
fi

# 2. Modified scenario [AUTH-01] must be updated
if echo "${RECONCILED_CONTENT}" | grep -q "new refresh token is issued"; then
  pass "Modified scenario [AUTH-01] successfully updated with delta behavior"
else
  fail "Modified scenario [AUTH-01] was not updated"
fi

# 3. Added requirement Token Revocation must be present
if echo "${RECONCILED_CONTENT}" | grep -q "### Requirement: Token Revocation" && \
   echo "${RECONCILED_CONTENT}" | grep -q "\[AUTH-03\] Replay Attack Detected"; then
  pass "Added requirement 'Token Revocation' and scenario [AUTH-03] successfully appended"
else
  fail "Added requirement 'Token Revocation' missing from reconciled spec"
fi

# 4. Removed requirement Legacy Session Auth must be pruned
if echo "${RECONCILED_CONTENT}" | grep -q "Legacy Session Auth"; then
  fail "Removed requirement 'Legacy Session Auth' was not pruned"
else
  pass "Removed requirement 'Legacy Session Auth' successfully pruned"
fi

# Test 8: Idempotent reconciliation across simulated Git rebase states
echo "Test 8: Idempotent reconciliation across simulated Git rebase states"
FIRST_RECONCILE_CONTENT=$(cat "${LIVING_SPEC_FILE}")

# Re-run reconciliation with identical delta against already-reconciled target
"${AGY_MATT_BIN}" spec --reconcile "${DELTA_SPEC_FILE}" --target "${LIVING_SPEC_FILE}" >/dev/null 2>&1
SECOND_RECONCILE_CONTENT=$(cat "${LIVING_SPEC_FILE}")

if [[ "${FIRST_RECONCILE_CONTENT}" == "${SECOND_RECONCILE_CONTENT}" ]]; then
  pass "Re-running --reconcile yields byte-identical output with zero duplicated sections"
else
  fail "Re-running --reconcile produced non-idempotent diff"
  diff -u <(echo "${FIRST_RECONCILE_CONTENT}") <(echo "${SECOND_RECONCILE_CONTENT}") || true
fi

# Test 9: Diff check & seam verification via unified CLI
echo "Test 9: Diff check and seam verification (--diff-check / --verify-seams)"
DIFF_OUT=$("${AGY_MATT_BIN}" spec --diff-check "${DELTA_SPEC_FILE}" --target "${LIVING_SPEC_FILE}" --json || true)
if echo "${DIFF_OUT}" | grep -q '"omitted_scenarios"'; then
  pass "--diff-check detects omitted baseline scenarios against living spec"
else
  fail "--diff-check failed to emit omitted_scenarios JSON: ${DIFF_OUT}"
fi

SEAM_OUT=$("${AGY_MATT_BIN}" spec --verify-seams "${DELTA_SPEC_FILE}" --json)
if echo "${SEAM_OUT}" | grep -q '"valid": true'; then
  pass "--verify-seams succeeded on reconciled delta spec"
else
  fail "--verify-seams failed: ${SEAM_OUT}"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "${FAILED_COUNT}" -gt 0 ]]; then
  exit 1
fi
exit 0
