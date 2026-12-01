#!/usr/bin/env bash
# ==============================================================================
# tests/test_root_install.sh
# Behavioral test suite for root install.sh and uninstall.sh
# Covers [WS-DIST-01], [CLI-03], [WS-DIST-02], [ERR-WS-DIST-01],
# [EDGE-WS-DIST-01], [EDGE-PARITY-01], [ERR-PARITY-02], and [PARITY-03].
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ROOT_INSTALL="${PLUGIN_ROOT}/install.sh"
ROOT_UNINSTALL="${PLUGIN_ROOT}/uninstall.sh"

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
  chmod -R u+rwx "${TEST_TMP_DIR}" 2>/dev/null || true
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

echo "============================================================"
echo "Running Behavioral Tests: install.sh & uninstall.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# ------------------------------------------------------------------------------
# Test 1: Script existence, executable permissions, shebang, and syntax
# ------------------------------------------------------------------------------
echo "Test 1: Script existence, executable permissions, shebang, and help flags"
for script_path in "$ROOT_INSTALL" "$ROOT_UNINSTALL"; do
  script_name="$(basename "$script_path")"
  if [[ -f "$script_path" && -x "$script_path" ]]; then
    pass "${script_name} exists and is executable (+x)"
  else
    fail "${script_name} missing or not executable"
  fi

  first_line=$(head -n 1 "$script_path")
  if [[ "$first_line" == "#!/usr/bin/env bash" ]]; then
    pass "${script_name} has '#!/usr/bin/env bash' shebang"
  else
    fail "${script_name} has invalid shebang: ${first_line}"
  fi
done

HELP_INSTALL=$("$ROOT_INSTALL" --help)
if echo "$HELP_INSTALL" | grep -q "Usage: ./install.sh" && ! echo "$HELP_INSTALL" | grep -q -- "--global"; then
  pass "install.sh --help shows workspace-scoped usage without --global"
else
  fail "install.sh --help usage unexpected: ${HELP_INSTALL}"
fi

HELP_UNINSTALL=$("$ROOT_UNINSTALL" --help)
if echo "$HELP_UNINSTALL" | grep -q "Usage: ./uninstall.sh" && echo "$HELP_UNINSTALL" | grep -q -- "--purge-global" && ! echo "$HELP_UNINSTALL" | grep -q -- "--global"; then
  pass "uninstall.sh --help shows workspace-scoped usage with --purge-global and without --global"
else
  fail "uninstall.sh --help usage unexpected: ${HELP_UNINSTALL}"
fi

# ------------------------------------------------------------------------------
# Shared Mock Source Builder (9 runtime assets + authoring files + dirty caches)
# ------------------------------------------------------------------------------
MOCK_SRC="${TEST_TMP_DIR}/mock_plugin_source"
mkdir -p "${MOCK_SRC}"
cp "${ROOT_INSTALL}" "${MOCK_SRC}/install.sh"
cp "${ROOT_UNINSTALL}" "${MOCK_SRC}/uninstall.sh"
chmod +x "${MOCK_SRC}/install.sh" "${MOCK_SRC}/uninstall.sh"

echo '{"name": "agy-matt"}' > "${MOCK_SRC}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC}/hooks.json"
echo "fake-icon-data" > "${MOCK_SRC}/icon.png"
echo "# agy-matt" > "${MOCK_SRC}/README.md"
mkdir -p "${MOCK_SRC}/skills/tdd" && echo "# skill" > "${MOCK_SRC}/skills/tdd/SKILL.md"
mkdir -p "${MOCK_SRC}/agents" && echo "# agent" > "${MOCK_SRC}/agents/spec-implementer.md"
mkdir -p "${MOCK_SRC}/rules" && echo "# rule" > "${MOCK_SRC}/rules/AGENTS.md"
mkdir -p "${MOCK_SRC}/scripts/agy_matt/__pycache__" "${MOCK_SRC}/scripts/internal/__pycache__"
printf '#!/usr/bin/env python3\nprint("ok")\n' > "${MOCK_SRC}/scripts/agy-matt"
chmod 644 "${MOCK_SRC}/scripts/agy-matt"
echo "" > "${MOCK_SRC}/scripts/agy_matt/__init__.py"
echo "def main(): return 0" > "${MOCK_SRC}/scripts/agy_matt/cli.py"
echo '#!/bin/bash' > "${MOCK_SRC}/scripts/adaptive-gate.sh"
chmod 644 "${MOCK_SRC}/scripts/adaptive-gate.sh"
mkdir -p "${MOCK_SRC}/templates" && echo "{}" > "${MOCK_SRC}/templates/template.json"

