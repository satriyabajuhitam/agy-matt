#!/usr/bin/env bash
# ==============================================================================
# tests/test_install.sh
# Behavioral test suite for scripts/install.sh (ADR 0012, Track 11 Issue 04)
# Verifies zero-dependency remote installer, timeout bounds, dual-strategy
# download (release tarball + branch fallback), legacy cleanups, and .gitignore
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INSTALL_SCRIPT="${PLUGIN_ROOT}/scripts/install.sh"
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

TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/install-test-XXXXXX")
MOCK_SERVER_PID=""

cleanup() {
  if [[ -n "${MOCK_SERVER_PID}" ]] && kill -0 "${MOCK_SERVER_PID}" 2>/dev/null; then
    kill "${MOCK_SERVER_PID}" 2>/dev/null || true
    wait "${MOCK_SERVER_PID}" 2>/dev/null || true
  fi
  rm -rf "${TEST_TMP_DIR}"
}
trap cleanup EXIT

echo "============================================================"
echo "Running Behavioral Tests: scripts/install.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script existence, executable 0755 permissions, and shebang
echo "Test 1: Script existence, executable permissions, and shebang"
if [[ -f "$INSTALL_SCRIPT" ]]; then
  pass "scripts/install.sh exists"
else
  fail "scripts/install.sh does not exist"
fi

if [[ -x "$INSTALL_SCRIPT" ]]; then
  pass "scripts/install.sh is executable (+x)"
else
  fail "scripts/install.sh is not executable"
fi

if [[ -f "$INSTALL_SCRIPT" ]]; then
  FIRST_LINE=$(head -n 1 "$INSTALL_SCRIPT")
  if [[ "$FIRST_LINE" == "#!/usr/bin/env bash" ]]; then
    pass "scripts/install.sh has '#!/usr/bin/env bash' shebang"
  else
    fail "scripts/install.sh has invalid shebang (got: $FIRST_LINE)"
  fi
fi

# Test 2: --help and -h options
echo "Test 2: --help and -h options"
if [[ -x "$INSTALL_SCRIPT" ]]; then
  HELP_OUT=$("$INSTALL_SCRIPT" --help 2>&1 || true)
  if echo "$HELP_OUT" | grep -iq "install"; then
    pass "--help displays usage and installation instructions"
  else
    fail "--help did not output expected text (got: $HELP_OUT)"
  fi

  if "$INSTALL_SCRIPT" -h 2>&1 | grep -iq "Usage"; then
    pass "-h displays usage"
  else
    fail "-h did not output expected usage"
  fi
else
  fail "--help check skipped (script missing or not executable)"
fi

