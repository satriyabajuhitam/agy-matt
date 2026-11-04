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

# Test 4: Default Clean Standalone Copy Mode (ADR 0012)
echo "Test 4: Default Clean Standalone Copy Mode (ADR 0012)"
TARGET_PROJ="${TEST_TMP_DIR}/target_project"
mkdir -p "$TARGET_PROJ"

"$ENABLE_SCRIPT" "$TARGET_PROJ" --path "$PLUGIN_ROOT" >/dev/null

PLUGIN_TARGET="${TARGET_PROJ}/.agents/plugins/agy-matt"
if [[ -d "$PLUGIN_TARGET" && ! -L "$PLUGIN_TARGET" ]]; then
  if [[ -f "${PLUGIN_TARGET}/plugin.json" ]]; then
    pass "Default mode installed physical standalone directory with plugin.json"
  else
    fail "plugin.json missing in installed plugin directory"
  fi
else
  fail ".agents/plugins/agy-matt is not a physical directory (or is still a symlink)"
fi

CANONICAL_11_ASSETS=(
  "plugin.json"
  "hooks.json"
  "icon.png"
  "README.md"
  "skills"
  "agents"
  "rules"
  "scripts"
  "hooks"
  "templates"
  "schemas"
)
MISSING_CANONICAL=()
for asset in "${CANONICAL_11_ASSETS[@]}"; do
  if [[ ! -e "${PLUGIN_TARGET}/${asset}" ]]; then
    MISSING_CANONICAL+=("${asset}")
  fi
