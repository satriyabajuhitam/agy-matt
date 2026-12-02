#!/usr/bin/env bash
# ==============================================================================
# tests/test_package_bundle.sh
# Behavioral test suite for scripts/package-bundle.sh (ADR 0012, Track 11)
# Verifies packaging boundaries, SHA256 checksums, execution speed, and sandbox unpacking
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PACKAGE_SCRIPT="${PLUGIN_ROOT}/scripts/package-bundle.sh"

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

TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/package-bundle-test-XXXXXX")
cleanup() {
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

echo "============================================================"
echo "Running Behavioral Tests: scripts/package-bundle.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script existence, executable 0755 permissions, and shebang
echo "Test 1: Script existence, executable permissions, and shebang"
if [[ -f "$PACKAGE_SCRIPT" && -x "$PACKAGE_SCRIPT" ]]; then
  FIRST_LINE=$(head -n 1 "$PACKAGE_SCRIPT")
  if [[ "$FIRST_LINE" == "#!/usr/bin/env bash" ]]; then
    pass "scripts/package-bundle.sh exists, is executable, and has valid bash shebang"
  else
    fail "scripts/package-bundle.sh does not have '#!/usr/bin/env bash' shebang (got: $FIRST_LINE)"
  fi
else
  fail "scripts/package-bundle.sh missing or not executable"
fi

# Test 2: --help and -h flags
echo "Test 2: --help and -h flags"
HELP_OUT=$("$PACKAGE_SCRIPT" --help 2>&1 || true)
if echo "$HELP_OUT" | grep -iq "package-bundle" && ! echo "$HELP_OUT" | grep -qiE "25\s+([a-z-]+\s+){0,3}skills|7\s+([a-z-]+\s+){0,3}rules"; then
  pass "--help displays usage and package description without hardcoded skill/rule counts"
else
  fail "--help output unexpected or contained hardcoded skill/rule counts"
fi

if "$PACKAGE_SCRIPT" -h 2>&1 | grep -iq "Usage"; then
  pass "-h displays usage"
else
  fail "-h did not output expected usage"
fi

# Test 3: Standard execution builds dist/agy-matt.tar.gz and checksum
echo "Test 3: Standard execution builds dist/agy-matt.tar.gz and checksum"
CUSTOM_DIST="${TEST_TMP_DIR}/custom_dist"
mkdir -p "$CUSTOM_DIST"

START_TIME=$(date +%s%N 2>/dev/null || python3 -c 'import time; print(int(time.time()*1e9))')
OUTPUT=$("$PACKAGE_SCRIPT" --output-dir "$CUSTOM_DIST")
END_TIME=$(date +%s%N 2>/dev/null || python3 -c 'import time; print(int(time.time()*1e9))')
DURATION_MS=$(( (END_TIME - START_TIME) / 1000000 ))

TAR_FILE="${CUSTOM_DIST}/agy-matt.tar.gz"
SHA_FILE="${CUSTOM_DIST}/agy-matt.tar.gz.sha256"

if [[ -f "$TAR_FILE" && -s "$TAR_FILE" ]]; then
  pass "Archive ${TAR_FILE} successfully generated and is non-empty"
else
  fail "Archive ${TAR_FILE} missing or empty"
fi

if [[ -f "$SHA_FILE" && -s "$SHA_FILE" ]]; then
  pass "Checksum file ${SHA_FILE} generated"
else
  fail "Checksum file ${SHA_FILE} missing or empty"
fi

# Test 4: Execution speed under 2 seconds
echo "Test 4: Execution speed under 2 seconds"
if [[ "$DURATION_MS" -lt 2000 ]]; then
  pass "Execution completed in ${DURATION_MS}ms (<2000ms bound)"
else
  fail "Execution took ${DURATION_MS}ms, exceeding 2000ms SLA"
fi

# Test 5: Summary output contains size, checksum, and file count
echo "Test 5: Summary output contains size, checksum, and file count"
if echo "$OUTPUT" | grep -iq "Archive" && \
   echo "$OUTPUT" | grep -iq "Checksum" && \
   echo "$OUTPUT" | grep -iq "Files"; then
  pass "Output summary contains Archive, Checksum, and Files metrics"
else
  fail "Output missing required summary fields. Output was:\n$OUTPUT"
fi

# Test 6: SHA256 checksum verification
echo "Test 6: SHA256 checksum verification"
EXPECTED_SHA=$(sha256sum "$TAR_FILE" | awk '{print $1}')
RECORDED_SHA=$(awk '{print $1}' "$SHA_FILE")

if [[ "$EXPECTED_SHA" == "$RECORDED_SHA" && -n "$RECORDED_SHA" ]]; then
  pass "SHA256 checksum matches actual archive hash: ${RECORDED_SHA}"
else
  fail "Checksum mismatch: recorded '${RECORDED_SHA}' vs actual '${EXPECTED_SHA}'"
fi

# Verify sha256sum -c works from the dist directory
if (cd "$CUSTOM_DIST" && sha256sum -c "agy-matt.tar.gz.sha256" >/dev/null 2>&1); then
  pass "sha256sum -c succeeds in distribution directory"
else
  fail "sha256sum -c failed to verify checksum file"
fi

# Test 7: Strict archive contents inspection (Allowlist vs Blacklist)
echo "Test 7: Strict archive contents inspection"
TAR_LIST=$(tar -tzf "$TAR_FILE")

# Check required runtime assets are present (9 canonical assets, zero hooks/ or schemas/)
RUNTIME_REQUIRED=("plugin.json" "hooks.json" "icon.png" "README.md" "skills/" "agents/" "rules/" "scripts/" "templates/")
MISSING_ASSETS=()
for asset in "${RUNTIME_REQUIRED[@]}"; do
  if ! echo "$TAR_LIST" | grep -q "^${asset}"; then
    MISSING_ASSETS+=("$asset")
  fi
done

if [[ ${#MISSING_ASSETS[@]} -eq 0 ]] && ! echo "$TAR_LIST" | grep -qE "^(hooks|schemas)/"; then
  pass "All 9 canonical runtime asset root entries present in tarball (zero hooks/ or schemas/)"
else
  fail "Canonical 9-asset tarball check failed (missing=${MISSING_ASSETS[*]:-none})"
fi

# Check blacklisted authoring / development files are strictly excluded
BLACKLIST_PATTERNS=(
  "^\.git"
  "^evals"
  "^tests"
  "^docs"
  "PROJECT_STATE\.md"
  "ARCHITECTURE\.md"
  "CODING_STANDARDS\.md"
  "GLOSSARY\.md"
  "^\.agents"
  "^\.scratch"
  "__pycache__"
  "\.DS_Store"
  "Thumbs\.db"
  "\.swp"
  "\.pyc"
  "dist"
)

LEAKED_ENTRIES=()
for pattern in "${BLACKLIST_PATTERNS[@]}"; do
  LEAKS=$(echo "$TAR_LIST" | grep -E "${pattern}" || true)
  if [[ -n "$LEAKS" ]]; then
    LEAKED_ENTRIES+=("$pattern: $(echo "$LEAKS" | head -n 3)")
  fi
done

if [[ ${#LEAKED_ENTRIES[@]} -eq 0 ]]; then
  pass "Zero blacklisted files or developer artifacts leaked into tarball"
else
  fail "Blacklisted entries found in tarball:\n$(printf '%s\n' "${LEAKED_ENTRIES[@]}")"
fi

# Test 8: Unpacking into clean sandbox produces valid, runnable plugin tree
echo "Test 8: Unpacking into clean sandbox"
UNPACK_DIR="${TEST_TMP_DIR}/unpacked"
mkdir -p "$UNPACK_DIR"
tar -xzf "$TAR_FILE" -C "$UNPACK_DIR"

if [[ -f "${UNPACK_DIR}/plugin.json" && -f "${UNPACK_DIR}/hooks.json" && -f "${UNPACK_DIR}/README.md" && -f "${UNPACK_DIR}/icon.png" ]]; then
  pass "Unpacked core manifest, logo icon, and metadata files exist"
else
  fail "Unpacked core files missing"
fi

# Validate plugin.json and hooks.json are valid JSON
if python3 -m json.tool "${UNPACK_DIR}/plugin.json" >/dev/null 2>&1 && \
   python3 -m json.tool "${UNPACK_DIR}/hooks.json" >/dev/null 2>&1; then
  pass "Unpacked plugin.json and hooks.json are valid JSON"
else
  fail "Unpacked JSON files are corrupted"
fi

# Check skill count matches source workspace dynamically (ADR 0059: >= 27 skills)
EXPECTED_SKILL_COUNT=$(find "${PLUGIN_ROOT}/skills" -mindepth 1 -maxdepth 1 -type d | wc -l)
SKILL_COUNT=$(find "${UNPACK_DIR}/skills" -mindepth 1 -maxdepth 1 -type d | wc -l)
if [[ "$SKILL_COUNT" -eq "$EXPECTED_SKILL_COUNT" && "$SKILL_COUNT" -ge 27 ]]; then
  pass "All ${SKILL_COUNT} skills present in unpacked tree (1:1 parity with source)"
else
  fail "Expected ${EXPECTED_SKILL_COUNT} (>=27) skills, found ${SKILL_COUNT}"
fi

# Check subagent count (8 subagents)
AGENT_COUNT=$(find "${UNPACK_DIR}/agents" -name "*.md" | wc -l)
if [[ "$AGENT_COUNT" -eq 8 ]]; then
  pass "All 8 subagent definitions present in unpacked tree"
else
  fail "Expected 8 subagents, found ${AGENT_COUNT}"
fi

# Check executable permissions on unpacked scripts and absence of legacy hooks/schemas
SCRIPTS_NON_EXEC=$(find "${UNPACK_DIR}/scripts" -name "*.sh" ! -executable)

if [[ -z "$SCRIPTS_NON_EXEC" && ! -e "${UNPACK_DIR}/hooks" && ! -e "${UNPACK_DIR}/schemas" ]]; then
  pass "All unpacked scripts have executable permissions and zero legacy hooks/ or schemas/ exist"
else
  fail "Unpacked scripts/permissions or legacy hooks/schemas check failed: ${SCRIPTS_NON_EXEC}"
fi

# Test 9: Gitignore verification for dist/
echo "Test 9: Gitignore verification for dist/"
if git -C "$PLUGIN_ROOT" check-ignore -q "dist/agy-matt.tar.gz" 2>/dev/null || \
   grep -Eq '^[[:space:]]*dist/[[:space:]]*$' "${PLUGIN_ROOT}/.gitignore"; then
  pass "dist/ directory is properly ignored by .gitignore"
else
  fail "dist/ is not ignored in .gitignore"
fi

# Test 10: Default run without --output-dir builds to repo dist/
echo "Test 10: Default run builds to repo dist/"
REPO_DIST="${PLUGIN_ROOT}/dist"
rm -rf "$REPO_DIST"

DEFAULT_RUN_OUT=$("$PACKAGE_SCRIPT")
if [[ -f "${REPO_DIST}/agy-matt.tar.gz" && -f "${REPO_DIST}/agy-matt.tar.gz.sha256" ]]; then
  pass "Default invocation successfully created ${REPO_DIST}/agy-matt.tar.gz"
else
  fail "Default invocation failed to create ${REPO_DIST}/agy-matt.tar.gz"
fi

# Test 11: [ERR-PARITY-02] Abort on missing mandatory runtime asset in source workspace
echo "Test 11: [ERR-PARITY-02] Abort on missing mandatory runtime asset in source workspace"
MOCK_REPO="${TEST_TMP_DIR}/mock_bundle_repo"
mkdir -p "${MOCK_REPO}/scripts"
cp "${PACKAGE_SCRIPT}" "${MOCK_REPO}/scripts/package-bundle.sh"
chmod +x "${MOCK_REPO}/scripts/package-bundle.sh"

echo '{"name": "agy-matt"}' > "${MOCK_REPO}/plugin.json"
echo '{"hooks": []}' > "${MOCK_REPO}/hooks.json"
echo "# agy-matt" > "${MOCK_REPO}/README.md"
mkdir -p "${MOCK_REPO}/skills" "${MOCK_REPO}/agents" "${MOCK_REPO}/rules" "${MOCK_REPO}/templates"

ERR_DIST="${TEST_TMP_DIR}/err_dist_11"
set +e
ERR_OUT=$("${MOCK_REPO}/scripts/package-bundle.sh" --output-dir "$ERR_DIST" 2>&1)
ERR_EXIT=$?
set -e

if [[ "$ERR_EXIT" -ne 0 && "$ERR_OUT" =~ Error && ! "$ERR_OUT" =~ "Warning:" && ! "$ERR_OUT" =~ "SUCCESS" ]]; then
  pass "package-bundle.sh aborts with non-zero exit code on missing asset (icon.png) without success banner"
else
  fail "package-bundle.sh did not fail as expected on missing asset (exit: $ERR_EXIT, out: $ERR_OUT)"
fi

# Test 12: [ERR-PARITY-02] Abort on dangling or cyclic symlink in source workspace
echo "Test 12: [ERR-PARITY-02] Abort on dangling or cyclic symlink in source workspace"
ln -s "${MOCK_REPO}/nonexistent_target.png" "${MOCK_REPO}/icon.png"

ERR_DIST_12="${TEST_TMP_DIR}/err_dist_12"
set +e
ERR_OUT_12=$("${MOCK_REPO}/scripts/package-bundle.sh" --output-dir "$ERR_DIST_12" 2>&1)
ERR_EXIT_12=$?
set -e

rm -f "${MOCK_REPO}/icon.png"

if [[ "$ERR_EXIT_12" -ne 0 && "$ERR_OUT_12" =~ Error && ! "$ERR_OUT_12" =~ "Warning:" && ! "$ERR_OUT_12" =~ "SUCCESS" ]]; then
  pass "package-bundle.sh aborts with non-zero exit code on dangling symlink without success banner"
else
  fail "package-bundle.sh did not fail as expected on dangling symlink (exit: $ERR_EXIT_12, out: $ERR_OUT_12)"
fi

# Test 13: [ERR-PARITY-02] Abort on unwritable destination directory
echo "Test 13: [ERR-PARITY-02] Abort on unwritable destination directory"
echo "fake-icon" > "${MOCK_REPO}/icon.png"
UNWRITABLE_DIST="${TEST_TMP_DIR}/unwritable_dist"
mkdir -p "$UNWRITABLE_DIST"
chmod 555 "$UNWRITABLE_DIST"

set +e
ERR_OUT_13=$("${MOCK_REPO}/scripts/package-bundle.sh" --output-dir "$UNWRITABLE_DIST" 2>&1)
ERR_EXIT_13=$?
set -e
chmod 777 "$UNWRITABLE_DIST"

if [[ "$ERR_EXIT_13" -ne 0 && "$ERR_OUT_13" =~ (writable|Permission|denied|Error) && ! "$ERR_OUT_13" =~ "SUCCESS" ]]; then
  pass "package-bundle.sh aborts with non-zero exit code on unwritable destination directory"
else
  fail "package-bundle.sh did not fail as expected on unwritable destination (exit: $ERR_EXIT_13, out: $ERR_OUT_13)"
fi

# Test 14: [PARITY-03] Tarball bundles executable scripts/agy-matt and bytecode-free scripts/agy_matt package
echo "Test 14: [PARITY-03] Tarball bundles executable scripts/agy-matt and bytecode-free scripts/agy_matt package"
if [[ -x "${UNPACK_DIR}/scripts/agy-matt" && -f "${UNPACK_DIR}/scripts/agy_matt/__init__.py" && -f "${UNPACK_DIR}/scripts/agy_matt/cli.py" ]]; then
  pass "Unpacked tarball includes executable scripts/agy-matt (+x) and scripts/agy_matt/*.py"
else
  fail "Unpacked tarball missing executable scripts/agy-matt or scripts/agy_matt/*.py"
fi

MOCK_P3_REPO="${TEST_TMP_DIR}/mock_p3_repo"
mkdir -p "${MOCK_P3_REPO}/scripts/agy_matt/__pycache__" "${MOCK_P3_REPO}/scripts/internal/__pycache__"
cp "${PACKAGE_SCRIPT}" "${MOCK_P3_REPO}/scripts/package-bundle.sh"
chmod +x "${MOCK_P3_REPO}/scripts/package-bundle.sh"
echo '{"name": "agy-matt"}' > "${MOCK_P3_REPO}/plugin.json"
echo '{"hooks": []}' > "${MOCK_P3_REPO}/hooks.json"
echo "fake-icon" > "${MOCK_P3_REPO}/icon.png"
echo "# agy-matt" > "${MOCK_P3_REPO}/README.md"
mkdir -p "${MOCK_P3_REPO}/skills" "${MOCK_P3_REPO}/agents" "${MOCK_P3_REPO}/rules" "${MOCK_P3_REPO}/templates"
printf '#!/usr/bin/env python3\nprint("ok")\n' > "${MOCK_P3_REPO}/scripts/agy-matt"
chmod 644 "${MOCK_P3_REPO}/scripts/agy-matt"
echo "" > "${MOCK_P3_REPO}/scripts/agy_matt/__init__.py"
echo "def main(): return 0" > "${MOCK_P3_REPO}/scripts/agy_matt/cli.py"
touch "${MOCK_P3_REPO}/scripts/agy_matt/__pycache__/cli.cpython-310.pyc"
touch "${MOCK_P3_REPO}/scripts/agy_matt/stale.pyc"
touch "${MOCK_P3_REPO}/scripts/internal/__pycache__/old.cpython-310.pyc"
touch "${MOCK_P3_REPO}/scripts/internal/old.pyc"

P3_DIST="${TEST_TMP_DIR}/p3_dist"
"${MOCK_P3_REPO}/scripts/package-bundle.sh" --output-dir "$P3_DIST" >/dev/null
P3_UNPACK="${TEST_TMP_DIR}/p3_unpack"
mkdir -p "$P3_UNPACK"
tar -xzf "${P3_DIST}/agy-matt.tar.gz" -C "$P3_UNPACK"

P3_LEAKS=$(find "${P3_UNPACK}/scripts" \( -type d -name "__pycache__" -o -type f -name "*.pyc" \) | wc -l)
if [[ -x "${P3_UNPACK}/scripts/agy-matt" && -f "${P3_UNPACK}/scripts/agy_matt/cli.py" && "$P3_LEAKS" -eq 0 ]]; then
  pass "package-bundle.sh stripped all __pycache__/*.pyc across scripts/agy_matt and scripts/internal while enforcing +x on scripts/agy-matt"
else
  fail "package-bundle.sh parity check failed (leaks=${P3_LEAKS})"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0
