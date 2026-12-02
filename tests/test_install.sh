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
PROBE_SERVER_PID=""

cleanup() {
  if [[ -n "${PROBE_SERVER_PID}" ]] && kill -0 "${PROBE_SERVER_PID}" 2>/dev/null; then
    kill "${PROBE_SERVER_PID}" 2>/dev/null || true
    wait "${PROBE_SERVER_PID}" 2>/dev/null || true
  fi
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
  if echo "$HELP_OUT" | grep -iq "install" && ! echo "$HELP_OUT" | grep -q -- "--global" && ! echo "$HELP_OUT" | grep -q "\.gemini/config/plugins"; then
    pass "--help displays workspace-scoped usage without --global or ~/.gemini instructions"
  else
    fail "--help output unexpected or still advertises --global (got: $HELP_OUT)"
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
cp -R "${PLUGIN_ROOT}/templates" "${MOCK_BRANCH_DIR}/agy-matt-main/"
# Add dummy development files in branch archive to ensure installer filters them
mkdir -p "${MOCK_BRANCH_DIR}/agy-matt-main/evals" "${MOCK_BRANCH_DIR}/agy-matt-main/docs"
echo "evals content" > "${MOCK_BRANCH_DIR}/agy-matt-main/evals/case.json"
echo "docs content" > "${MOCK_BRANCH_DIR}/agy-matt-main/docs/guide.md"
echo "dev state" > "${MOCK_BRANCH_DIR}/agy-matt-main/PROJECT_STATE.md"

BRANCH_TARBALL="${MOCK_DIST}/main.tar.gz"
tar -czf "$BRANCH_TARBALL" -C "$MOCK_BRANCH_DIR" agy-matt-main

# Dual-mode HTTP transport: loopback Python server when permitted, validating curl shim in sandbox/forced mode
MOCK_PORT_FILE="${TEST_TMP_DIR}/mock_port.txt"
MOCK_REQ_LOG="${TEST_TMP_DIR}/mock_requests.log"
SHIM_BIN_DIR="${TEST_TMP_DIR}/shim_bin"
mkdir -p "${SHIM_BIN_DIR}"
: > "$MOCK_REQ_LOG"

cat << 'EOF' > "${SHIM_BIN_DIR}/curl"
#!/usr/bin/env bash
set -euo pipefail

proto_val=""
proto_redir_val=""
has_output_flag=false
output_file=""
target_url=""
parsing_opts=true

while [[ $# -gt 0 ]]; do
  if [[ "$parsing_opts" == "true" ]]; then
    case "$1" in
      --)
        parsing_opts=false
        shift
        continue
        ;;
      --proto)
        [[ $# -ge 2 ]] || { echo "curl shim: --proto requires a value" >&2; exit 2; }
        [[ "$2" == "=http,https" ]] || { echo "curl shim: invalid --proto '$2'" >&2; exit 2; }
        proto_val="$2"
        shift 2
        continue
        ;;
      --proto=*)
        val="${1#--proto=}"
        [[ "$val" == "=http,https" ]] || { echo "curl shim: invalid --proto '$val'" >&2; exit 2; }
        proto_val="$val"
        shift
        continue
        ;;
      --proto-redir)
        [[ $# -ge 2 ]] || { echo "curl shim: --proto-redir requires a value" >&2; exit 2; }
        [[ "$2" == "=http,https" ]] || { echo "curl shim: invalid --proto-redir '$2'" >&2; exit 2; }
        proto_redir_val="$2"
        shift 2
        continue
        ;;
      --proto-redir=*)
        val="${1#--proto-redir=}"
        [[ "$val" == "=http,https" ]] || { echo "curl shim: invalid --proto-redir '$val'" >&2; exit 2; }
        proto_redir_val="$val"
        shift
        continue
        ;;
      -o|--output)
        [[ $# -ge 2 ]] || { echo "curl shim: $1 requires a file path" >&2; exit 2; }
        has_output_flag=true
        output_file="$2"
        shift 2
        continue
        ;;
      --output=*)
        has_output_flag=true
        output_file="${1#--output=}"
        shift
        continue
        ;;
      -o*)
        has_output_flag=true
        output_file="${1#-o}"
        shift
        continue
        ;;
      --connect-timeout|--max-time)
        [[ $# -ge 2 ]] || { echo "curl shim: $1 requires a value" >&2; exit 2; }
        shift 2
        continue
        ;;
      --connect-timeout=*|--max-time=*)
        shift
        continue
        ;;
      -*)
        shift
        continue
        ;;
    esac
  fi

  if [[ -z "$target_url" ]]; then
    target_url="$1"
    shift
  else
    echo "curl shim: unexpected extra argument '$1'" >&2
    exit 2
  fi
done

if [[ "$proto_val" != "=http,https" ]]; then
  echo "curl shim: missing or invalid --proto '=http,https' (got '${proto_val}')" >&2
  exit 2