# Authoring and blacklisted artifacts
mkdir -p "${MOCK_SRC}/tests" && touch "${MOCK_SRC}/tests/dummy_test.sh"
mkdir -p "${MOCK_SRC}/evals" && touch "${MOCK_SRC}/evals/case.json"
mkdir -p "${MOCK_SRC}/docs" && touch "${MOCK_SRC}/docs/manual.md"
mkdir -p "${MOCK_SRC}/.git" && touch "${MOCK_SRC}/.git/config"
mkdir -p "${MOCK_SRC}/.scratch" && touch "${MOCK_SRC}/.scratch/notes.md"
mkdir -p "${MOCK_SRC}/.agents" && touch "${MOCK_SRC}/.agents/local.json"
touch "${MOCK_SRC}/PROJECT_STATE.md" "${MOCK_SRC}/ARCHITECTURE.md" "${MOCK_SRC}/CODING_STANDARDS.md" "${MOCK_SRC}/GLOSSARY.md"

# Dirty cache files
touch "${MOCK_SRC}/scripts/agy_matt/__pycache__/cli.cpython-310.pyc"
touch "${MOCK_SRC}/scripts/agy_matt/stale.pyc"
touch "${MOCK_SRC}/scripts/internal/__pycache__/compiled.cpython-310.pyc"
touch "${MOCK_SRC}/scripts/internal/stale.pyc"
touch "${MOCK_SRC}/skills/.DS_Store"
touch "${MOCK_SRC}/rules/Thumbs.db"
touch "${MOCK_SRC}/agents/.spec-implementer.md.swp"

CANONICAL_9_ASSETS=(
  "plugin.json"
  "hooks.json"
  "icon.png"
  "README.md"
  "skills"
  "agents"
  "rules"
  "scripts"
  "templates"
)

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
  "hooks"
  "schemas"
)