# Test 3: Network safety and bounded timeouts (verify_integrity.py)
echo "Test 3: Network safety and bounded timeouts"
if [[ -f "$INSTALL_SCRIPT" ]]; then
  NETWORK_ERRORS=$(python3 -c '
from pathlib import Path
import sys
sys.path.insert(0, "'"${PLUGIN_ROOT}"'/scripts/internal")
from verify_integrity import ManifestValidator

v = ManifestValidator()
script_path = Path("'"${INSTALL_SCRIPT}"'")
content = script_path.read_text(encoding="utf-8")
errors = v.validate_shell_network_safety(script_path, content)
for e in errors:
    print(e.format())
')
  if [[ -z "$NETWORK_ERRORS" ]]; then
    pass "scripts/install.sh strictly declares timeout bounds on all network invocations (0 errors)"
  else
    fail "scripts/install.sh has unbounded network calls:\n$NETWORK_ERRORS"
  fi
else
  fail "scripts/install.sh missing, cannot verify network safety"
fi

# Prepare test release tarball using package-bundle.sh
MOCK_DIST="${TEST_TMP_DIR}/mock_dist"
mkdir -p "$MOCK_DIST"
"$PACKAGE_SCRIPT" --output-dir "$MOCK_DIST" >/dev/null
RELEASE_TARBALL="${MOCK_DIST}/agy-matt.tar.gz"

# Prepare test branch archive (simulating GitHub branch archive with repo-branch/ root)
MOCK_BRANCH_DIR="${TEST_TMP_DIR}/mock_branch"
mkdir -p "${MOCK_BRANCH_DIR}/agy-matt-main"
# Copy runtime assets into agy-matt-main
cp -R "${PLUGIN_ROOT}/plugin.json" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/hooks.json" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/icon.png" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/README.md" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/skills" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/agents" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/rules" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/scripts" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/hooks" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/templates" "${MOCK_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/schemas" "${MOCK_BRANCH_DIR}/agy-matt-main/"
# Add dummy development files in branch archive to ensure installer filters them
mkdir -p "${MOCK_BRANCH_DIR}/agy-matt-main/evals" "${MOCK_BRANCH_DIR}/agy-matt-main/docs"
echo "evals content" > "${MOCK_BRANCH_DIR}/agy-matt-main/evals/case.json"
echo "docs content" > "${MOCK_BRANCH_DIR}/agy-matt-main/docs/guide.md"
echo "dev state" > "${MOCK_BRANCH_DIR}/agy-matt-main/PROJECT_STATE.md"

BRANCH_TARBALL="${MOCK_DIST}/main.tar.gz"
tar -czf "$BRANCH_TARBALL" -C "$MOCK_BRANCH_DIR" agy-matt-main

# Start Python mock HTTP server
MOCK_PORT_FILE="${TEST_TMP_DIR}/mock_port.txt"
python3 -c '
import http.server
import socketserver
import sys
import os

dist_dir = sys.argv[1]
port_file = sys.argv[2]

class CustomHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=dist_dir, **kwargs)
    def log_message(self, format, *args):
        pass  # Quiet

with socketserver.TCPServer(("127.0.0.1", 0), CustomHandler) as httpd:
    port = httpd.server_address[1]
    with open(port_file, "w") as f:
        f.write(str(port))
    httpd.serve_forever()
' "$MOCK_DIST" "$MOCK_PORT_FILE" &
MOCK_SERVER_PID=$!

# Wait for mock server to bind port
for _ in {1..30}; do
  if [[ -f "$MOCK_PORT_FILE" ]]; then
    break
  fi
  sleep 0.1
done

if [[ ! -f "$MOCK_PORT_FILE" ]]; then
  fail "Failed to start mock HTTP server"
  exit 1
fi

MOCK_PORT=$(cat "$MOCK_PORT_FILE")
BASE_MOCK_URL="http://127.0.0.1:${MOCK_PORT}"

# Test 4: Reject non-existent target directory
echo "Test 4: Reject non-existent target directory"
if "$INSTALL_SCRIPT" "${TEST_TMP_DIR}/non_existent_project_xyz" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null 2>&1; then
  fail "Installer should have failed when target project directory does not exist"
else
  pass "Cleanly rejected non-existent target directory"
fi

# Test 5: Default installation location (current directory)
echo "Test 5: Default installation location (current directory)"
TARGET_PROJ_DEFAULT="${TEST_TMP_DIR}/proj_default"
mkdir -p "$TARGET_PROJ_DEFAULT"
(
  cd "$TARGET_PROJ_DEFAULT"
  "$INSTALL_SCRIPT" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null
)

DEFAULT_PLUGIN_DIR="${TARGET_PROJ_DEFAULT}/.agents/plugins/agy-matt"
if [[ -d "$DEFAULT_PLUGIN_DIR" && -f "${DEFAULT_PLUGIN_DIR}/plugin.json" ]]; then
  pass "Default invocation installed clean physical directory with plugin.json into ./.agents/plugins/agy-matt"
else
  fail "Default invocation failed to install into ./.agents/plugins/agy-matt"
fi

# Test 6: Custom target directory argument
echo "Test 6: Custom target directory argument"
TARGET_PROJ_CUSTOM="${TEST_TMP_DIR}/proj_custom"
mkdir -p "$TARGET_PROJ_CUSTOM"

"$INSTALL_SCRIPT" "$TARGET_PROJ_CUSTOM" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null

CUSTOM_PLUGIN_DIR="${TARGET_PROJ_CUSTOM}/.agents/plugins/agy-matt"
if [[ -d "$CUSTOM_PLUGIN_DIR" && -f "${CUSTOM_PLUGIN_DIR}/plugin.json" ]]; then
  pass "Installed successfully into specified custom target project"
else
  fail "Failed to install into specified custom target project"
fi

# Test 7: Normalization of target if path already ends with .agents/plugins/agy-matt
echo "Test 7: Normalization of target directory path"
"$INSTALL_SCRIPT" "$CUSTOM_PLUGIN_DIR" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null
if [[ -f "${CUSTOM_PLUGIN_DIR}/plugin.json" && ! -d "${CUSTOM_PLUGIN_DIR}/.agents/plugins/agy-matt" ]]; then
  pass "Correctly normalized target path without nesting .agents/plugins/agy-matt"
else
  fail "Target path normalization failed or nested directory created"
fi

# Test 8: Fallback to branch archive when release tarball returns 404
echo "Test 8: Fallback to branch archive when release tarball returns 404"
TARGET_PROJ_FALLBACK="${TEST_TMP_DIR}/proj_fallback"
mkdir -p "$TARGET_PROJ_FALLBACK"

"$INSTALL_SCRIPT" "$TARGET_PROJ_FALLBACK" \
  --release-url "${BASE_MOCK_URL}/non-existent-release.tar.gz" \
  --branch-url "${BASE_MOCK_URL}/main.tar.gz" >/dev/null

FALLBACK_PLUGIN_DIR="${TARGET_PROJ_FALLBACK}/.agents/plugins/agy-matt"
if [[ -d "$FALLBACK_PLUGIN_DIR" && -f "${FALLBACK_PLUGIN_DIR}/plugin.json" ]]; then
  pass "Successfully fell back to branch archive and extracted runtime bundle"
else
  fail "Branch archive fallback failed to install plugin bundle"
fi

# Verify strict runtime asset filtering in branch fallback mode
if [[ -d "${FALLBACK_PLUGIN_DIR}/evals" || -d "${FALLBACK_PLUGIN_DIR}/docs" || -f "${FALLBACK_PLUGIN_DIR}/PROJECT_STATE.md" ]]; then
  fail "Branch fallback leaked development assets (evals, docs, or PROJECT_STATE.md) into runtime plugin"
else
  pass "Branch fallback strictly filtered out development assets (evals, docs, PROJECT_STATE.md)"
fi

if [[ -f "${FALLBACK_PLUGIN_DIR}/icon.png" && -d "${FALLBACK_PLUGIN_DIR}/schemas" ]]; then
  pass "Branch fallback deployed icon.png and schemas"
else
  fail "Branch fallback missing icon.png or schemas"
fi

# Test 9: Complete runtime asset structure & permissions
echo "Test 9: Complete runtime asset structure and permissions"
ASSETS_REQUIRED=("plugin.json" "hooks.json" "icon.png" "README.md" "skills" "agents" "rules" "scripts" "hooks" "templates" "schemas")
MISSING_ASSETS=()
for asset in "${ASSETS_REQUIRED[@]}"; do
  if [[ ! -e "${DEFAULT_PLUGIN_DIR}/${asset}" ]]; then
    MISSING_ASSETS+=("$asset")
  fi
done

if [[ ${#MISSING_ASSETS[@]} -eq 0 ]]; then
  pass "All required runtime assets (skills, agents, rules, scripts, hooks, templates, schemas, icon) present"
else
  fail "Missing runtime assets: ${MISSING_ASSETS[*]}"
fi

# Check executable permissions
if [[ -x "${DEFAULT_PLUGIN_DIR}/scripts/enable-in-project.sh" && -x "${DEFAULT_PLUGIN_DIR}/hooks/research-cache.sh" ]]; then
  pass "Executable permissions (+x) preserved on scripts and hooks"
else
  fail "Executable permissions missing on installed scripts or hooks"
fi

# Test 10: Zero .gitignore mutation
echo "Test 10: Zero .gitignore mutation"
TARGET_PROJ_GIT="${TEST_TMP_DIR}/proj_git"
mkdir -p "$TARGET_PROJ_GIT"
GITIGNORE_FILE="${TARGET_PROJ_GIT}/.gitignore"
echo "node_modules/" > "$GITIGNORE_FILE"
echo ".env" >> "$GITIGNORE_FILE"
INITIAL_MD5=$(md5sum "$GITIGNORE_FILE" | awk '{print $1}')

"$INSTALL_SCRIPT" "$TARGET_PROJ_GIT" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null

FINAL_MD5=$(md5sum "$GITIGNORE_FILE" | awk '{print $1}')
if [[ "$INITIAL_MD5" == "$FINAL_MD5" ]]; then
  pass ".gitignore remained completely untouched (zero pollution invariant)"
else
  fail ".gitignore was unexpectedly modified by install.sh"
fi

# Test 11: Automatic cleanup of legacy symlinks
echo "Test 11: Automatic cleanup of legacy symlinks"
TARGET_PROJ_LEGACY="${TEST_TMP_DIR}/proj_legacy"
mkdir -p "${TARGET_PROJ_LEGACY}/.agents/plugins"
ln -s "/tmp/bogus-target" "${TARGET_PROJ_LEGACY}/.agents/plugins/agy-matt"

"$INSTALL_SCRIPT" "$TARGET_PROJ_LEGACY" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null

LEGACY_TARGET="${TARGET_PROJ_LEGACY}/.agents/plugins/agy-matt"
if [[ -d "$LEGACY_TARGET" && ! -L "$LEGACY_TARGET" && -f "${LEGACY_TARGET}/plugin.json" ]]; then
  pass "Legacy symlink was safely pruned and replaced with physical directory"
else
  fail "Failed to replace legacy symlink with physical directory"
fi

# Test 12: Automatic cleanup of legacy skill symlinks
echo "Test 12: Automatic cleanup of legacy skill symlinks"
TARGET_PROJ_SKILLS="${TEST_TMP_DIR}/proj_legacy_skills"
mkdir -p "${TARGET_PROJ_SKILLS}/.agents/skills"
ln -s "/srv/agy-workspaces/booster/agy-matt/skills/tdd" "${TARGET_PROJ_SKILLS}/.agents/skills/tdd"
ln -s "/some/other/path" "${TARGET_PROJ_SKILLS}/.agents/skills/other-skill"

"$INSTALL_SCRIPT" "$TARGET_PROJ_SKILLS" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null

if [[ ! -e "${TARGET_PROJ_SKILLS}/.agents/skills/tdd" && ! -L "${TARGET_PROJ_SKILLS}/.agents/skills/tdd" ]]; then
  pass "Cleaned up legacy agy-matt skill symlink in .agents/skills/tdd"
else
  fail "Failed to prune legacy agy-matt skill symlink"
fi

if [[ -L "${TARGET_PROJ_SKILLS}/.agents/skills/other-skill" ]]; then
  pass "Preserved non-agy-matt skill symlinks in .agents/skills/"
else
  fail "Unexpectedly pruned non-agy-matt skill symlink"
fi

# Test 13: Automatic cleanup of obsolete plugins.json
echo "Test 13: Automatic cleanup of obsolete plugins.json"
TARGET_PROJ_PLUGINS="${TEST_TMP_DIR}/proj_legacy_plugins"
mkdir -p "${TARGET_PROJ_PLUGINS}/.agents"
cat << 'EOF' > "${TARGET_PROJ_PLUGINS}/.agents/plugins.json"
{
  "entries": [
    {
      "include_only": ["agy-matt"]
    }
  ]
}
EOF

"$INSTALL_SCRIPT" "$TARGET_PROJ_PLUGINS" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null

if [[ ! -f "${TARGET_PROJ_PLUGINS}/.agents/plugins.json" ]]; then
  pass "Removed obsolete plugins.json that only declared agy-matt"
else
  fail "plugins.json still present after installer ran"
fi

# Test 14: Idempotency on repeated execution
echo "Test 14: Idempotency on repeated execution"
REPEATED_RUN=$("$INSTALL_SCRIPT" "$TARGET_PROJ_CUSTOM" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz")
if [[ -f "${CUSTOM_PLUGIN_DIR}/plugin.json" ]]; then
  pass "Repeated execution succeeded idempotently"
else
  fail "Repeated execution corrupted plugin installation"
fi

# Test 15: [ERR-PARITY-02] Branch fallback aborts on missing mandatory runtime asset
echo "Test 15: [ERR-PARITY-02] Branch fallback aborts on missing mandatory runtime asset"
MOCK_MISSING_BRANCH_DIR="${TEST_TMP_DIR}/mock_missing_branch"
mkdir -p "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main"
cp -R "${PLUGIN_ROOT}/plugin.json" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/hooks.json" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/README.md" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/skills" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/agents" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/rules" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/scripts" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/hooks" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/templates" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/schemas" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
tar -czf "${MOCK_DIST}/missing_asset.tar.gz" -C "$MOCK_MISSING_BRANCH_DIR" agy-matt-main

TARGET_FALLBACK_ERR="${TEST_TMP_DIR}/proj_fallback_err_15"
mkdir -p "$TARGET_FALLBACK_ERR"

set +e
ERR_OUT_15=$("$INSTALL_SCRIPT" "$TARGET_FALLBACK_ERR" \
  --release-url "${BASE_MOCK_URL}/non-existent-release.tar.gz" \
  --branch-url "${BASE_MOCK_URL}/missing_asset.tar.gz" 2>&1)
ERR_EXIT_15=$?
set -e

if [[ "$ERR_EXIT_15" -ne 0 && "$ERR_OUT_15" =~ (Error|missing|not found) && ! "$ERR_OUT_15" =~ "SUCCESS" ]]; then
  pass "Branch fallback aborts with non-zero exit code on missing asset without completion banner"
else
  fail "Branch fallback did not fail as expected on missing asset (exit: $ERR_EXIT_15, out: $ERR_OUT_15)"
fi

# Test 16: [ERR-PARITY-02] Branch fallback aborts on dangling or cyclic symlink
echo "Test 16: [ERR-PARITY-02] Branch fallback aborts on dangling or cyclic symlink"
MOCK_DANGLING_BRANCH_DIR="${TEST_TMP_DIR}/mock_dangling_branch"
mkdir -p "${MOCK_DANGLING_BRANCH_DIR}/agy-matt-main"
cp -R "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"* "${MOCK_DANGLING_BRANCH_DIR}/agy-matt-main/"
ln -s "nonexistent_file.png" "${MOCK_DANGLING_BRANCH_DIR}/agy-matt-main/icon.png"
tar -czf "${MOCK_DIST}/dangling_asset.tar.gz" -C "$MOCK_DANGLING_BRANCH_DIR" agy-matt-main

TARGET_FALLBACK_ERR_16="${TEST_TMP_DIR}/proj_fallback_err_16"
mkdir -p "$TARGET_FALLBACK_ERR_16"

set +e
ERR_OUT_16=$("$INSTALL_SCRIPT" "$TARGET_FALLBACK_ERR_16" \
  --release-url "${BASE_MOCK_URL}/non-existent-release.tar.gz" \
  --branch-url "${BASE_MOCK_URL}/dangling_asset.tar.gz" 2>&1)
ERR_EXIT_16=$?
set -e

if [[ "$ERR_EXIT_16" -ne 0 && "$ERR_OUT_16" =~ (Error|symlink|broken|cyclic|missing|not found) && ! "$ERR_OUT_16" =~ "SUCCESS" ]]; then
  pass "Branch fallback aborts with non-zero exit code on dangling symlink without completion banner"
else
  fail "Branch fallback did not fail as expected on dangling symlink (exit: $ERR_EXIT_16, out: $ERR_OUT_16)"
fi

# Test 17: [ERR-PARITY-02] scripts/install.sh aborts on unwritable destination directory
echo "Test 17: [ERR-PARITY-02] scripts/install.sh aborts on unwritable destination directory"
UNWRITABLE_INSTALL_PROJ="${TEST_TMP_DIR}/unwritable_install_proj"
mkdir -p "${UNWRITABLE_INSTALL_PROJ}/.agents/plugins"
chmod 555 "${UNWRITABLE_INSTALL_PROJ}/.agents/plugins"

set +e
ERR_OUT_17=$("$INSTALL_SCRIPT" "$UNWRITABLE_INSTALL_PROJ" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" 2>&1)
ERR_EXIT_17=$?
set -e
chmod 777 "${UNWRITABLE_INSTALL_PROJ}/.agents/plugins"

if [[ "$ERR_EXIT_17" -ne 0 && "$ERR_OUT_17" =~ (Error|writable|Permission|denied) && ! "$ERR_OUT_17" =~ "SUCCESS" ]]; then
  pass "scripts/install.sh aborts with non-zero exit code on unwritable destination directory"
else
  fail "scripts/install.sh did not fail as expected on unwritable destination (exit: $ERR_EXIT_17, out: $ERR_OUT_17)"
fi

# Test 18: --update-projects updates all installed projects under workspace root while skipping symlinks
echo "Test 18: --update-projects multi-project scan and update"
SCAN_WORKSPACE="${TEST_TMP_DIR}/scan_ws"
PROJ_A="${SCAN_WORKSPACE}/app-a"
PROJ_B="${SCAN_WORKSPACE}/nested/app-b"
PROJ_SYM="${SCAN_WORKSPACE}/app-symlink"
PROJ_NONE="${SCAN_WORKSPACE}/app-without-plugin"
mkdir -p "${PROJ_A}/.agents/plugins/agy-matt" "${PROJ_B}/.agents/plugins/agy-matt" "${PROJ_SYM}/.agents/plugins" "${PROJ_NONE}"
echo '{"stale":true}' > "${PROJ_A}/.agents/plugins/agy-matt/plugin.json"
echo '{"stale":true}' > "${PROJ_B}/.agents/plugins/agy-matt/plugin.json"
ln -s "/tmp/dev-agy-matt" "${PROJ_SYM}/.agents/plugins/agy-matt"

SCAN_OUT=$("$INSTALL_SCRIPT" --update-projects "$SCAN_WORKSPACE" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz")
if [[ -f "${PROJ_A}/.agents/plugins/agy-matt/hooks.json" && -f "${PROJ_B}/.agents/plugins/agy-matt/hooks.json" && -L "${PROJ_SYM}/.agents/plugins/agy-matt" && ! -d "${PROJ_NONE}/.agents/plugins/agy-matt" ]]; then
  pass "--update-projects updated all physical project installs, skipped symlink, and ignored unrelated projects"
else
  fail "--update-projects failed (out: $SCAN_OUT)"
fi

# Test 19: --global updates ~/.gemini/config/plugins/agy-matt and creates ~/.local/bin/agy-matt symlink
echo "Test 19: --global plugin installation, symlink, and read-only fallback ([CLI-03])"
MOCK_HOME="${TEST_TMP_DIR}/mock_home"
mkdir -p "${MOCK_HOME}/.gemini/config/plugins/agy-matt"
echo '{"stale":true}' > "${MOCK_HOME}/.gemini/config/plugins/agy-matt/plugin.json"
HOME="$MOCK_HOME" "$INSTALL_SCRIPT" --global --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null
EXPECTED_GLOBAL_CLI="${MOCK_HOME}/.gemini/config/plugins/agy-matt/scripts/agy-matt"
if [[ -f "${MOCK_HOME}/.gemini/config/plugins/agy-matt/hooks.json" && -L "${MOCK_HOME}/.local/bin/agy-matt" && "$(readlink "${MOCK_HOME}/.local/bin/agy-matt")" == "${EXPECTED_GLOBAL_CLI}" && -x "${MOCK_HOME}/.local/bin/agy-matt" ]]; then
  pass "--global updated ~/.gemini/config/plugins/agy-matt and created executable ~/.local/bin/agy-matt symlink"
else
  fail "--global failed to update global plugin directory or ~/.local/bin/agy-matt symlink"
fi

# [CLI-03] Read-only ~/.local/bin emits non-fatal stderr PATH advisory and exits 0
MOCK_HOME_RO="${TEST_TMP_DIR}/mock_home_ro"
mkdir -p "${MOCK_HOME_RO}/.local/bin"
chmod 555 "${MOCK_HOME_RO}/.local/bin"
set +e
RO_STDERR=$(HOME="$MOCK_HOME_RO" "$INSTALL_SCRIPT" --global --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" 2>&1 >/dev/null)
RO_EXIT=$?
set -e
chmod 755 "${MOCK_HOME_RO}/.local/bin"
if [[ "$RO_EXIT" -eq 0 && -f "${MOCK_HOME_RO}/.gemini/config/plugins/agy-matt/plugin.json" && "$RO_STDERR" =~ PATH ]]; then
  pass "--global with read-only ~/.local/bin emitted stderr PATH advisory and exited 0"
else
  fail "--global read-only ~/.local/bin fallback failed (exit=${RO_EXIT}, stderr=${RO_STDERR})"
fi

# Test 20: [PARITY-03] & [EDGE-PARITY-02] Branch fallback deploys executable agy-matt, strips agy_matt/__pycache__, and cleans obsolete modules
echo "Test 20: [PARITY-03] & [EDGE-PARITY-02] Branch fallback agy-matt parity, recursive bytecode purge, and upgrade cleanup"
MOCK_P3_BRANCH="${TEST_TMP_DIR}/mock_p3_branch"
mkdir -p "${MOCK_P3_BRANCH}/agy-matt-main"
cp -R "${PLUGIN_ROOT}/plugin.json" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/hooks.json" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/icon.png" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/README.md" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/skills" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/agents" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/rules" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/scripts" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/hooks" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/templates" "${MOCK_P3_BRANCH}/agy-matt-main/"
cp -R "${PLUGIN_ROOT}/schemas" "${MOCK_P3_BRANCH}/agy-matt-main/"
mkdir -p "${MOCK_P3_BRANCH}/agy-matt-main/scripts/agy_matt/__pycache__" "${MOCK_P3_BRANCH}/agy-matt-main/scripts/internal/__pycache__"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/agy_matt/__pycache__/cli.cpython-310.pyc"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/agy_matt/stale.pyc"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/internal/__pycache__/old.cpython-310.pyc"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/internal/old.pyc"
tar -czf "${MOCK_DIST}/parity03_branch.tar.gz" -C "$MOCK_P3_BRANCH" agy-matt-main

PROJ_EDGE_UPGRADE="${TEST_TMP_DIR}/proj_edge_upgrade"
mkdir -p "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/scripts/agy_matt/__pycache__"
echo "obsolete = True" > "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/scripts/agy_matt/obsolete_module.py"
touch "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/scripts/agy_matt/__pycache__/obsolete_module.cpython-310.pyc"

"$INSTALL_SCRIPT" "$PROJ_EDGE_UPGRADE" \
  --release-url "${BASE_MOCK_URL}/non-existent-release.tar.gz" \
  --branch-url "${BASE_MOCK_URL}/parity03_branch.tar.gz" >/dev/null

UPGRADED_PLUGIN="${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt"
UPG_PYCACHE=$(find "${UPGRADED_PLUGIN}/scripts" -type d -name "__pycache__" | wc -l)
UPG_PYC=$(find "${UPGRADED_PLUGIN}/scripts" -type f -name "*.pyc" | wc -l)
if [[ -x "${UPGRADED_PLUGIN}/scripts/agy-matt" && -f "${UPGRADED_PLUGIN}/scripts/agy_matt/__init__.py" && ! -e "${UPGRADED_PLUGIN}/scripts/agy_matt/obsolete_module.py" && "$UPG_PYCACHE" -eq 0 && "$UPG_PYC" -eq 0 ]]; then
  pass "Branch fallback & upgrade deployed +x scripts/agy-matt, purged all __pycache__/*.pyc, and removed obsolete_module.py"
else
  fail "Upgrade/parity check failed (pycache=${UPG_PYCACHE}, pyc=${UPG_PYC}, obsolete=$(ls -la "${UPGRADED_PLUGIN}/scripts/agy_matt/obsolete_module.py" 2>/dev/null || echo gone))"
fi

# Test 21: [DRIFT-01] & [EDGE-DRIFT-01] Consumer script-drift detection in single-project and --update-projects
echo "Test 21: [DRIFT-01] & [EDGE-DRIFT-01] Consumer script-drift detection"
DRIFT_PROJ="${TEST_TMP_DIR}/drift_consumer"
mkdir -p "${DRIFT_PROJ}/scripts/internal"
echo "# stale" > "${DRIFT_PROJ}/scripts/internal/resolve_ticket.py"
echo "# stale" > "${DRIFT_PROJ}/scripts/internal/verify_integrity.py"
echo "# consumer helper" > "${DRIFT_PROJ}/scripts/internal/app_helper.py"

DRIFT_OUT=$("$INSTALL_SCRIPT" "$DRIFT_PROJ" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" 2>&1)
if echo "$DRIFT_OUT" | grep -q "\[DRIFT-WARNING\]" && \
   echo "$DRIFT_OUT" | grep -q "scripts/internal/resolve_ticket.py" && \
   echo "$DRIFT_OUT" | grep -q "scripts/internal/verify_integrity.py" && \
   echo "$DRIFT_OUT" | grep -q "\.agents/plugins/agy-matt/scripts/agy-matt" && \
   ! echo "$DRIFT_OUT" | grep -q "app_helper.py" && \
   [[ -f "${DRIFT_PROJ}/scripts/internal/resolve_ticket.py" && -f "${DRIFT_PROJ}/scripts/internal/verify_integrity.py" ]]; then
  pass "Single-project install emitted [DRIFT-WARNING] for stale legacy scripts without deleting external files"
else
  fail "Single-project drift detection failed (out: $DRIFT_OUT)"
fi

# --update-projects scan across drifted consumer, self-hosting agy-matt repo, and clean consumer
DRIFT_SCAN_WS="${TEST_TMP_DIR}/drift_scan_ws"
SCAN_DRIFTED="${DRIFT_SCAN_WS}/drifted-app"
SCAN_SELFHOST="${DRIFT_SCAN_WS}/agy-matt-selfhost"
SCAN_CLEAN="${DRIFT_SCAN_WS}/clean-app"
mkdir -p "${SCAN_DRIFTED}/.agents/plugins/agy-matt" "${SCAN_DRIFTED}/scripts/internal"
mkdir -p "${SCAN_SELFHOST}/.agents/plugins/agy-matt" "${SCAN_SELFHOST}/scripts/internal"
mkdir -p "${SCAN_CLEAN}/.agents/plugins/agy-matt" "${SCAN_CLEAN}/scripts/internal"
echo "# stale" > "${SCAN_DRIFTED}/scripts/internal/implement_spawn.py"
echo "# stale" > "${SCAN_DRIFTED}/scripts/internal/report_phase.py"
echo '{"name": "agy-matt"}' > "${SCAN_SELFHOST}/plugin.json"
echo "# real" > "${SCAN_SELFHOST}/scripts/internal/resolve_ticket.py"
echo "# consumer" > "${SCAN_CLEAN}/scripts/internal/app_helper.py"

SCAN_DRIFT_OUT=$("$INSTALL_SCRIPT" --update-projects "$DRIFT_SCAN_WS" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" 2>&1)
if echo "$SCAN_DRIFT_OUT" | grep -q "\[DRIFT-WARNING\]" && \
   echo "$SCAN_DRIFT_OUT" | grep -q "scripts/internal/implement_spawn.py" && \
   echo "$SCAN_DRIFT_OUT" | grep -q "scripts/internal/report_phase.py" && \
   ! echo "$SCAN_DRIFT_OUT" | grep -q "\[DRIFT-WARNING\].*agy-matt-selfhost" && \
   ! echo "$SCAN_DRIFT_OUT" | grep -q "resolve_ticket.py" && \
   ! echo "$SCAN_DRIFT_OUT" | grep -q "app_helper.py"; then
  pass "--update-projects emitted [DRIFT-WARNING] for drifted consumer while skipping self-hosting and clean repos"
else
  fail "--update-projects drift detection failed (out: $SCAN_DRIFT_OUT)"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0
