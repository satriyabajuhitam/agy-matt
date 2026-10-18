#!/usr/bin/env bash
# ==============================================================================
# tests/test_enable_in_project.sh
# Behavioral test suite for scripts/enable-in-project.sh
# Verifies Dual-Strategy (Symlink & Submodule), legacy cleanups, and .gitignore
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENABLE_SCRIPT="${PLUGIN_ROOT}/scripts/enable-in-project.sh"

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

TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/enable-in-project-test-XXXXXX")
cleanup() {
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

echo "============================================================"
echo "Running Behavioral Tests: scripts/enable-in-project.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script existence and executable 0755 permissions
echo "Test 1: Script existence and executable 0755 permissions"
if [[ -f "$ENABLE_SCRIPT" && -x "$ENABLE_SCRIPT" ]]; then
  pass "scripts/enable-in-project.sh exists and is executable"
else
  fail "scripts/enable-in-project.sh missing or not executable"
fi

# Test 2: --help and -h options
echo "Test 2: --help and -h options"
HELP_OUT=$("$ENABLE_SCRIPT" --help)
if echo "$HELP_OUT" | grep -q "Workspace-Level Plugin"; then
  pass "--help displays usage and workspace-level plugin guidance"
else
  fail "--help did not output expected text"
fi

# Test 3: Reject non-existent target directory
echo "Test 3: Reject non-existent target directory"
if "$ENABLE_SCRIPT" "${TEST_TMP_DIR}/non_existent_folder" >/dev/null 2>&1; then
  fail "Should have failed on non-existent directory"
else
  pass "Cleanly rejected non-existent target directory"
fi

# Test 4: Default Local Symlink Mode
echo "Test 4: Default Local Symlink Mode"
TARGET_PROJ="${TEST_TMP_DIR}/target_project"
mkdir -p "$TARGET_PROJ"

"$ENABLE_SCRIPT" "$TARGET_PROJ" --path "$PLUGIN_ROOT" >/dev/null

if [[ -L "${TARGET_PROJ}/.agents/plugins/agy-matt" ]]; then
  RESOLVED_LINK="$(readlink "${TARGET_PROJ}/.agents/plugins/agy-matt")"
  if [[ "$RESOLVED_LINK" == "$PLUGIN_ROOT" ]]; then
    pass "Created canonical symlink .agents/plugins/agy-matt -> PLUGIN_ROOT"
  else
    fail "Symlink target mismatch: $RESOLVED_LINK != $PLUGIN_ROOT"
  fi
else
  fail ".agents/plugins/agy-matt is not a symlink"
fi

# Test 5: Auto-exclude in .gitignore
echo "Test 5: Auto-exclude in .gitignore"
if [[ -f "${TARGET_PROJ}/.gitignore" ]] && grep -Fxq ".agents/plugins/agy-matt" "${TARGET_PROJ}/.gitignore"; then
  pass ".agents/plugins/agy-matt was automatically added to .gitignore"
else
  fail ".gitignore missing or entry not present"
fi

# Run again to verify idempotency (no duplicate .gitignore lines)
"$ENABLE_SCRIPT" "$TARGET_PROJ" --path "$PLUGIN_ROOT" >/dev/null
COUNT=$(grep -Fc ".agents/plugins/agy-matt" "${TARGET_PROJ}/.gitignore" || true)
if [[ "$COUNT" -eq 1 ]]; then
  pass ".gitignore update is idempotent (exactly 1 occurrence)"
else
  fail "Duplicate entries in .gitignore: count was $COUNT"
fi

# Test 6: Legacy cleanup of .agents/skills/
echo "Test 6: Legacy cleanup of .agents/skills/"
LEGACY_SKILLS_PROJ="${TEST_TMP_DIR}/legacy_skills_project"
mkdir -p "${LEGACY_SKILLS_PROJ}/.agents/skills"
ln -s "${PLUGIN_ROOT}/skills/tdd" "${LEGACY_SKILLS_PROJ}/.agents/skills/tdd"
ln -s "/some/other/path" "${LEGACY_SKILLS_PROJ}/.agents/skills/other-skill"

"$ENABLE_SCRIPT" "$LEGACY_SKILLS_PROJ" --path "$PLUGIN_ROOT" >/dev/null

if [[ ! -e "${LEGACY_SKILLS_PROJ}/.agents/skills/tdd" && ! -L "${LEGACY_SKILLS_PROJ}/.agents/skills/tdd" ]]; then
  pass "Cleaned up legacy agy-matt skill symlink"
else
  fail "Legacy agy-matt skill symlink still exists"
fi

if [[ -L "${LEGACY_SKILLS_PROJ}/.agents/skills/other-skill" ]]; then
  pass "Preserved non-agy-matt skill symlinks in .agents/skills/"
else
  fail "Incorrectly deleted non-agy-matt skill symlink"
fi

# Test 7: Legacy cleanup of .agents/plugins.json
echo "Test 7: Legacy cleanup of .agents/plugins.json"
LEGACY_JSON_PROJ="${TEST_TMP_DIR}/legacy_json_project"
mkdir -p "${LEGACY_JSON_PROJ}/.agents"

# Case A: plugins.json only declares agy-matt -> file removed
cat << 'EOF' > "${LEGACY_JSON_PROJ}/.agents/plugins.json"
{
  "entries": [
    {
      "path": "/srv/agy-workspaces/booster",
      "include_only": ["agy-matt"]
    }
  ]
}
EOF

"$ENABLE_SCRIPT" "$LEGACY_JSON_PROJ" --path "$PLUGIN_ROOT" >/dev/null

if [[ ! -f "${LEGACY_JSON_PROJ}/.agents/plugins.json" ]]; then
  pass "Removed obsolete plugins.json that only declared agy-matt"
else
  fail "Obsolete plugins.json was not removed"
fi

# Case B: plugins.json declares other plugins -> agy-matt pruned, others preserved
cat << 'EOF' > "${LEGACY_JSON_PROJ}/.agents/plugins.json"
{
  "entries": [
    {
      "path": "/srv/agy-workspaces/booster",
      "include_only": ["agy-matt", "another-plugin"]
    }
  ]
}
EOF

"$ENABLE_SCRIPT" "$LEGACY_JSON_PROJ" --path "$PLUGIN_ROOT" >/dev/null

if [[ -f "${LEGACY_JSON_PROJ}/.agents/plugins.json" ]]; then
  if grep -q "another-plugin" "${LEGACY_JSON_PROJ}/.agents/plugins.json" && ! grep -q "agy-matt" "${LEGACY_JSON_PROJ}/.agents/plugins.json"; then
    pass "Pruned agy-matt while preserving other plugins in plugins.json"
  else
    fail "plugins.json contents unexpected after pruning"
  fi
else
  fail "plugins.json was incorrectly deleted when other plugins were declared"
fi

# Test 8: Submodule mode rejects non-git directory
echo "Test 8: Submodule mode rejects non-git directory"
NON_GIT_PROJ="${TEST_TMP_DIR}/non_git_project"
mkdir -p "$NON_GIT_PROJ"

if "$ENABLE_SCRIPT" "$NON_GIT_PROJ" --submodule >/dev/null 2>&1; then
  fail "Submodule mode should have failed on non-git directory"
else
  pass "Cleanly rejected submodule mode on non-git directory"
fi

# Test 9: Self-hosting dogfooding symlink
echo "Test 9: Self-hosting dogfooding symlink"
SELF_OUT=$("$ENABLE_SCRIPT" "$PLUGIN_ROOT" --path "$PLUGIN_ROOT")
if echo "$SELF_OUT" | grep -q "self-hosting"; then
  if [[ -L "${PLUGIN_ROOT}/.agents/plugins/agy-matt" ]]; then
    pass "Created canonical self-hosting dogfooding symlink in agy-matt"
  else
    fail "Self-hosting symlink not present in .agents/plugins/agy-matt"
  fi
else
  fail "Did not output self-hosting dogfooding setup message"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0