assert_clean_9_asset_bundle() {
  local installed_plugin="$1"
  local label="$2"

  if [[ -d "${installed_plugin}" && ! -L "${installed_plugin}" ]]; then
    pass "${label}: target is a standalone physical directory"
  else
    fail "${label}: target is missing or is a symlink (${installed_plugin})"
    return
  fi

  local missing=()
  for asset in "${CANONICAL_9_ASSETS[@]}"; do
    if [[ ! -e "${installed_plugin}/${asset}" ]]; then
      missing+=("${asset}")
    fi
  done
  if [[ ${#missing[@]} -eq 0 ]]; then
    pass "${label}: all 9 canonical runtime assets deployed"
  else
    fail "${label}: missing canonical assets: ${missing[*]}"
  fi

  local leaked=()
  for artifact in "${AUTHORING_ARTIFACTS[@]}"; do
    if [[ -e "${installed_plugin}/${artifact}" ]]; then
      leaked+=("${artifact}")
    fi
  done
  if [[ ${#leaked[@]} -eq 0 ]]; then
    pass "${label}: zero authoring directories, legacy hooks/schemas, or state files leaked"
  else
    fail "${label}: leaked authoring or legacy artifacts: ${leaked[*]}"
  fi

  local cache_leaks
  cache_leaks=$(find "${installed_plugin}" \( -type d -name "__pycache__" -o -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) \) | wc -l)
  if [[ "${cache_leaks}" -eq 0 ]]; then
    pass "${label}: zero __pycache__, *.pyc, .DS_Store, Thumbs.db, or *.swp artifacts"
  else
    fail "${label}: found ${cache_leaks} cache leaks"
  fi

  if [[ -x "${installed_plugin}/scripts/agy-matt" && -x "${installed_plugin}/scripts/adaptive-gate.sh" && -f "${installed_plugin}/scripts/agy_matt/cli.py" ]]; then
    pass "${label}: executable (+x) permissions on scripts/agy-matt, scripts/ and agy_matt/*.py intact"
  else
    fail "${label}: executable permissions or scripts/agy_matt/*.py missing"
  fi
}

# ------------------------------------------------------------------------------
# Test 2: [WS-DIST-01] & [CLI-03] Workspace-scoped defaults and zero global artifacts
# ------------------------------------------------------------------------------
echo "Test 2: [WS-DIST-01] & [CLI-03] Workspace-scoped defaults and zero global artifacts"
HOME_WS1="${TEST_TMP_DIR}/home_ws1"
mkdir -p "${HOME_WS1}"
PROJ_CWD="${TEST_TMP_DIR}/proj_cwd"
mkdir -p "${PROJ_CWD}"

# Invoke install.sh from inside target consumer project with NO flags
(cd "${PROJ_CWD}" && HOME="${HOME_WS1}" "${MOCK_SRC}/install.sh" >/dev/null)
assert_clean_9_asset_bundle "${PROJ_CWD}/.agents/plugins/agy-matt" "install.sh default cwd"

if [[ ! -e "${HOME_WS1}/.gemini/config/plugins" && ! -e "${HOME_WS1}/.local/bin" ]]; then
  pass "[WS-DIST-01] default install.sh created zero files under ~/.gemini/config/plugins or ~/.local/bin"
else
  fail "[WS-DIST-01] default install.sh unexpectedly wrote into HOME (${HOME_WS1})"
fi

# Invoke install.sh --project <dir> (default MODE="copy")
PROJ_FLAG="${TEST_TMP_DIR}/proj_flag"
mkdir -p "${PROJ_FLAG}"
INSTALL_BANNER_OUT=$(HOME="${HOME_WS1}" "${MOCK_SRC}/install.sh" --project "${PROJ_FLAG}")
assert_clean_9_asset_bundle "${PROJ_FLAG}/.agents/plugins/agy-matt" "install.sh --project"
if echo "${INSTALL_BANNER_OUT}" | grep -q "1 Standalone Skills" && \
   echo "${INSTALL_BANNER_OUT}" | grep -q "1 Dedicated Subagents" && \
   ! echo "${INSTALL_BANNER_OUT}" | grep -qiE "25 Standalone Skills|7 rules|prompt-engineering-discipline"; then
  pass "[PARITY-05] install.sh prints dynamic skill/agent/rule counts with zero hardcoded banners"
else
  fail "[PARITY-05] install.sh printed hardcoded count or legacy rule banner: ${INSTALL_BANNER_OUT}"
fi

if [[ ! -e "${HOME_WS1}/.gemini/config/plugins" && ! -e "${HOME_WS1}/.local/bin" ]]; then
  pass "[WS-DIST-01] install.sh --project created zero files under ~/.gemini/config/plugins or ~/.local/bin"
else
  fail "[WS-DIST-01] install.sh --project unexpectedly wrote into HOME"
fi

# Invoke uninstall.sh from inside proj_cwd (no flags) and with --project for proj_flag
(cd "${PROJ_CWD}" && HOME="${HOME_WS1}" "${MOCK_SRC}/uninstall.sh" >/dev/null)
if [[ ! -e "${PROJ_CWD}/.agents/plugins/agy-matt" ]]; then
  pass "[WS-DIST-01] default uninstall.sh removed <cwd>/.agents/plugins/agy-matt"
else
  fail "[WS-DIST-01] default uninstall.sh did not remove <cwd>/.agents/plugins/agy-matt"
fi

HOME="${HOME_WS1}" "${MOCK_SRC}/uninstall.sh" --project "${PROJ_FLAG}" >/dev/null
if [[ ! -e "${PROJ_FLAG}/.agents/plugins/agy-matt" ]]; then
  pass "[WS-DIST-01] uninstall.sh --project removed <dir>/.agents/plugins/agy-matt"
else
  fail "[WS-DIST-01] uninstall.sh --project did not remove <dir>/.agents/plugins/agy-matt"
fi

# ------------------------------------------------------------------------------
# Test 3: [WS-DIST-02] Explicit uninstall.sh --purge-global preserves active projects
# ------------------------------------------------------------------------------
echo "Test 3: [WS-DIST-02] Explicit uninstall.sh --purge-global removes legacy global artifacts cleanly"
HOME_PURGE="${TEST_TMP_DIR}/home_purge"
mkdir -p "${HOME_PURGE}/.gemini/config/plugins/agy-matt/scripts" "${HOME_PURGE}/.local/bin"
touch "${HOME_PURGE}/.gemini/config/plugins/agy-matt/plugin.json"
ln -s "${HOME_PURGE}/.gemini/config/plugins/agy-matt/scripts/agy-matt" "${HOME_PURGE}/.local/bin/agy-matt"

ACTIVE_PROJ="${TEST_TMP_DIR}/active_project"
mkdir -p "${ACTIVE_PROJ}/.agents/plugins/agy-matt"
echo "active-sentinel" > "${ACTIVE_PROJ}/.agents/plugins/agy-matt/SENTINEL.txt"

# Run --purge-global from inside ACTIVE_PROJ to prove project bundle is never touched
PURGE_OUT=$(cd "${ACTIVE_PROJ}" && HOME="${HOME_PURGE}" "${MOCK_SRC}/uninstall.sh" --purge-global)

if [[ ! -e "${HOME_PURGE}/.gemini/config/plugins/agy-matt" && ! -L "${HOME_PURGE}/.gemini/config/plugins/agy-matt" && ! -e "${HOME_PURGE}/.local/bin/agy-matt" && ! -L "${HOME_PURGE}/.local/bin/agy-matt" ]]; then
  pass "[WS-DIST-02] --purge-global removed both legacy global directory and ~/.local/bin/agy-matt"
else
  fail "[WS-DIST-02] --purge-global left legacy global artifacts behind"
fi

if [[ -f "${ACTIVE_PROJ}/.agents/plugins/agy-matt/SENTINEL.txt" ]] && grep -q "active-sentinel" "${ACTIVE_PROJ}/.agents/plugins/agy-matt/SENTINEL.txt"; then
  pass "[WS-DIST-02] active <project>/.agents/plugins/agy-matt remained completely untouched"
else
  fail "[WS-DIST-02] --purge-global mutated active project plugin"
fi

if echo "${PURGE_OUT}" | grep -q "Legacy global purge complete"; then
  pass "[WS-DIST-02] --purge-global printed confirmation summary"
else
  fail "[WS-DIST-02] --purge-global did not print clear confirmation summary: ${PURGE_OUT}"
fi

# Also verify --purge-global removes a legacy global symlink directory
ln -s "${MOCK_SRC}" "${HOME_PURGE}/.gemini/config/plugins/agy-matt"
echo "#!/bin/sh" > "${HOME_PURGE}/.local/bin/agy-matt"
HOME="${HOME_PURGE}" "${MOCK_SRC}/uninstall.sh" --purge-global >/dev/null
if [[ ! -L "${HOME_PURGE}/.gemini/config/plugins/agy-matt" && ! -e "${HOME_PURGE}/.local/bin/agy-matt" ]]; then
  pass "[WS-DIST-02] --purge-global removed legacy global symlink and binary"
else
  fail "[WS-DIST-02] --purge-global failed to remove legacy global symlink or binary"
fi

# ------------------------------------------------------------------------------
# Test 4: [ERR-WS-DIST-01] Hard non-zero rejection of --global/-g, invalid --project, unwritable purge targets
# ------------------------------------------------------------------------------
echo "Test 4: [ERR-WS-DIST-01] Hard rejection of --global/-g, nonexistent --project, and unwritable purge targets"
HOME_ERR="${TEST_TMP_DIR}/home_err"
mkdir -p "${HOME_ERR}"
ERR_CWD="${TEST_TMP_DIR}/err_cwd"
mkdir -p "${ERR_CWD}"

for flag in "--global" "-g"; do
  set +e
  INST_ERR=$(cd "${ERR_CWD}" && HOME="${HOME_ERR}" "${MOCK_SRC}/install.sh" "${flag}" 2>&1 >/dev/null)
  INST_EXIT=$?
  set -e
  if [[ "${INST_EXIT}" -eq 1 && "${INST_ERR}" =~ (Error|workspace|project) && ! -e "${HOME_ERR}/.gemini" && ! -e "${ERR_CWD}/.agents" ]]; then
    pass "[ERR-WS-DIST-01] install.sh ${flag} exited 1 with stderr remediation and zero writes"
  else
    fail "[ERR-WS-DIST-01] install.sh ${flag} unexpected behavior (exit=${INST_EXIT}, err=${INST_ERR})"
  fi

  set +e
  UNINST_ERR=$(cd "${ERR_CWD}" && HOME="${HOME_ERR}" "${MOCK_SRC}/uninstall.sh" "${flag}" 2>&1 >/dev/null)
  UNINST_EXIT=$?
  set -e
  if [[ "${UNINST_EXIT}" -eq 1 && "${UNINST_ERR}" =~ (Error|workspace|purge-global|project) ]]; then
    pass "[ERR-WS-DIST-01] uninstall.sh ${flag} exited 1 with stderr remediation"
  else
    fail "[ERR-WS-DIST-01] uninstall.sh ${flag} unexpected behavior (exit=${UNINST_EXIT}, err=${UNINST_ERR})"
  fi
done

NONEXISTENT_PROJ="${TEST_TMP_DIR}/does_not_exist_project"
set +e
NONEXIST_ERR=$(HOME="${HOME_ERR}" "${MOCK_SRC}/install.sh" --project "${NONEXISTENT_PROJ}" 2>&1 >/dev/null)
NONEXIST_EXIT=$?
set -e
if [[ "${NONEXIST_EXIT}" -eq 1 && "${NONEXIST_ERR}" =~ (Error|exist|directory) && ! -e "${NONEXISTENT_PROJ}" ]]; then
  pass "[ERR-WS-DIST-01] install.sh --project /nonexistent/dir exited 1 with stderr diagnostic and zero writes"
else
  fail "[ERR-WS-DIST-01] install.sh --project /nonexistent/dir unexpected behavior (exit=${NONEXIST_EXIT}, err=${NONEXIST_ERR})"
fi

# Unwritable ~/.gemini/config/plugins (chmod 555)
HOME_RO_PLUGINS="${TEST_TMP_DIR}/home_ro_plugins"
mkdir -p "${HOME_RO_PLUGINS}/.gemini/config/plugins/agy-matt"
touch "${HOME_RO_PLUGINS}/.gemini/config/plugins/agy-matt/plugin.json"
chmod 555 "${HOME_RO_PLUGINS}/.gemini/config/plugins"
set +e
RO_PLUGINS_ERR=$(HOME="${HOME_RO_PLUGINS}" "${MOCK_SRC}/uninstall.sh" --purge-global 2>&1 >/dev/null)
RO_PLUGINS_EXIT=$?
set -e
chmod 755 "${HOME_RO_PLUGINS}/.gemini/config/plugins"
if [[ "${RO_PLUGINS_EXIT}" -eq 1 && "${RO_PLUGINS_ERR}" =~ (Error|writable|permission|agy-matt) ]]; then
  pass "[ERR-WS-DIST-01] --purge-global exited 1 with stderr diagnostic on unwritable ~/.gemini/config/plugins"
else
  fail "[ERR-WS-DIST-01] --purge-global failed to fail cleanly on unwritable ~/.gemini/config/plugins (exit=${RO_PLUGINS_EXIT}, err=${RO_PLUGINS_ERR})"
fi

# Unwritable ~/.local/bin (chmod 555)
HOME_RO_BIN="${TEST_TMP_DIR}/home_ro_bin"
mkdir -p "${HOME_RO_BIN}/.local/bin"
ln -s "/tmp/nonexistent" "${HOME_RO_BIN}/.local/bin/agy-matt"
chmod 555 "${HOME_RO_BIN}/.local/bin"
set +e
RO_BIN_ERR=$(HOME="${HOME_RO_BIN}" "${MOCK_SRC}/uninstall.sh" --purge-global 2>&1 >/dev/null)
RO_BIN_EXIT=$?
set -e
chmod 755 "${HOME_RO_BIN}/.local/bin"
if [[ "${RO_BIN_EXIT}" -eq 1 && "${RO_BIN_ERR}" =~ (Error|writable|permission|agy-matt) ]]; then
  pass "[ERR-WS-DIST-01] --purge-global exited 1 with stderr diagnostic on unwritable ~/.local/bin"
else
  fail "[ERR-WS-DIST-01] --purge-global failed to fail cleanly on unwritable ~/.local/bin (exit=${RO_BIN_EXIT}, err=${RO_BIN_ERR})"
fi

# ------------------------------------------------------------------------------
# Test 5: [EDGE-WS-DIST-01] Idempotent --purge-global on absent or dangling symlinks
# ------------------------------------------------------------------------------
echo "Test 5: [EDGE-WS-DIST-01] Idempotent --purge-global on absent and dangling legacy symlinks"
HOME_EDGE="${TEST_TMP_DIR}/home_edge"
mkdir -p "${HOME_EDGE}/.gemini/config/plugins" "${HOME_EDGE}/.local/bin"
ln -s "${TEST_TMP_DIR}/dangling_plugin_target" "${HOME_EDGE}/.gemini/config/plugins/agy-matt"
ln -s "${TEST_TMP_DIR}/dangling_cli_target" "${HOME_EDGE}/.local/bin/agy-matt"

HOME="${HOME_EDGE}" "${MOCK_SRC}/uninstall.sh" --purge-global >/dev/null
if [[ ! -L "${HOME_EDGE}/.gemini/config/plugins/agy-matt" && ! -L "${HOME_EDGE}/.local/bin/agy-matt" ]]; then
  pass "[EDGE-WS-DIST-01] first --purge-global cleaned up dangling symlinks and exited 0"
else
  fail "[EDGE-WS-DIST-01] first --purge-global left dangling symlinks behind"
fi

HOME="${HOME_EDGE}" "${MOCK_SRC}/uninstall.sh" --purge-global >/dev/null
pass "[EDGE-WS-DIST-01] second sequential --purge-global succeeded idempotently when already absent"

# ------------------------------------------------------------------------------
# Test 6: [EDGE-PARITY-01] Replacement of legacy symlink/stale copy & rejection of --symlink/-s/--dev
# ------------------------------------------------------------------------------
echo "Test 6: [EDGE-PARITY-01] Replacement of legacy symlink/stale copy and rejection of --symlink/-s/--dev"
HOME_PARITY="${TEST_TMP_DIR}/home_parity"
mkdir -p "${HOME_PARITY}"

# 6a. Prior physical copy with stale __pycache__/old.pyc and legacy hooks/schemas replaced by default --copy
STALE_PROJ="${TEST_TMP_DIR}/stale_proj"
mkdir -p "${STALE_PROJ}/.agents/plugins/agy-matt/scripts/internal/__pycache__" "${STALE_PROJ}/.agents/plugins/agy-matt/hooks" "${STALE_PROJ}/.agents/plugins/agy-matt/schemas"
touch "${STALE_PROJ}/.agents/plugins/agy-matt/scripts/internal/__pycache__/old.pyc"
touch "${STALE_PROJ}/.agents/plugins/agy-matt/hooks/old.sh" "${STALE_PROJ}/.agents/plugins/agy-matt/schemas/old.json"
HOME="${HOME_PARITY}" "${MOCK_SRC}/install.sh" --project "${STALE_PROJ}" >/dev/null
assert_clean_9_asset_bundle "${STALE_PROJ}/.agents/plugins/agy-matt" "[EDGE-PARITY-01] stale physical replacement"

# 6b. Legacy symlink replaced by explicit --copy without mutating symlink target
SYM_PROJ="${TEST_TMP_DIR}/sym_proj"
SYM_TARGET="${TEST_TMP_DIR}/sym_target_dir"
mkdir -p "${SYM_PROJ}/.agents/plugins" "${SYM_TARGET}"
echo "keep-me" > "${SYM_TARGET}/KEEP.txt"
ln -s "${SYM_TARGET}" "${SYM_PROJ}/.agents/plugins/agy-matt"

HOME="${HOME_PARITY}" "${MOCK_SRC}/install.sh" --copy --project "${SYM_PROJ}" >/dev/null
assert_clean_9_asset_bundle "${SYM_PROJ}/.agents/plugins/agy-matt" "[EDGE-PARITY-01] legacy symlink replacement"

if [[ -f "${SYM_TARGET}/KEEP.txt" ]] && grep -q "keep-me" "${SYM_TARGET}/KEEP.txt"; then
  pass "[EDGE-PARITY-01] original symlink target directory remained untouched"
else
  fail "[EDGE-PARITY-01] original symlink target directory was unexpectedly mutated"
fi

# 6c. --symlink, -s, --dev rejected with exit 1 and zero mutations
SENTINEL_PROJ="${TEST_TMP_DIR}/sentinel_proj"
mkdir -p "${SENTINEL_PROJ}/.agents/plugins/agy-matt"
echo "unchanged" > "${SENTINEL_PROJ}/.agents/plugins/agy-matt/KEEP.txt"

for bad_mode in "--symlink" "-s" "--dev"; do
  set +e
  BAD_MODE_ERR=$(HOME="${HOME_PARITY}" "${MOCK_SRC}/install.sh" "${bad_mode}" --project "${SENTINEL_PROJ}" 2>&1 >/dev/null)
  BAD_MODE_EXIT=$?
  set -e
  if [[ "${BAD_MODE_EXIT}" -eq 1 && "${BAD_MODE_ERR}" =~ (Error|copy|retired|update) && -f "${SENTINEL_PROJ}/.agents/plugins/agy-matt/KEEP.txt" ]]; then
    pass "[EDGE-PARITY-01] install.sh ${bad_mode} failed fast with exit 1 and zero mutations"
  else
    fail "[EDGE-PARITY-01] install.sh ${bad_mode} unexpected behavior (exit=${BAD_MODE_EXIT}, err=${BAD_MODE_ERR})"
  fi
done

# ------------------------------------------------------------------------------
# Test 7: [ERR-PARITY-02] Missing mandatory runtime asset, broken symlink, unwritable target
# ------------------------------------------------------------------------------
echo "Test 7: [ERR-PARITY-02] Aborts cleanly on missing asset, broken symlink, or unwritable destination"
MOCK_SRC_ERR="${TEST_TMP_DIR}/mock_src_err"
mkdir -p "${MOCK_SRC_ERR}"
cp "${ROOT_INSTALL}" "${MOCK_SRC_ERR}/install.sh"
chmod +x "${MOCK_SRC_ERR}/install.sh"
echo '{"name": "agy-matt"}' > "${MOCK_SRC_ERR}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC_ERR}/hooks.json"
echo "# agy-matt" > "${MOCK_SRC_ERR}/README.md"
mkdir -p "${MOCK_SRC_ERR}/skills" "${MOCK_SRC_ERR}/agents" "${MOCK_SRC_ERR}/rules" "${MOCK_SRC_ERR}/scripts" "${MOCK_SRC_ERR}/templates"

TARGET_ERR_6="${TEST_TMP_DIR}/target_err_6"
mkdir -p "${TARGET_ERR_6}"
set +e
ERR_OUT_6=$(HOME="${HOME_PARITY}" "${MOCK_SRC_ERR}/install.sh" --project "${TARGET_ERR_6}" 2>&1)
ERR_EXIT_6=$?
set -e
if [[ "$ERR_EXIT_6" -ne 0 && "$ERR_OUT_6" =~ (Error|missing|not found) && ! "$ERR_OUT_6" =~ "Installation Complete!" ]]; then
  pass "[ERR-PARITY-02] install.sh aborts on missing runtime asset"
else
  fail "[ERR-PARITY-02] install.sh did not abort on missing asset (exit: $ERR_EXIT_6)"
fi

ln -s "${MOCK_SRC_ERR}/nonexistent_target.png" "${MOCK_SRC_ERR}/icon.png"
TARGET_ERR_7="${TEST_TMP_DIR}/target_err_7"
mkdir -p "${TARGET_ERR_7}"
set +e
ERR_OUT_7=$(HOME="${HOME_PARITY}" "${MOCK_SRC_ERR}/install.sh" --project "${TARGET_ERR_7}" 2>&1)
ERR_EXIT_7=$?
set -e
rm -f "${MOCK_SRC_ERR}/icon.png"
if [[ "$ERR_EXIT_7" -ne 0 && "$ERR_OUT_7" =~ (Error|symlink|broken|cyclic) && ! "$ERR_OUT_7" =~ "Installation Complete!" ]]; then
  pass "[ERR-PARITY-02] install.sh aborts on dangling runtime asset symlink"
else
  fail "[ERR-PARITY-02] install.sh did not abort on dangling symlink (exit: $ERR_EXIT_7)"
fi

echo "fake-icon" > "${MOCK_SRC_ERR}/icon.png"
UNWRITABLE_PROJ="${TEST_TMP_DIR}/unwritable_proj"
mkdir -p "${UNWRITABLE_PROJ}/.agents/plugins"
chmod 555 "${UNWRITABLE_PROJ}/.agents/plugins"
set +e
ERR_OUT_8=$(HOME="${HOME_PARITY}" "${MOCK_SRC_ERR}/install.sh" --project "${UNWRITABLE_PROJ}" 2>&1)
ERR_EXIT_8=$?
set -e
chmod 755 "${UNWRITABLE_PROJ}/.agents/plugins"
if [[ "$ERR_EXIT_8" -ne 0 && "$ERR_OUT_8" =~ (Error|writable|Permission|denied) && ! "$ERR_OUT_8" =~ "Installation Complete!" ]]; then
  pass "[ERR-PARITY-02] install.sh aborts on unwritable destination directory"
else
  fail "[ERR-PARITY-02] install.sh did not abort on unwritable destination (exit: $ERR_EXIT_8)"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0
