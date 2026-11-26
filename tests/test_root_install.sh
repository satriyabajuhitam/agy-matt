#!/usr/bin/env bash
# ==============================================================================
# tests/test_root_install.sh
# Behavioral test suite for root install.sh (ADR 0012, Track 46 Issue 04)
# Verifies 11-asset bundle parity, cache cleaning, and mode switching.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ROOT_INSTALL="${PLUGIN_ROOT}/install.sh"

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

TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/root-install-test-XXXXXX")
cleanup() {
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

echo "============================================================"
echo "Running Behavioral Tests: install.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script existence, executable permissions, and shebang
echo "Test 1: Script existence, executable permissions, and shebang"
if [[ -f "$ROOT_INSTALL" ]]; then
  pass "install.sh exists"
else
  fail "install.sh does not exist"
fi

if [[ -x "$ROOT_INSTALL" ]]; then
  pass "install.sh is executable (+x)"
else
  fail "install.sh is not executable"
fi

FIRST_LINE=$(head -n 1 "$ROOT_INSTALL")
if [[ "$FIRST_LINE" == "#!/usr/bin/env bash" ]]; then
  pass "install.sh has '#!/usr/bin/env bash' shebang"
else
  fail "install.sh has invalid shebang: $FIRST_LINE"
fi

# Test 2: CLI help flags
echo "Test 2: CLI help flags"
HELP_OUT=$("$ROOT_INSTALL" --help)
if echo "$HELP_OUT" | grep -q "Usage: ./install.sh"; then
  pass "--help displays usage message"
else
  fail "--help did not output expected usage"
fi

H_OUT=$("$ROOT_INSTALL" -h)
if echo "$H_OUT" | grep -q "Usage: ./install.sh"; then
  pass "-h displays usage message"
else
  fail "-h did not output expected usage"
fi

# Test 3: [PARITY-01] 11-asset copy mode deployment with cache purging and permissions
echo "Test 3: [PARITY-01] 11-asset copy mode deployment with cache purging and permissions"
MOCK_SRC="${TEST_TMP_DIR}/mock_plugin_source"
mkdir -p "${MOCK_SRC}"

# Copy install.sh to mock source
cp "${ROOT_INSTALL}" "${MOCK_SRC}/install.sh"
chmod +x "${MOCK_SRC}/install.sh"

# Populate 11 runtime assets in mock source
echo '{"name": "agy-matt"}' > "${MOCK_SRC}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC}/hooks.json"
echo "fake-icon-data" > "${MOCK_SRC}/icon.png"
echo "# agy-matt" > "${MOCK_SRC}/README.md"
mkdir -p "${MOCK_SRC}/skills/tdd" && echo "# skill" > "${MOCK_SRC}/skills/tdd/SKILL.md"
mkdir -p "${MOCK_SRC}/agents" && echo "# agent" > "${MOCK_SRC}/agents/spec-implementer.md"
mkdir -p "${MOCK_SRC}/rules" && echo "# rule" > "${MOCK_SRC}/rules/AGENTS.md"
mkdir -p "${MOCK_SRC}/scripts/internal" && echo '#!/bin/bash' > "${MOCK_SRC}/scripts/adaptive-gate.sh"
mkdir -p "${MOCK_SRC}/hooks" && echo '#!/bin/bash' > "${MOCK_SRC}/hooks/research-cache.sh"
mkdir -p "${MOCK_SRC}/templates" && echo "{}" > "${MOCK_SRC}/templates/template.json"
mkdir -p "${MOCK_SRC}/schemas" && echo "{}" > "${MOCK_SRC}/schemas/schema.json"

# Populate authoring and blacklisted artifacts
mkdir -p "${MOCK_SRC}/tests" && touch "${MOCK_SRC}/tests/dummy_test.sh"
mkdir -p "${MOCK_SRC}/evals" && touch "${MOCK_SRC}/evals/case.json"
mkdir -p "${MOCK_SRC}/docs" && touch "${MOCK_SRC}/docs/manual.md"
mkdir -p "${MOCK_SRC}/.git" && touch "${MOCK_SRC}/.git/config"
mkdir -p "${MOCK_SRC}/.scratch" && touch "${MOCK_SRC}/.scratch/notes.md"
mkdir -p "${MOCK_SRC}/.agents" && touch "${MOCK_SRC}/.agents/local.json"
touch "${MOCK_SRC}/PROJECT_STATE.md"
touch "${MOCK_SRC}/ARCHITECTURE.md"
touch "${MOCK_SRC}/CODING_STANDARDS.md"
touch "${MOCK_SRC}/GLOSSARY.md"

# Populate dirty cache files
mkdir -p "${MOCK_SRC}/scripts/internal/__pycache__"
touch "${MOCK_SRC}/scripts/internal/__pycache__/compiled.cpython-310.pyc"
touch "${MOCK_SRC}/scripts/internal/stale.pyc"
touch "${MOCK_SRC}/skills/.DS_Store"
touch "${MOCK_SRC}/rules/Thumbs.db"
touch "${MOCK_SRC}/agents/.spec-implementer.md.swp"

TARGET_PROJ="${TEST_TMP_DIR}/target_project"
mkdir -p "${TARGET_PROJ}"

# Execute install.sh with --copy and --project
"${MOCK_SRC}/install.sh" --copy --project "${TARGET_PROJ}" >/dev/null

INSTALLED_PLUGIN="${TARGET_PROJ}/.agents/plugins/agy-matt"

if [[ -d "${INSTALLED_PLUGIN}" && ! -L "${INSTALLED_PLUGIN}" ]]; then
  pass "Target plugin is a physical directory in copy mode"
else
  fail "Target plugin is not a physical directory"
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
  if [[ ! -e "${INSTALLED_PLUGIN}/${asset}" ]]; then
    MISSING_CANONICAL+=("${asset}")
  fi
done

if [[ ${#MISSING_CANONICAL[@]} -eq 0 ]]; then
  pass "All 11 canonical runtime assets deployed in copy mode"
else
  fail "Missing canonical runtime assets in copy mode: ${MISSING_CANONICAL[*]}"
fi

AUTHORING_ARTIFACTS=(
  "tests"
  "evals"
  "docs"
  ".git"
  ".scratch"
  ".agents"
  "PROJECT_STATE.md"
  "ARCHITECTURE.md"
  "CODING_STANDARDS.md"
  "GLOSSARY.md"
)

LEAKED_AUTHORING=()
for artifact in "${AUTHORING_ARTIFACTS[@]}"; do
  if [[ -e "${INSTALLED_PLUGIN}/${artifact}" ]]; then
    LEAKED_AUTHORING+=("${artifact}")
  fi
done

if [[ ${#LEAKED_AUTHORING[@]} -eq 0 ]]; then
  pass "Zero authoring directories or root state files leaked into installed copy"
else
  fail "Leaked authoring artifacts in copy mode: ${LEAKED_AUTHORING[*]}"
fi

# Check bytecode and OS temp cache sanitization
PYCACHE_LEAKS=$(find "${INSTALLED_PLUGIN}" -type d -name "__pycache__" | wc -l)
PYC_LEAKS=$(find "${INSTALLED_PLUGIN}" -type f -name "*.pyc" | wc -l)
DS_STORE_LEAKS=$(find "${INSTALLED_PLUGIN}" -type f -name ".DS_Store" | wc -l)
THUMBS_LEAKS=$(find "${INSTALLED_PLUGIN}" -type f -name "Thumbs.db" | wc -l)
SWP_LEAKS=$(find "${INSTALLED_PLUGIN}" -type f -name "*.swp" | wc -l)

TOTAL_CACHE_LEAKS=$((PYCACHE_LEAKS + PYC_LEAKS + DS_STORE_LEAKS + THUMBS_LEAKS + SWP_LEAKS))
if [[ "${TOTAL_CACHE_LEAKS}" -eq 0 ]]; then
  pass "All __pycache__, *.pyc, .DS_Store, Thumbs.db, and *.swp cleanly purged"
else
  fail "Found cache leaks: __pycache__=${PYCACHE_LEAKS}, *.pyc=${PYC_LEAKS}, .DS_Store=${DS_STORE_LEAKS}, Thumbs.db=${THUMBS_LEAKS}, *.swp=${SWP_LEAKS}"
fi

# Check executable permissions
if [[ -x "${INSTALLED_PLUGIN}/scripts/adaptive-gate.sh" && -x "${INSTALLED_PLUGIN}/hooks/research-cache.sh" ]]; then
  pass "Executable (+x) permissions enforced on scripts/ and hooks/"
else
  fail "Executable permissions missing on installed scripts or hooks"
fi

# Test 4: [EDGE-PARITY-01] Preservation of default symlink mode and idempotent overwrite
echo "Test 4: [EDGE-PARITY-01] Preservation of default symlink mode and idempotent overwrite"
EDGE_PROJ="${TEST_TMP_DIR}/edge_proj"
mkdir -p "${EDGE_PROJ}/.agents/plugins/agy-matt/scripts/internal/__pycache__"
touch "${EDGE_PROJ}/.agents/plugins/agy-matt/scripts/internal/__pycache__/stale.pyc"

# Run install.sh with --copy to overwrite existing dirty installation
"${MOCK_SRC}/install.sh" --copy --project "${EDGE_PROJ}" >/dev/null

EDGE_PLUGIN="${EDGE_PROJ}/.agents/plugins/agy-matt"
if [[ -f "${EDGE_PLUGIN}/plugin.json" && ! -f "${EDGE_PLUGIN}/scripts/internal/__pycache__/stale.pyc" ]]; then
  pass "--copy cleanly replaces prior installation and strips stale bytecode"
else
  fail "--copy failed to clean stale installation or purge stale .pyc"
fi

# Now re-invoke without mode flags (defaulting to --symlink)
"${MOCK_SRC}/install.sh" --project "${EDGE_PROJ}" >/dev/null

if [[ -L "${EDGE_PLUGIN}" ]]; then
  SYMLINK_TARGET=$(readlink "${EDGE_PLUGIN}")
  if [[ "${SYMLINK_TARGET}" == "${MOCK_SRC}" ]]; then
    pass "Default invocation replaced directory with symlink pointing to source directory"
  else
    fail "Symlink target mismatch: got '${SYMLINK_TARGET}', expected '${MOCK_SRC}'"
  fi
else
  fail "Default invocation did not create a symlink"
fi

# Verify source directory was not mutated or destroyed
if [[ -f "${MOCK_SRC}/plugin.json" && -f "${MOCK_SRC}/PROJECT_STATE.md" ]]; then
  pass "Source directory remained untouched during symlink transition"
else
  fail "Source directory was unexpectedly modified or corrupted"
fi

# Test 5: Global default installation mode using isolated HOME
echo "Test 5: Global default installation mode using isolated HOME"
FAKE_HOME="${TEST_TMP_DIR}/fake_home"
mkdir -p "${FAKE_HOME}"

HOME="${FAKE_HOME}" "${MOCK_SRC}/install.sh" >/dev/null

GLOBAL_PLUGIN="${FAKE_HOME}/.gemini/config/plugins/agy-matt"
if [[ -L "${GLOBAL_PLUGIN}" ]]; then
  pass "Global default invocation created symlink in ~/.gemini/config/plugins/agy-matt"
else
  fail "Global default invocation failed to create symlink at ${GLOBAL_PLUGIN}"
fi

# Test 6: [ERR-PARITY-02] install.sh --copy aborts on missing mandatory runtime asset
echo "Test 6: [ERR-PARITY-02] install.sh --copy aborts on missing mandatory runtime asset"
MOCK_SRC_ERR="${TEST_TMP_DIR}/mock_src_err"
mkdir -p "${MOCK_SRC_ERR}"
cp "${ROOT_INSTALL}" "${MOCK_SRC_ERR}/install.sh"
chmod +x "${MOCK_SRC_ERR}/install.sh"
echo '{"name": "agy-matt"}' > "${MOCK_SRC_ERR}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC_ERR}/hooks.json"
echo "# agy-matt" > "${MOCK_SRC_ERR}/README.md"
mkdir -p "${MOCK_SRC_ERR}/skills" "${MOCK_SRC_ERR}/agents" "${MOCK_SRC_ERR}/rules" "${MOCK_SRC_ERR}/scripts" "${MOCK_SRC_ERR}/hooks" "${MOCK_SRC_ERR}/templates" "${MOCK_SRC_ERR}/schemas"

TARGET_ERR="${TEST_TMP_DIR}/target_err_6"
mkdir -p "${TARGET_ERR}"
set +e
ERR_OUT_6=$("${MOCK_SRC_ERR}/install.sh" --copy --project "${TARGET_ERR}" 2>&1)
ERR_EXIT_6=$?
set -e

if [[ "$ERR_EXIT_6" -ne 0 && "$ERR_OUT_6" =~ (Error|missing|not found) && ! "$ERR_OUT_6" =~ "Installation Complete!" ]]; then
  pass "install.sh --copy aborts with non-zero exit code on missing asset without completion banner"
else
  fail "install.sh --copy did not fail as expected on missing asset (exit: $ERR_EXIT_6, out: $ERR_OUT_6)"
fi

# Test 7: [ERR-PARITY-02] install.sh --copy aborts on dangling or cyclic symlink
echo "Test 7: [ERR-PARITY-02] install.sh --copy aborts on dangling or cyclic symlink"
ln -s "${MOCK_SRC_ERR}/nonexistent_target.png" "${MOCK_SRC_ERR}/icon.png"

TARGET_ERR_7="${TEST_TMP_DIR}/target_err_7"
mkdir -p "${TARGET_ERR_7}"
set +e
ERR_OUT_7=$("${MOCK_SRC_ERR}/install.sh" --copy --project "${TARGET_ERR_7}" 2>&1)
ERR_EXIT_7=$?
set -e
rm -f "${MOCK_SRC_ERR}/icon.png"

if [[ "$ERR_EXIT_7" -ne 0 && "$ERR_OUT_7" =~ (Error|symlink|broken|cyclic|missing|not found) && ! "$ERR_OUT_7" =~ "Installation Complete!" ]]; then
  pass "install.sh --copy aborts with non-zero exit code on dangling symlink without completion banner"
else
  fail "install.sh --copy did not fail as expected on dangling symlink (exit: $ERR_EXIT_7, out: $ERR_OUT_7)"
fi

# Test 8: [ERR-PARITY-02] install.sh --copy aborts on unwritable destination directory
echo "Test 8: [ERR-PARITY-02] install.sh --copy aborts on unwritable destination directory"
echo "fake-icon" > "${MOCK_SRC_ERR}/icon.png"
UNWRITABLE_PROJ="${TEST_TMP_DIR}/unwritable_proj"
mkdir -p "${UNWRITABLE_PROJ}/.agents/plugins"
chmod 555 "${UNWRITABLE_PROJ}/.agents/plugins"

set +e
ERR_OUT_8=$("${MOCK_SRC_ERR}/install.sh" --copy --project "${UNWRITABLE_PROJ}" 2>&1)
ERR_EXIT_8=$?
set -e
chmod 777 "${UNWRITABLE_PROJ}/.agents/plugins"

if [[ "$ERR_EXIT_8" -ne 0 && "$ERR_OUT_8" =~ (Error|writable|Permission|denied) && ! "$ERR_OUT_8" =~ "Installation Complete!" ]]; then
  pass "install.sh --copy aborts with non-zero exit code on unwritable destination directory"
else
  fail "install.sh --copy did not fail as expected on unwritable destination (exit: $ERR_EXIT_8, out: $ERR_OUT_8)"
fi

# Test 9: [PARITY-03] Copy mode deploys executable scripts/agy-matt and bytecode-free scripts/agy_matt package
echo "Test 9: [PARITY-03] Copy mode deploys executable scripts/agy-matt and bytecode-free scripts/agy_matt package"
MOCK_SRC_P3="${TEST_TMP_DIR}/mock_src_parity03"
mkdir -p "${MOCK_SRC_P3}"
cp "${ROOT_INSTALL}" "${MOCK_SRC_P3}/install.sh"
chmod +x "${MOCK_SRC_P3}/install.sh"
echo '{"name": "agy-matt"}' > "${MOCK_SRC_P3}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC_P3}/hooks.json"
echo "fake-icon-data" > "${MOCK_SRC_P3}/icon.png"
echo "# agy-matt" > "${MOCK_SRC_P3}/README.md"
mkdir -p "${MOCK_SRC_P3}/skills/tdd" && echo "# skill" > "${MOCK_SRC_P3}/skills/tdd/SKILL.md"
mkdir -p "${MOCK_SRC_P3}/agents" && echo "# agent" > "${MOCK_SRC_P3}/agents/spec-implementer.md"
mkdir -p "${MOCK_SRC_P3}/rules" && echo "# rule" > "${MOCK_SRC_P3}/rules/AGENTS.md"
mkdir -p "${MOCK_SRC_P3}/hooks" && echo '#!/bin/bash' > "${MOCK_SRC_P3}/hooks/research-cache.sh"
mkdir -p "${MOCK_SRC_P3}/templates" && echo "{}" > "${MOCK_SRC_P3}/templates/template.json"
mkdir -p "${MOCK_SRC_P3}/schemas" && echo "{}" > "${MOCK_SRC_P3}/schemas/schema.json"
mkdir -p "${MOCK_SRC_P3}/scripts/agy_matt/__pycache__" "${MOCK_SRC_P3}/scripts/internal/__pycache__"
printf '#!/usr/bin/env python3\nprint("ok")\n' > "${MOCK_SRC_P3}/scripts/agy-matt"
chmod 644 "${MOCK_SRC_P3}/scripts/agy-matt"
echo "" > "${MOCK_SRC_P3}/scripts/agy_matt/__init__.py"
echo "def main(): return 0" > "${MOCK_SRC_P3}/scripts/agy_matt/cli.py"
touch "${MOCK_SRC_P3}/scripts/agy_matt/__pycache__/cli.cpython-310.pyc"
touch "${MOCK_SRC_P3}/scripts/agy_matt/stale.pyc"
touch "${MOCK_SRC_P3}/scripts/internal/__pycache__/legacy.cpython-310.pyc"
touch "${MOCK_SRC_P3}/scripts/internal/legacy.pyc"

PROJ_P3="${TEST_TMP_DIR}/proj_parity03"
mkdir -p "${PROJ_P3}"
"${MOCK_SRC_P3}/install.sh" --copy --project "${PROJ_P3}" >/dev/null
INST_P3="${PROJ_P3}/.agents/plugins/agy-matt"

if [[ -f "${INST_P3}/scripts/agy-matt" && -x "${INST_P3}/scripts/agy-matt" && -f "${INST_P3}/scripts/agy_matt/cli.py" ]]; then
  pass "scripts/agy-matt (+x) and scripts/agy_matt/*.py deployed in copy mode"
else
  fail "scripts/agy-matt (+x) or scripts/agy_matt/*.py missing after copy mode"
fi

P3_PYCACHE_LEAKS=$(find "${INST_P3}/scripts" -type d -name "__pycache__" | wc -l)
P3_PYC_LEAKS=$(find "${INST_P3}/scripts" -type f -name "*.pyc" | wc -l)
if [[ "$P3_PYCACHE_LEAKS" -eq 0 && "$P3_PYC_LEAKS" -eq 0 ]]; then
  pass "Zero __pycache__ or *.pyc artifacts remain anywhere inside scripts/"
else
  fail "Found bytecode leaks inside scripts/: __pycache__=${P3_PYCACHE_LEAKS}, *.pyc=${P3_PYC_LEAKS}"
fi

# Test 10: [CLI-03] Global install creates/refreshes ~/.local/bin/agy-matt symlink with non-fatal fallback
echo "Test 10: [CLI-03] Global install creates/refreshes ~/.local/bin/agy-matt symlink with non-fatal fallback"
FAKE_HOME_CLI="${TEST_TMP_DIR}/fake_home_cli"
mkdir -p "${FAKE_HOME_CLI}/.local/bin"
ln -s "/tmp/stale-old-agy-matt" "${FAKE_HOME_CLI}/.local/bin/agy-matt"

HOME="${FAKE_HOME_CLI}" "${MOCK_SRC_P3}/install.sh" --global >/dev/null
CLI_LINK="${FAKE_HOME_CLI}/.local/bin/agy-matt"
EXPECTED_CLI_TARGET="${FAKE_HOME_CLI}/.gemini/config/plugins/agy-matt/scripts/agy-matt"
if [[ -L "${CLI_LINK}" && "$(readlink "${CLI_LINK}")" == "${EXPECTED_CLI_TARGET}" ]]; then
  pass "Global --symlink install created/refreshed ~/.local/bin/agy-matt -> <global-plugin-dir>/scripts/agy-matt"
else
  fail "Global --symlink install failed to create/refresh ~/.local/bin/agy-matt (link=$(readlink "${CLI_LINK}" 2>/dev/null || echo missing))"
fi

# Also test global --copy mode creates executable symlink
FAKE_HOME_COPY="${TEST_TMP_DIR}/fake_home_cli_copy"
mkdir -p "${FAKE_HOME_COPY}"
HOME="${FAKE_HOME_COPY}" "${MOCK_SRC_P3}/install.sh" --global --copy >/dev/null
CLI_LINK_COPY="${FAKE_HOME_COPY}/.local/bin/agy-matt"
EXPECTED_COPY_TARGET="${FAKE_HOME_COPY}/.gemini/config/plugins/agy-matt/scripts/agy-matt"
if [[ -L "${CLI_LINK_COPY}" && "$(readlink "${CLI_LINK_COPY}")" == "${EXPECTED_COPY_TARGET}" && -x "${CLI_LINK_COPY}" ]]; then
  pass "Global --copy install created executable ~/.local/bin/agy-matt symlink"
else
  fail "Global --copy install failed to create executable ~/.local/bin/agy-matt symlink"
fi

# Unwritable ~/.local/bin (chmod 555) emits non-fatal stderr PATH advisory and exits 0
FAKE_HOME_RO="${TEST_TMP_DIR}/fake_home_cli_ro"
mkdir -p "${FAKE_HOME_RO}/.local/bin"
chmod 555 "${FAKE_HOME_RO}/.local/bin"
set +e
RO_ERR=$(HOME="${FAKE_HOME_RO}" "${MOCK_SRC_P3}/install.sh" --global 2>&1 >/dev/null)
RO_EXIT=$?
set -e
chmod 755 "${FAKE_HOME_RO}/.local/bin"

if [[ "$RO_EXIT" -eq 0 && -L "${FAKE_HOME_RO}/.gemini/config/plugins/agy-matt" && "$RO_ERR" =~ PATH ]]; then
  pass "Read-only ~/.local/bin emitted non-fatal stderr PATH advisory and exited 0"
else
  fail "Read-only ~/.local/bin fallback failed (exit=${RO_EXIT}, err=${RO_ERR})"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0