done
if [[ ${#MISSING_CANONICAL[@]} -eq 0 ]]; then
  pass "All 11 canonical runtime assets present in enable-in-project copy"
else
  fail "Missing canonical runtime assets in enable-in-project copy: ${MISSING_CANONICAL[*]}"
fi

if [[ -e "${PLUGIN_TARGET}/tests" || -e "${PLUGIN_TARGET}/docs" || -e "${PLUGIN_TARGET}/GLOSSARY.md" ]]; then
  fail "Authoring artifacts leaked into enable-in-project copy"
else
  pass "Zero authoring artifacts leaked into enable-in-project copy"
fi

if [[ -x "${PLUGIN_TARGET}/scripts/adaptive-gate.sh" && -x "${PLUGIN_TARGET}/hooks/research-cache.sh" ]]; then
  pass "Executable permissions verified on scripts and hooks"
else
  fail "Executable permissions missing on enable-in-project scripts or hooks"
fi

# Test 5: Zero pollution in .gitignore for default clean copy (ADR 0012)
echo "Test 5: Zero pollution in .gitignore for default clean copy (ADR 0012)"
if [[ -f "${TARGET_PROJ}/.gitignore" ]] && grep -Fxq ".agents/plugins/agy-matt" "${TARGET_PROJ}/.gitignore"; then
  fail ".agents/plugins/agy-matt was unexpectedly added to .gitignore in default copy mode"
else
  pass "Default mode does NOT add entries to .gitignore (zero pollution invariant)"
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

# Test 10: Verification Diagnostic (--verify)
echo "Test 10: Verification Diagnostic (--verify)"
VERIFY_PROJ="${TEST_TMP_DIR}/verify_project"
mkdir -p "$VERIFY_PROJ"

# Case A: Plugin not installed -> verify must fail (exit code 1)
if "$ENABLE_SCRIPT" "$VERIFY_PROJ" --verify >/dev/null 2>&1; then
  fail "--verify should have failed on non-installed project"
else
  pass "--verify cleanly failed on project without agy-matt"
fi

# Case B: Healthy symlink -> verify must pass (exit code 0)
"$ENABLE_SCRIPT" "$VERIFY_PROJ" --path "$PLUGIN_ROOT" >/dev/null
if "$ENABLE_SCRIPT" "$VERIFY_PROJ" --verify >/dev/null 2>&1; then
  pass "--verify cleanly succeeded on healthy symlink"
else
  fail "--verify failed on healthy symlink"
fi

# Test 11: Uninitialized Submodule Detection (--verify)
echo "Test 11: Uninitialized Submodule Detection (--verify)"
UNINIT_PROJ="${TEST_TMP_DIR}/uninit_project"
mkdir -p "${UNINIT_PROJ}/.agents/plugins/agy-matt"
# Directory exists, but plugin.json is absent (empty submodule clone)

UNINIT_OUT=$("$ENABLE_SCRIPT" "$UNINIT_PROJ" --verify 2>&1 || true)
if echo "$UNINIT_OUT" | grep -qi "uninitialized"; then
  pass "--verify correctly identified uninitialized submodule"
else
  fail "--verify failed to detect uninitialized submodule: $UNINIT_OUT"
fi

if echo "$UNINIT_OUT" | grep -q "git submodule update --init --recursive"; then
  pass "--verify provided actionable self-healing command"
else
  fail "--verify did not provide self-healing command"
fi

# Test 12: Bi-Directional Transition: Symlink to Submodule
echo "Test 12: Bi-Directional Transition: Symlink to Submodule"
TRANS_PROJ="${TEST_TMP_DIR}/trans_project"
mkdir -p "$TRANS_PROJ"
git -C "$TRANS_PROJ" init -q -b main
git -C "$TRANS_PROJ" config user.name "Test User"
git -C "$TRANS_PROJ" config user.email "test@example.com"
touch "${TRANS_PROJ}/README.md"
git -C "$TRANS_PROJ" add README.md
git -C "$TRANS_PROJ" commit -m "init" -q

# Step A: Enable in symlink mode -> adds to .gitignore
"$ENABLE_SCRIPT" "$TRANS_PROJ" --dev --path "$PLUGIN_ROOT" >/dev/null
if grep -Fxq ".agents/plugins/agy-matt" "${TRANS_PROJ}/.gitignore"; then
  pass "Initial symlink mode added .agents/plugins/agy-matt to .gitignore"
else
  fail ".gitignore missing entry before transition"
fi

# Step B: Transition to submodule mode -> auto-prunes .gitignore
DUMMY_REMOTE="${TEST_TMP_DIR}/dummy_remote.git"
git init --bare -q "$DUMMY_REMOTE"
git clone -q "$PLUGIN_ROOT" "${TEST_TMP_DIR}/dummy_clone"
git -C "${TEST_TMP_DIR}/dummy_clone" remote set-url origin "$DUMMY_REMOTE"
git -C "${TEST_TMP_DIR}/dummy_clone" push -q origin HEAD:main

"$ENABLE_SCRIPT" "$TRANS_PROJ" --submodule --repo "$DUMMY_REMOTE" >/dev/null

if grep -Fxq ".agents/plugins/agy-matt" "${TRANS_PROJ}/.gitignore"; then
  fail ".agents/plugins/agy-matt still in .gitignore after --submodule transition"
else
  pass "Successfully pruned .agents/plugins/agy-matt from .gitignore during --submodule transition"
fi

if [[ -d "${TRANS_PROJ}/.agents/plugins/agy-matt/.git" || -f "${TRANS_PROJ}/.agents/plugins/agy-matt/.git" ]]; then
  pass "Successfully transitioned from symlink to Git submodule"
else
  fail "Submodule was not properly added after transition"
fi

# Test 13: Bi-Directional Transition: Submodule to Symlink
echo "Test 13: Bi-Directional Transition: Submodule to Symlink"
"$ENABLE_SCRIPT" "$TRANS_PROJ" --dev --path "$PLUGIN_ROOT" >/dev/null

if [[ -L "${TRANS_PROJ}/.agents/plugins/agy-matt" ]]; then
  pass "Successfully converted submodule back to symlink"
else
  fail "Submodule was not converted to symlink"
fi

if grep -Fxq ".agents/plugins/agy-matt" "${TRANS_PROJ}/.gitignore"; then
  pass "Re-added .agents/plugins/agy-matt to .gitignore after converting back to symlink"
else
  fail ".gitignore missing entry after converting back to symlink"
fi

# Test 14: Explicit Developer Symlink Mode (--dev / --symlink) (ADR 0012)
echo "Test 14: Explicit Developer Symlink Mode (--dev / --symlink) (ADR 0012)"
DEV_PROJ="${TEST_TMP_DIR}/dev_symlink_project"
mkdir -p "$DEV_PROJ"

# Case A: --dev flag
if "$ENABLE_SCRIPT" "$DEV_PROJ" --dev --path "$PLUGIN_ROOT" >/dev/null 2>&1; then
  if [[ -L "${DEV_PROJ}/.agents/plugins/agy-matt" ]]; then
    RESOLVED_DEV_LINK="$(readlink "${DEV_PROJ}/.agents/plugins/agy-matt")"
    if [[ "$RESOLVED_DEV_LINK" == "$PLUGIN_ROOT" ]]; then
      pass "Explicit --dev created canonical symlink .agents/plugins/agy-matt -> PLUGIN_ROOT"
    else
      fail "Symlink target mismatch in --dev mode: $RESOLVED_DEV_LINK != $PLUGIN_ROOT"
    fi
  else
    fail ".agents/plugins/agy-matt is not a symlink in --dev mode"
  fi

  if [[ -f "${DEV_PROJ}/.gitignore" ]] && grep -Fxq ".agents/plugins/agy-matt" "${DEV_PROJ}/.gitignore"; then
    pass "--dev mode recorded ignore entry in .gitignore"
  else
    fail "--dev mode failed to add .agents/plugins/agy-matt to .gitignore"
  fi
else
  fail "--dev mode failed to execute successfully"
fi

# Case B: --symlink alias
DEV_PROJ_ALIAS="${TEST_TMP_DIR}/dev_symlink_alias_project"
mkdir -p "$DEV_PROJ_ALIAS"

if "$ENABLE_SCRIPT" "$DEV_PROJ_ALIAS" --symlink --path "$PLUGIN_ROOT" >/dev/null 2>&1; then
  if [[ -L "${DEV_PROJ_ALIAS}/.agents/plugins/agy-matt" ]]; then
    pass "Explicit --symlink created canonical symlink .agents/plugins/agy-matt"
  else
    fail ".agents/plugins/agy-matt is not a symlink in --symlink mode"
  fi

  if [[ -f "${DEV_PROJ_ALIAS}/.gitignore" ]] && grep -Fxq ".agents/plugins/agy-matt" "${DEV_PROJ_ALIAS}/.gitignore"; then
    pass "--symlink mode recorded ignore entry in .gitignore"
  else
    fail "--symlink mode failed to add .agents/plugins/agy-matt to .gitignore"
  fi
else
  fail "--symlink mode failed to execute successfully"
fi

# Test 15: Copy Mode Idempotency & Legacy Symlink Cleanup (ADR 0012)
echo "Test 15: Copy Mode Idempotency & Legacy Symlink Cleanup (ADR 0012)"
COPY_PROJ="${TEST_TMP_DIR}/copy_cleanup_project"
mkdir -p "${COPY_PROJ}/.agents/plugins"
# Simulate pre-existing legacy symlink
ln -s "$PLUGIN_ROOT" "${COPY_PROJ}/.agents/plugins/agy-matt"
echo ".agents/plugins/agy-matt" > "${COPY_PROJ}/.gitignore"

if "$ENABLE_SCRIPT" "$COPY_PROJ" --copy --path "$PLUGIN_ROOT" >/dev/null 2>&1; then
  COPY_TARGET="${COPY_PROJ}/.agents/plugins/agy-matt"
  if [[ -d "$COPY_TARGET" && ! -L "$COPY_TARGET" ]]; then
    pass "--copy mode removed legacy symlink and replaced with physical directory"
  else
    fail "Legacy symlink was not replaced with physical directory"
  fi

  if [[ -f "${COPY_TARGET}/plugin.json" ]]; then
    pass "--copy mode verified plugin.json in physical directory"
  else
    fail "plugin.json missing after --copy mode installation"
  fi

  # Idempotency check: run --copy again
  if "$ENABLE_SCRIPT" "$COPY_PROJ" --copy --path "$PLUGIN_ROOT" >/dev/null 2>&1; then
    if [[ -d "$COPY_TARGET" && ! -L "$COPY_TARGET" && -f "${COPY_TARGET}/plugin.json" ]]; then
      pass "--copy mode is idempotent on repeated execution"
    else
      fail "--copy mode failed idempotency assertion"
    fi
  else
    fail "--copy mode failed on second (idempotent) execution"
  fi
else
  fail "--copy mode failed to execute successfully"
fi

# Test 16: [ERR-PARITY-02] enable-in-project.sh --copy aborts on missing mandatory runtime asset
echo "Test 16: [ERR-PARITY-02] enable-in-project.sh --copy aborts on missing mandatory runtime asset"
MOCK_SRC_ENABLE="${TEST_TMP_DIR}/mock_src_enable"
mkdir -p "${MOCK_SRC_ENABLE}"
echo '{"name": "agy-matt"}' > "${MOCK_SRC_ENABLE}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC_ENABLE}/hooks.json"
echo "# agy-matt" > "${MOCK_SRC_ENABLE}/README.md"
mkdir -p "${MOCK_SRC_ENABLE}/skills" "${MOCK_SRC_ENABLE}/agents" "${MOCK_SRC_ENABLE}/rules" "${MOCK_SRC_ENABLE}/scripts" "${MOCK_SRC_ENABLE}/hooks" "${MOCK_SRC_ENABLE}/templates" "${MOCK_SRC_ENABLE}/schemas"

ENABLE_TARGET_ERR="${TEST_TMP_DIR}/enable_target_err_10"
mkdir -p "$ENABLE_TARGET_ERR"

set +e
ERR_OUT_10=$("$ENABLE_SCRIPT" "$ENABLE_TARGET_ERR" --path "$MOCK_SRC_ENABLE" --copy 2>&1)
ERR_EXIT_10=$?
set -e

if [[ "$ERR_EXIT_10" -ne 0 && "$ERR_OUT_10" =~ (Error|missing|not found) && ! "$ERR_OUT_10" =~ "successfully enabled" ]]; then
  pass "enable-in-project.sh --copy aborts with non-zero exit code on missing asset without completion banner"
else
  fail "enable-in-project.sh --copy did not fail as expected on missing asset (exit: $ERR_EXIT_10, out: $ERR_OUT_10)"
fi

# Test 17: [ERR-PARITY-02] enable-in-project.sh --copy aborts on dangling or cyclic symlink
echo "Test 17: [ERR-PARITY-02] enable-in-project.sh --copy aborts on dangling or cyclic symlink"
ln -s "${MOCK_SRC_ENABLE}/nonexistent_target.png" "${MOCK_SRC_ENABLE}/icon.png"

ENABLE_TARGET_ERR_11="${TEST_TMP_DIR}/enable_target_err_11"
mkdir -p "$ENABLE_TARGET_ERR_11"

set +e
ERR_OUT_11=$("$ENABLE_SCRIPT" "$ENABLE_TARGET_ERR_11" --path "$MOCK_SRC_ENABLE" --copy 2>&1)
ERR_EXIT_11=$?
set -e
rm -f "${MOCK_SRC_ENABLE}/icon.png"

if [[ "$ERR_EXIT_11" -ne 0 && "$ERR_OUT_11" =~ (Error|symlink|broken|cyclic|missing|not found) && ! "$ERR_OUT_11" =~ "successfully enabled" ]]; then
  pass "enable-in-project.sh --copy aborts with non-zero exit code on dangling symlink without completion banner"
else
  fail "enable-in-project.sh --copy did not fail as expected on dangling symlink (exit: $ERR_EXIT_11, out: $ERR_OUT_11)"
fi

# Test 18: [ERR-PARITY-02] enable-in-project.sh --copy aborts on unwritable destination directory
echo "Test 18: [ERR-PARITY-02] enable-in-project.sh --copy aborts on unwritable destination directory"
UNWRITABLE_ENABLE_PROJ="${TEST_TMP_DIR}/unwritable_enable_proj"
mkdir -p "${UNWRITABLE_ENABLE_PROJ}/.agents/plugins"
chmod 555 "${UNWRITABLE_ENABLE_PROJ}/.agents/plugins"

set +e
ERR_OUT_12=$("$ENABLE_SCRIPT" "$UNWRITABLE_ENABLE_PROJ" --path "$PLUGIN_ROOT" --copy 2>&1)
ERR_EXIT_12=$?
set -e
chmod 777 "${UNWRITABLE_ENABLE_PROJ}/.agents/plugins"

if [[ "$ERR_EXIT_12" -ne 0 && "$ERR_OUT_12" =~ (Error|writable|Permission|denied) && ! "$ERR_OUT_12" =~ "successfully enabled" ]]; then
  pass "enable-in-project.sh --copy aborts with non-zero exit code on unwritable destination directory"
else
  fail "enable-in-project.sh --copy did not fail as expected on unwritable destination (exit: $ERR_EXIT_12, out: $ERR_OUT_12)"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0