fi
if [[ "$proto_redir_val" != "=http,https" ]]; then
  echo "curl shim: missing or invalid --proto-redir '=http,https' (got '${proto_redir_val}')" >&2
  exit 2
fi
if [[ "$has_output_flag" == "true" && -z "$output_file" ]]; then
  echo "curl shim: -o/--output requires a non-empty path" >&2
  exit 2
fi
if [[ -z "$target_url" || ! "$target_url" =~ ^https?://[^[:space:]/]+(/[^[:space:]]*)?$ ]]; then
  echo "curl shim: disallowed or malformed URL '${target_url}'" >&2
  exit 3
fi

url_no_scheme="${target_url#*://}"
if [[ "$url_no_scheme" == */* ]]; then
  raw_path="/${url_no_scheme#*/}"
else
  raw_path="/"
fi
raw_path="${raw_path%%\?*}"
raw_path="${raw_path%%#*}"
rel_path="${raw_path#/}"

lower_path="$(printf '%s' "${raw_path}" | tr '[:upper:]' '[:lower:]')"
if [[ -z "${rel_path}" || "${rel_path}" == /* || "${rel_path}" == *"//"* || "${rel_path}" == *".."* || "${lower_path}" == *"%2e"* || "${lower_path}" == *"%2f"* || "${lower_path}" == *"%5c"* || "${raw_path}" == *"\\"* ]]; then
  echo "curl shim: path traversal rejected in URL '${target_url}'" >&2
  exit 3
fi

if [[ -n "${MOCK_REQ_LOG:-}" ]]; then
  printf '/%s\n' "${rel_path}" >> "${MOCK_REQ_LOG}"
fi

if [[ -z "${MOCK_DIST:-}" || ! -d "${MOCK_DIST}" ]]; then
  echo "curl shim: MOCK_DIST is unset or not a directory" >&2
  exit 22
fi

dist_real="$(cd -P "${MOCK_DIST}" && pwd)"
fixture_file="${MOCK_DIST}/${rel_path}"
if [[ -f "${fixture_file}" && ! -L "${fixture_file}" ]]; then
  fixture_parent_real="$(cd -P "$(dirname "${fixture_file}")" && pwd)"
  if [[ "${fixture_parent_real}" != "${dist_real}" && "${fixture_parent_real}" != "${dist_real}/"* ]]; then
    echo "curl shim: resolved fixture escapes MOCK_DIST" >&2
    exit 3
  fi
  if [[ "$has_output_flag" == "true" ]]; then
    cp "${fixture_file}" "${output_file}"
  else
    cat "${fixture_file}"
  fi
  exit 0
fi

exit 22
EOF
chmod 0755 "${SHIM_BIN_DIR}/curl"

probe_loopback_http() {
  if [[ "${AGY_TEST_FORCE_SANDBOX_TRANSPORT:-0}" == "1" ]]; then
    return 1
  fi
  if ! command -v curl >/dev/null 2>&1; then
    return 1
  fi
  local probe_port_file="${TEST_TMP_DIR}/probe_port.txt"
  rm -f "${probe_port_file}" "${probe_port_file}.tmp"
  python3 -c '
import http.server, os, socket, socketserver, sys

port_file = sys.argv[1]
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    p = s.getsockname()[1]
    c = socket.create_connection(("127.0.0.1", p), timeout=1.0)
    conn, _ = s.accept()
    conn.close()
    c.close()
    s.close()
except OSError:
    sys.exit(1)

class ProbeHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"OK")
    def log_message(self, format, *args):
        pass

with socketserver.TCPServer(("127.0.0.1", 0), ProbeHandler) as httpd:
    tmp_file = port_file + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write(str(httpd.server_address[1]))
    os.replace(tmp_file, port_file)
    httpd.timeout = 3.0
    httpd.handle_request()
' "${probe_port_file}" 2>/dev/null &
  PROBE_SERVER_PID=$!

  local probe_ok=1
  for _ in {1..30}; do
    if [[ -s "${probe_port_file}" ]]; then
      break
    fi
    if ! kill -0 "${PROBE_SERVER_PID}" 2>/dev/null; then
      break
    fi
    sleep 0.05
  done

  if [[ -s "${probe_port_file}" ]]; then
    local probe_port
    probe_port="$(cat "${probe_port_file}")"
    local probe_body=""
    if probe_body="$(curl -fsSL --proto '=http,https' --proto-redir '=http,https' --connect-timeout 2 --max-time 3 -- "http://127.0.0.1:${probe_port}/__probe__" 2>/dev/null)" && [[ "${probe_body}" == "OK" ]]; then
      probe_ok=0
    fi
  fi

  if kill -0 "${PROBE_SERVER_PID}" 2>/dev/null; then
    kill "${PROBE_SERVER_PID}" 2>/dev/null || true
  fi
  wait "${PROBE_SERVER_PID}" 2>/dev/null || true
  PROBE_SERVER_PID=""
  rm -f "${probe_port_file}" "${probe_port_file}.tmp"
  return "${probe_ok}"
}

TRANSPORT_MODE="loopback"
if probe_loopback_http; then
  python3 -c '
import http.server
import os
import socketserver
import sys

dist_dir = sys.argv[1]
port_file = sys.argv[2]
req_log = sys.argv[3]

class CustomHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=dist_dir, **kwargs)
    def do_GET(self):
        with open(req_log, "a", encoding="utf-8") as lf:
            lf.write(self.path + "\n")
        super().do_GET()
    def log_message(self, format, *args):
        pass

with socketserver.TCPServer(("127.0.0.1", 0), CustomHandler) as httpd:
    port = httpd.server_address[1]
    tmp_file = port_file + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write(str(port))
    os.replace(tmp_file, port_file)
    httpd.serve_forever()
' "$MOCK_DIST" "$MOCK_PORT_FILE" "$MOCK_REQ_LOG" &
  MOCK_SERVER_PID=$!

  for _ in {1..30}; do
    if [[ -s "$MOCK_PORT_FILE" ]]; then
      break
    fi
    if ! kill -0 "${MOCK_SERVER_PID}" 2>/dev/null; then
      break
    fi
    sleep 0.1
  done

  if [[ ! -s "$MOCK_PORT_FILE" ]]; then
    fail "Failed to start mock HTTP server"
    exit 1
  fi

  MOCK_PORT=$(cat "$MOCK_PORT_FILE")
  BASE_MOCK_URL="http://127.0.0.1:${MOCK_PORT}"
else
  TRANSPORT_MODE="curl-shim"
  BASE_MOCK_URL="http://127.0.0.1:18080"
  export MOCK_DIST MOCK_REQ_LOG
  export PATH="${SHIM_BIN_DIR}:${PATH}"
fi
echo "Transport Mode: ${TRANSPORT_MODE}"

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

if [[ -f "${FALLBACK_PLUGIN_DIR}/icon.png" && -d "${FALLBACK_PLUGIN_DIR}/templates" && ! -e "${FALLBACK_PLUGIN_DIR}/hooks" && ! -e "${FALLBACK_PLUGIN_DIR}/schemas" ]]; then
  pass "Branch fallback deployed 9-asset bundle (icon.png, templates) with zero hooks/ or schemas/"
else
  fail "Branch fallback 9-asset check failed"
fi

# Test 9: Complete runtime asset structure & permissions
echo "Test 9: Complete runtime asset structure and permissions"
ASSETS_REQUIRED=("plugin.json" "hooks.json" "icon.png" "README.md" "skills" "agents" "rules" "scripts" "templates")
MISSING_ASSETS=()
for asset in "${ASSETS_REQUIRED[@]}"; do
  if [[ ! -e "${DEFAULT_PLUGIN_DIR}/${asset}" ]]; then
    MISSING_ASSETS+=("$asset")
  fi
done

if [[ ${#MISSING_ASSETS[@]} -eq 0 && ! -e "${DEFAULT_PLUGIN_DIR}/hooks" && ! -e "${DEFAULT_PLUGIN_DIR}/schemas" ]]; then
  pass "All 9 canonical runtime assets (plugin.json, hooks.json, icon.png, README.md, skills, agents, rules, scripts, templates) present"
else
  fail "Canonical 9-asset structure check failed (missing=${MISSING_ASSETS[*]:-none})"
fi

# Check executable permissions
if [[ -x "${DEFAULT_PLUGIN_DIR}/scripts/enable-in-project.sh" && -x "${DEFAULT_PLUGIN_DIR}/scripts/agy-matt" ]]; then
  pass "Executable permissions (+x) preserved on scripts"
else
  fail "Executable permissions missing on installed scripts"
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
cp -R "${PLUGIN_ROOT}/templates" "${MOCK_MISSING_BRANCH_DIR}/agy-matt-main/"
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

# Test 18: [WS-DIST-01] & [CLI-03] Workspace-scoped install & --update-projects with isolated HOME
echo "Test 18: [WS-DIST-01] & [CLI-03] Workspace-scoped install & --update-projects with zero global writes"
ISOLATED_HOME_18="${TEST_TMP_DIR}/isolated_home_18"
mkdir -p "${ISOLATED_HOME_18}"

SINGLE_WS_PROJ="${TEST_TMP_DIR}/ws_dist_single_proj"
mkdir -p "${SINGLE_WS_PROJ}"
HOME="$ISOLATED_HOME_18" "$INSTALL_SCRIPT" "$SINGLE_WS_PROJ" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" >/dev/null

SINGLE_WS_PLUGIN="${SINGLE_WS_PROJ}/.agents/plugins/agy-matt"
MISSING_WS_18=()
for asset in "${ASSETS_REQUIRED[@]}"; do
  if [[ ! -e "${SINGLE_WS_PLUGIN}/${asset}" ]]; then
    MISSING_WS_18+=("$asset")
  fi
done
if [[ ${#MISSING_WS_18[@]} -eq 0 && ! -e "${SINGLE_WS_PLUGIN}/hooks" && ! -e "${SINGLE_WS_PLUGIN}/schemas" && -x "${SINGLE_WS_PLUGIN}/scripts/agy-matt" && -f "${SINGLE_WS_PLUGIN}/scripts/agy_matt/updater.py" && ! -e "${ISOLATED_HOME_18}/.gemini" && ! -e "${ISOLATED_HOME_18}/.local/bin" ]]; then
  pass "[WS-DIST-01] & [CLI-03] Single-project install deployed 9-asset bundle (+x scripts/agy-matt, updater.py) with zero global writes"
else
  fail "[WS-DIST-01] Single-project install check failed (missing=${MISSING_WS_18[*]:-none}, home_gemini=$(ls -la "${ISOLATED_HOME_18}/.gemini" 2>/dev/null || echo absent))"
fi

SCAN_WORKSPACE="${TEST_TMP_DIR}/scan_ws"
PROJ_A="${SCAN_WORKSPACE}/app-a"
PROJ_B="${SCAN_WORKSPACE}/nested/app-b"
PROJ_SYM="${SCAN_WORKSPACE}/app-symlink"
PROJ_NONE="${SCAN_WORKSPACE}/app-without-plugin"
mkdir -p "${PROJ_A}/.agents/plugins/agy-matt" "${PROJ_B}/.agents/plugins/agy-matt" "${PROJ_SYM}/.agents/plugins" "${PROJ_NONE}"
echo '{"stale":true}' > "${PROJ_A}/.agents/plugins/agy-matt/plugin.json"
echo '{"stale":true}' > "${PROJ_B}/.agents/plugins/agy-matt/plugin.json"
ln -s "/tmp/dev-agy-matt" "${PROJ_SYM}/.agents/plugins/agy-matt"

SCAN_OUT=$(HOME="$ISOLATED_HOME_18" "$INSTALL_SCRIPT" --update-projects "$SCAN_WORKSPACE" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz")
if [[ -f "${PROJ_A}/.agents/plugins/agy-matt/hooks.json" && -x "${PROJ_A}/.agents/plugins/agy-matt/scripts/agy-matt" && -f "${PROJ_A}/.agents/plugins/agy-matt/scripts/agy_matt/updater.py" && \
      -f "${PROJ_B}/.agents/plugins/agy-matt/hooks.json" && -x "${PROJ_B}/.agents/plugins/agy-matt/scripts/agy-matt" && -f "${PROJ_B}/.agents/plugins/agy-matt/scripts/agy_matt/updater.py" && \
      -L "${PROJ_SYM}/.agents/plugins/agy-matt" && ! -d "${PROJ_NONE}/.agents/plugins/agy-matt" && \
      ! -e "${ISOLATED_HOME_18}/.gemini" && ! -e "${ISOLATED_HOME_18}/.local/bin" ]]; then
  pass "[WS-DIST-01] --update-projects updated all physical project installs, skipped symlink, ignored unrelated projects, and created zero global artifacts"
else
  fail "--update-projects failed (out: $SCAN_OUT)"
fi

# Test 19: [ERR-WS-DIST-01] Fail-fast rejection of --global / -g with zero network fetches or FS mutations
echo "Test 19: [ERR-WS-DIST-01] Hard exit-1 rejection of --global and -g"
ERR_HOME_19="${TEST_TMP_DIR}/err_home_19"
ERR_PROJ_19="${TEST_TMP_DIR}/err_proj_19"
ERR_SCAN_19="${TEST_TMP_DIR}/err_scan_19"
mkdir -p "${ERR_HOME_19}" "${ERR_PROJ_19}" "${ERR_SCAN_19}/app/.agents/plugins/agy-matt"
echo '{"stale":true}' > "${ERR_SCAN_19}/app/.agents/plugins/agy-matt/plugin.json"

REQ_COUNT_BEFORE=$(wc -l < "$MOCK_REQ_LOG")
ERR_19_ALL_OK=true

for flag_case in "long:--global" "short:-g" "combo:-g --update-projects ${ERR_SCAN_19}" "target:${ERR_PROJ_19} --global"; do
  case_label="${flag_case%%:*}"
  case_args="${flag_case#*:}"
  set +e
  # shellcheck disable=SC2086
  ERR_19_STDERR=$(HOME="$ERR_HOME_19" "$INSTALL_SCRIPT" $case_args --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz" 2>&1 >/dev/null)
  ERR_19_CODE=$?
  set -e
  if [[ "$ERR_19_CODE" -ne 1 ]]; then
    fail "[ERR-WS-DIST-01] Case '${case_label}' expected exit 1, got ${ERR_19_CODE}"
    ERR_19_ALL_OK=false
  elif [[ ! "$ERR_19_STDERR" =~ (Error|prohibited|Global|global) || ! "$ERR_19_STDERR" =~ (\.agents/plugins/agy-matt|workspace|uninstall\.sh) ]]; then
    fail "[ERR-WS-DIST-01] Case '${case_label}' stderr lacked actionable workspace remediation (got: ${ERR_19_STDERR})"
    ERR_19_ALL_OK=false
  fi
done

REQ_COUNT_AFTER=$(wc -l < "$MOCK_REQ_LOG")
if [[ "$ERR_19_ALL_OK" == "true" && "$REQ_COUNT_BEFORE" -eq "$REQ_COUNT_AFTER" && \
      ! -e "${ERR_HOME_19}/.gemini" && ! -e "${ERR_HOME_19}/.local/bin" && \
      ! -e "${ERR_PROJ_19}/.agents" && ! -e "${ERR_SCAN_19}/app/.agents/plugins/agy-matt/hooks.json" ]]; then
  pass "[ERR-WS-DIST-01] Rejected --global, -g, and -g --update-projects with exit 1, actionable stderr, zero network fetches, and zero filesystem mutations"
else
  fail "[ERR-WS-DIST-01] Failed isolation check (reqs_before=${REQ_COUNT_BEFORE}, reqs_after=${REQ_COUNT_AFTER})"
fi

# Test 19b: [EDGE-WS-DIST-01] --update-projects on empty scan root & legacy-symlink-only scan root
echo "Test 19b: [EDGE-WS-DIST-01] --update-projects boundary handling on empty and symlink-only scan roots"
EDGE_HOME_19B="${TEST_TMP_DIR}/edge_home_19b"
EMPTY_SCAN_19B="${TEST_TMP_DIR}/empty_scan_19b"
SYM_SCAN_19B="${TEST_TMP_DIR}/sym_scan_19b"
mkdir -p "${EDGE_HOME_19B}" "${EMPTY_SCAN_19B}" "${SYM_SCAN_19B}/legacy-app/.agents/plugins"
ln -s "/tmp/nonexistent-legacy-agy-matt" "${SYM_SCAN_19B}/legacy-app/.agents/plugins/agy-matt"

EMPTY_SCAN_OUT=$(HOME="$EDGE_HOME_19B" "$INSTALL_SCRIPT" --update-projects "$EMPTY_SCAN_19B" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz")
SYM_SCAN_OUT=$(HOME="$EDGE_HOME_19B" "$INSTALL_SCRIPT" --update-projects "$SYM_SCAN_19B" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz")

if echo "$EMPTY_SCAN_OUT" | grep -q "Projects Scan Summary: 0 updated, 0 skipped." && \
   echo "$SYM_SCAN_OUT" | grep -q "Projects Scan Summary: 0 updated, 1 skipped." && \
   [[ -L "${SYM_SCAN_19B}/legacy-app/.agents/plugins/agy-matt" && ! -e "${EDGE_HOME_19B}/.gemini" && ! -e "${EDGE_HOME_19B}/.local/bin" ]]; then
  pass "[EDGE-WS-DIST-01] --update-projects exited 0 with accurate Projects Scan Summary on empty and symlink-only roots and zero global touches"
else
  fail "[EDGE-WS-DIST-01] Boundary scan failed (empty_out=${EMPTY_SCAN_OUT}, sym_out=${SYM_SCAN_OUT})"
fi

# Test 20: [PARITY-01] & [PARITY-03] & [EDGE-PARITY-02] Branch fallback deploys executable agy-matt, strips agy_matt/__pycache__, and cleans obsolete modules
echo "Test 20: [PARITY-01] & [PARITY-03] & [EDGE-PARITY-02] Branch fallback 9-asset parity, recursive bytecode purge, and upgrade cleanup"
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
cp -R "${PLUGIN_ROOT}/templates" "${MOCK_P3_BRANCH}/agy-matt-main/"
mkdir -p "${MOCK_P3_BRANCH}/agy-matt-main/scripts/agy_matt/__pycache__" "${MOCK_P3_BRANCH}/agy-matt-main/scripts/internal/__pycache__"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/agy_matt/__pycache__/cli.cpython-310.pyc"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/agy_matt/stale.pyc"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/internal/__pycache__/old.cpython-310.pyc"
touch "${MOCK_P3_BRANCH}/agy-matt-main/scripts/internal/old.pyc"
tar -czf "${MOCK_DIST}/parity03_branch.tar.gz" -C "$MOCK_P3_BRANCH" agy-matt-main

PROJ_EDGE_UPGRADE="${TEST_TMP_DIR}/proj_edge_upgrade"
mkdir -p "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/scripts/agy_matt/__pycache__"
mkdir -p "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/hooks" "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/schemas"
echo "legacy" > "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/hooks/research-cache.sh"
echo "{}" > "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/schemas/workflow-schema.json"
echo "obsolete = True" > "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/scripts/agy_matt/obsolete_module.py"
touch "${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt/scripts/agy_matt/__pycache__/obsolete_module.cpython-310.pyc"

"$INSTALL_SCRIPT" "$PROJ_EDGE_UPGRADE" \
  --release-url "${BASE_MOCK_URL}/non-existent-release.tar.gz" \
  --branch-url "${BASE_MOCK_URL}/parity03_branch.tar.gz" >/dev/null

UPGRADED_PLUGIN="${PROJ_EDGE_UPGRADE}/.agents/plugins/agy-matt"
UPG_PYCACHE=$(find "${UPGRADED_PLUGIN}/scripts" -type d -name "__pycache__" | wc -l)
UPG_PYC=$(find "${UPGRADED_PLUGIN}/scripts" -type f -name "*.pyc" | wc -l)
UPG_MISSING=()
for asset in "${ASSETS_REQUIRED[@]}"; do
  if [[ ! -e "${UPGRADED_PLUGIN}/${asset}" ]]; then
    UPG_MISSING+=("$asset")
  fi
done
if [[ ${#UPG_MISSING[@]} -eq 0 && ! -e "${UPGRADED_PLUGIN}/hooks" && ! -e "${UPGRADED_PLUGIN}/schemas" && -x "${UPGRADED_PLUGIN}/scripts/agy-matt" && -x "${UPGRADED_PLUGIN}/scripts/adaptive-gate.sh" && -f "${UPGRADED_PLUGIN}/scripts/agy_matt/__init__.py" && -f "${UPGRADED_PLUGIN}/scripts/agy_matt/updater.py" && ! -e "${UPGRADED_PLUGIN}/scripts/agy_matt/obsolete_module.py" && "$UPG_PYCACHE" -eq 0 && "$UPG_PYC" -eq 0 ]]; then
  pass "Branch fallback & upgrade deployed 9 assets, +x scripts, purged __pycache__/*.pyc, and removed legacy hooks/schemas/obsolete_module.py"
else
  fail "Upgrade/parity check failed (missing=${UPG_MISSING[*]:-none}, pycache=${UPG_PYCACHE}, pyc=${UPG_PYC}, obsolete=$(ls -la "${UPGRADED_PLUGIN}/scripts/agy_matt/obsolete_module.py" 2>/dev/null || echo gone))"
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

# Test 22: [SEC-01] Input validation, URL scheme restriction, git clone --, and symlink confinement
echo "Test 22: [SEC-01] Input validation, URL scheme restriction, git clone --, and symlink confinement"
SEC01_PROJ="${TEST_TMP_DIR}/sec01_proj"
mkdir -p "${SEC01_PROJ}"
REQ_BEFORE_SEC01=$(wc -l < "$MOCK_REQ_LOG")
SEC01_OK=true

check_sec01_reject() {
  local label="$1"
  shift
  set +e
  local out
  out=$("$INSTALL_SCRIPT" "$SEC01_PROJ" "$@" 2>&1)
  local rc=$?
  set -e
  if [[ "$rc" -eq 0 ]]; then
    fail "[SEC-01] Expected rejection for ${label}, but exited 0 (out: ${out})"
    SEC01_OK=false
  fi
}

check_sec01_reject "repo traversal .." --repo "../evil" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "repo dot segment" --repo "./evil" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "repo shell metachar" --repo "owner/repo;id" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "branch traversal .." --branch "../escape" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "branch leading dash" --branch "-upload-pack=evil" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "branch double slash" --branch "main//sub" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "branch .lock suffix" --branch "main.lock" --release-url "${BASE_MOCK_URL}/agy-matt.tar.gz"
check_sec01_reject "base-url file://" --base-url "file:///etc/passwd"
check_sec01_reject "release-url ftp://" --release-url "ftp://example.com/a.tar.gz"
check_sec01_reject "branch-url javascript:" --branch-url "javascript:alert(1)"

set +e
ENV_OVERRIDE_ERR=$(AGY_MATT_RELEASE_URL="file:///etc/passwd" "$INSTALL_SCRIPT" "$SEC01_PROJ" 2>&1)
ENV_OVERRIDE_RC=$?
set -e
if [[ "$ENV_OVERRIDE_RC" -eq 0 ]]; then
  fail "[SEC-01] Expected rejection for AGY_MATT_RELEASE_URL=file:///etc/passwd, got exit 0"
  SEC01_OK=false
fi

set +e
ENV_BRANCH_ERR=$(AGY_MATT_BRANCH_URL="gopher://evil.example/a.tar.gz" "$INSTALL_SCRIPT" "$SEC01_PROJ" 2>&1)
ENV_BRANCH_RC=$?
set -e
if [[ "$ENV_BRANCH_RC" -eq 0 ]]; then
  fail "[SEC-01] Expected rejection for AGY_MATT_BRANCH_URL=gopher://..., got exit 0"
  SEC01_OK=false
fi

REQ_AFTER_SEC01=$(wc -l < "$MOCK_REQ_LOG")
if [[ "$SEC01_OK" == "true" && "$REQ_BEFORE_SEC01" -eq "$REQ_AFTER_SEC01" ]]; then
  pass "[SEC-01] Rejected malicious --repo, --branch, --base-url, --release-url, --branch-url, and env overrides with zero network requests"
else
  fail "[SEC-01] Input validation failed (reqs_before=${REQ_BEFORE_SEC01}, reqs_after=${REQ_AFTER_SEC01})"
fi

# Verify git clone fallback passes '--' before repo URL and rejects escaping symlinks
SEC01_GIT_BIN="${TEST_TMP_DIR}/sec01_git_bin"
SEC01_GIT_ARGS_LOG="${TEST_TMP_DIR}/sec01_git_args.log"
SEC01_GIT_SRC="${TEST_TMP_DIR}/sec01_git_src"
mkdir -p "${SEC01_GIT_BIN}"
cp -R "${MOCK_BRANCH_DIR}/agy-matt-main" "${SEC01_GIT_SRC}"

cat << 'EOF' > "${SEC01_GIT_BIN}/gh"
#!/usr/bin/env bash
exit 1
EOF
chmod +x "${SEC01_GIT_BIN}/gh"

cat << EOF > "${SEC01_GIT_BIN}/git"
#!/usr/bin/env python3
import shutil, sys
with open(${SEC01_GIT_ARGS_LOG@Q}, "w", encoding="utf-8") as f:
    f.write("\n".join(sys.argv[1:]) + "\n")
if len(sys.argv) >= 2 and sys.argv[1] == "clone":
    shutil.copytree(${SEC01_GIT_SRC@Q}, sys.argv[-1], symlinks=True)
    sys.exit(0)
sys.exit(1)
EOF
chmod +x "${SEC01_GIT_BIN}/git"

SEC01_GIT_PROJ="${TEST_TMP_DIR}/sec01_git_proj"
mkdir -p "${SEC01_GIT_PROJ}"
PATH="${SEC01_GIT_BIN}:${PATH}" "$INSTALL_SCRIPT" "$SEC01_GIT_PROJ" --base-url "${BASE_MOCK_URL}" >/dev/null

if grep -qx -- "--" "${SEC01_GIT_ARGS_LOG}" && [[ -f "${SEC01_GIT_PROJ}/.agents/plugins/agy-matt/plugin.json" ]]; then
  pass "[SEC-01] git clone fallback enforces '--' separator before repository URL"
else
  fail "[SEC-01] git clone fallback missing '--' separator (args: $(cat "${SEC01_GIT_ARGS_LOG}" 2>/dev/null || true))"
fi

# Escaping symlink in cloned repository must be rejected before installation
ln -s "/etc/hosts" "${SEC01_GIT_SRC}/skills/escape_link"
SEC01_SYM_PROJ="${TEST_TMP_DIR}/sec01_sym_proj"
mkdir -p "${SEC01_SYM_PROJ}"
set +e
SEC01_SYM_OUT=$(PATH="${SEC01_GIT_BIN}:${PATH}" "$INSTALL_SCRIPT" "$SEC01_SYM_PROJ" --base-url "${BASE_MOCK_URL}" 2>&1)
SEC01_SYM_RC=$?
set -e
if [[ "$SEC01_SYM_RC" -ne 0 && ! -e "${SEC01_SYM_PROJ}/.agents/plugins/agy-matt" ]]; then
  pass "[SEC-01] Rejected escaping symlink in git-clone fallback without installing into target"
else
  fail "[SEC-01] Failed to reject escaping symlink in git-clone fallback (rc=${SEC01_SYM_RC}, out=${SEC01_SYM_OUT})"
fi

# Test 23: [EDGE-PARITY-03] Release tarball upgrade strips legacy hooks/ and schemas/ from both existing consumer & legacy release archive
echo "Test 23: [EDGE-PARITY-03] Idempotent 9-asset upgrade cleans legacy hooks/ and schemas/"
MOCK_LEGACY_REL="${TEST_TMP_DIR}/mock_legacy_rel"
mkdir -p "${MOCK_LEGACY_REL}/hooks" "${MOCK_LEGACY_REL}/schemas"
cp -R "${MOCK_BRANCH_DIR}/agy-matt-main/"* "${MOCK_LEGACY_REL}/"
echo "#!/usr/bin/env bash" > "${MOCK_LEGACY_REL}/hooks/research-cache.sh"
echo "{}" > "${MOCK_LEGACY_REL}/schemas/workflow-schema.json"
tar -czf "${MOCK_DIST}/legacy_11_release.tar.gz" -C "${MOCK_LEGACY_REL}" .

EDGE_P03_PROJ="${TEST_TMP_DIR}/edge_parity03_proj"
mkdir -p "${EDGE_P03_PROJ}/.agents/plugins/agy-matt/hooks" "${EDGE_P03_PROJ}/.agents/plugins/agy-matt/schemas" "${EDGE_P03_PROJ}/.scratch"
echo "legacy" > "${EDGE_P03_PROJ}/.agents/plugins/agy-matt/hooks/old.sh"
echo "{}" > "${EDGE_P03_PROJ}/.agents/plugins/agy-matt/schemas/old.json"
echo "live" > "${EDGE_P03_PROJ}/.scratch/keep.txt"

"$INSTALL_SCRIPT" "$EDGE_P03_PROJ" --release-url "${BASE_MOCK_URL}/legacy_11_release.tar.gz" >/dev/null
EDGE_P03_PLUG="${EDGE_P03_PROJ}/.agents/plugins/agy-matt"
if [[ ! -e "${EDGE_P03_PLUG}/hooks" && ! -e "${EDGE_P03_PLUG}/schemas" && -f "${EDGE_P03_PLUG}/plugin.json" && -f "${EDGE_P03_PROJ}/.scratch/keep.txt" ]]; then
  pass "[EDGE-PARITY-03] scripts/install.sh stripped legacy hooks/ and schemas/ while preserving live state"
else
  fail "[EDGE-PARITY-03] scripts/install.sh retained legacy hooks/ or schemas/"
fi

# Test 24: [ERR-TRANS-01] & [EDGE-TRANS-01] Validating curl shim security checks and request log verification
echo "Test 24: [ERR-TRANS-01] & [EDGE-TRANS-01] Validating curl shim security invariants and request log parity"
SHIM_NEG_OUT="${TEST_TMP_DIR}/shim_neg_out.bin"
SHIM_NEG_LOG="${TEST_TMP_DIR}/shim_neg.log"
: > "${SHIM_NEG_LOG}"
SHIM_NEG_OK=true

if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/agy-matt.tar.gz" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted invocation missing --proto '=http,https'"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/agy-matt.tar.gz" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted invocation missing --proto-redir '=http,https'"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=file' --proto '=http,https' --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/agy-matt.tar.gz" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted conflicting --proto '=file'"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=file,http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/agy-matt.tar.gz" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted permissive --proto-redir '=file,http,https'"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=http,https' -o "" -- "http://127.0.0.1:18080/agy-matt.tar.gz" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted empty -o path"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "file:///etc/passwd" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted file:// URL"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/../etc/passwd" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted '..' path traversal URL"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/%2e%2e/etc/passwd" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted percent-encoded traversal URL"
  SHIM_NEG_OK=false
fi
if MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="${SHIM_NEG_LOG}" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080//etc/passwd" >/dev/null 2>&1; then
  fail "[ERR-TRANS-01] curl shim accepted double-slash URL"
  SHIM_NEG_OK=false
fi
if [[ -s "${SHIM_NEG_LOG}" ]]; then
  fail "[ERR-TRANS-01] curl shim logged rejected requests: $(cat "${SHIM_NEG_LOG}")"
  SHIM_NEG_OK=false
fi
set +e
MOCK_DIST="${MOCK_DIST}" MOCK_REQ_LOG="" "${SHIM_BIN_DIR}/curl" -fsSL --proto '=http,https' --proto-redir '=http,https' -o "${SHIM_NEG_OUT}" -- "http://127.0.0.1:18080/missing-404.tar.gz" >/dev/null 2>&1
SHIM_404_RC=$?
set -e
if [[ "${SHIM_404_RC}" -ne 22 ]]; then
  fail "[ERR-TRANS-01] curl shim expected exit 22 on 404 miss, got ${SHIM_404_RC}"
  SHIM_NEG_OK=false
fi
if [[ "${SHIM_NEG_OK}" == "true" ]]; then
  pass "[ERR-TRANS-01] Validating curl shim rejected missing/invalid --proto flags, empty -o, file://, traversal/double-slash URLs with zero log entries, and returned exit 22 on 404"
fi

if grep -Fxq "/agy-matt.tar.gz" "${MOCK_REQ_LOG}" && grep -Fxq "/non-existent-release.tar.gz" "${MOCK_REQ_LOG}" && grep -Fxq "/main.tar.gz" "${MOCK_REQ_LOG}" && [[ "${SHIM_BIN_DIR}" == "${TEST_TMP_DIR}/"* ]]; then
  pass "[EDGE-TRANS-01] Request log captured expected 200/404 paths and shim directory is confined to TEST_TMP_DIR"
else
  fail "[EDGE-TRANS-01] Request log missing expected entries (log: $(cat "${MOCK_REQ_LOG}" 2>/dev/null || true))"
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "$FAILED_COUNT" -gt 0 ]]; then
  exit 1
fi
exit 0
