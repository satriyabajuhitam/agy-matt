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
if echo "$HELP_OUT" | grep -q "Workspace-Level Plugin" && echo "$HELP_OUT" | grep -q -- "--from-local" && ! echo "$HELP_OUT" | grep -qE -- "--dev|--symlink"; then
  pass "--help displays usage with --from-local and without retired --dev/--symlink"
else
  fail "--help did not output expected text or still advertised retired flags"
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
MISSING_CANONICAL=()
for asset in "${CANONICAL_9_ASSETS[@]}"; do
  if [[ ! -e "${PLUGIN_TARGET}/${asset}" ]]; then
    MISSING_CANONICAL+=("${asset}")
  fi
done
if [[ ${#MISSING_CANONICAL[@]} -eq 0 && ! -e "${PLUGIN_TARGET}/hooks" && ! -e "${PLUGIN_TARGET}/schemas" ]]; then
  pass "All 9 canonical runtime assets present in enable-in-project copy (zero hooks/ or schemas/)"
else
  fail "Canonical 9-asset parity check failed in enable-in-project copy (missing=${MISSING_CANONICAL[*]:-none})"
fi

if [[ -e "${PLUGIN_TARGET}/tests" || -e "${PLUGIN_TARGET}/docs" || -e "${PLUGIN_TARGET}/GLOSSARY.md" ]]; then
  fail "Authoring artifacts leaked into enable-in-project copy"
else
  pass "Zero authoring artifacts leaked into enable-in-project copy"
fi

if [[ -x "${PLUGIN_TARGET}/scripts/adaptive-gate.sh" && -x "${PLUGIN_TARGET}/scripts/agy-matt" ]]; then
  pass "Executable permissions verified on scripts"
else
  fail "Executable permissions missing on enable-in-project scripts"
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

# Prepare mock GitHub release tarball + dual-mode transport for [SELF-HOST-01], [ERR-SELF-HOST-02], [TRANS-02]
MOCK_DIST="${TEST_TMP_DIR}/mock_dist"
MOCK_BUNDLE_SRC="${TEST_TMP_DIR}/mock_release_src"
MOCK_REQ_LOG="${TEST_TMP_DIR}/mock_requests.log"
SHIM_BIN_DIR="${TEST_TMP_DIR}/shim_bin"
mkdir -p "${MOCK_DIST}" "${MOCK_BUNDLE_SRC}" "${SHIM_BIN_DIR}"
: > "${MOCK_REQ_LOG}"
for asset in "${CANONICAL_9_ASSETS[@]}"; do
  cp -R "${PLUGIN_ROOT}/${asset}" "${MOCK_BUNDLE_SRC}/${asset}"
done
find "${MOCK_BUNDLE_SRC}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "${MOCK_BUNDLE_SRC}" -type f -name "*.pyc" -delete 2>/dev/null || true
echo "ORIGIN_MAIN_RELEASE_MARKER" > "${MOCK_BUNDLE_SRC}/skills/tdd/release_origin.txt"
tar -czf "${MOCK_DIST}/agy-matt.tar.gz" -C "${MOCK_BUNDLE_SRC}" .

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
  MOCK_PORT_FILE="${TEST_TMP_DIR}/mock_port.txt"
  python3 -c '
import http.server
import os
import socketserver
import sys

dist_dir = sys.argv[1]
port_file = sys.argv[2]
req_log = sys.argv[3]

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=dist_dir, **kwargs)
    def do_GET(self):
        with open(req_log, "a", encoding="utf-8") as lf:
            lf.write(self.path + "\n")
        super().do_GET()
    def log_message(self, format, *args):
        pass

with socketserver.TCPServer(("127.0.0.1", 0), QuietHandler) as httpd:
    port = httpd.server_address[1]
    tmp_file = port_file + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write(str(port))
    os.replace(tmp_file, port_file)
    httpd.serve_forever()
' "${MOCK_DIST}" "${MOCK_PORT_FILE}" "${MOCK_REQ_LOG}" &
  MOCK_SERVER_PID=$!

  for _ in {1..30}; do
    if [[ -s "${MOCK_PORT_FILE}" ]]; then
      break
    fi
    if ! kill -0 "${MOCK_SERVER_PID}" 2>/dev/null; then
      break
    fi
    sleep 0.1
  done
  if [[ ! -s "${MOCK_PORT_FILE}" ]]; then
    fail "Failed to start mock HTTP server for self-hosting tests"
    exit 1
  fi
  MOCK_PORT=$(cat "${MOCK_PORT_FILE}")
  BASE_MOCK_URL="http://127.0.0.1:${MOCK_PORT}"
else
  TRANSPORT_MODE="curl-shim"
  BASE_MOCK_URL="http://127.0.0.1:18080"
  export MOCK_DIST MOCK_REQ_LOG
  export PATH="${SHIM_BIN_DIR}:${PATH}"
fi
echo "Transport Mode: ${TRANSPORT_MODE}"

# Helper to construct an isolated mock agy-matt authoring repository
create_mock_authoring_repo() {
  local dest="$1"
  mkdir -p "${dest}"
  for asset in "${CANONICAL_9_ASSETS[@]}"; do
    cp -R "${PLUGIN_ROOT}/${asset}" "${dest}/${asset}"
  done
  mkdir -p "${dest}/tests" "${dest}/evals" "${dest}/docs" "${dest}/.scratch"
  echo "test" > "${dest}/tests/test_dummy.sh"
  echo "{}" > "${dest}/evals/eval.json"
  echo "# doc" > "${dest}/docs/guide.md"
  echo "# scratch" > "${dest}/.scratch/note.md"
  cat << 'EOF' > "${dest}/.gitignore"
.agents/
.scratch/
__pycache__/
*.py[cod]
EOF
  git -C "${dest}" init -q -b main
  git -C "${dest}" config user.name "Test Author"
  git -C "${dest}" config user.email "author@example.com"
  git -C "${dest}" add -A
  git -C "${dest}" commit -m "init authoring repo" -q
}

# Test 9: [SELF-HOST-01] Self-hosting activation in authoring repository installs isolated physical bundle from GitHub by default
echo "Test 9: [SELF-HOST-01] Self-hosting default delegates to scripts/install.sh (physical 9-asset bundle)"
SELFHOST_GH_REPO="${TEST_TMP_DIR}/selfhost_gh_repo"
create_mock_authoring_repo "${SELFHOST_GH_REPO}"
git -C "${SELFHOST_GH_REPO}" checkout -q -b feat/test-branch
echo "FEATURE_BRANCH_ONLY_EDIT" > "${SELFHOST_GH_REPO}/skills/tdd/feature_only.txt"
git -C "${SELFHOST_GH_REPO}" add skills/tdd/feature_only.txt
git -C "${SELFHOST_GH_REPO}" commit -m "feature branch edit" -q

set +e
SELF_GH_OUT=$(
  cd "${SELFHOST_GH_REPO}" && \
  AGY_MATT_RELEASE_URL="${BASE_MOCK_URL}/agy-matt.tar.gz" \
  AGY_MATT_BRANCH_URL="${BASE_MOCK_URL}/missing-branch.tar.gz" \
  ./scripts/enable-in-project.sh . 2>&1
)
SELF_GH_EXIT=$?
set -e

SELF_GH_TARGET="${SELFHOST_GH_REPO}/.agents/plugins/agy-matt"
if [[ "$SELF_GH_EXIT" -eq 0 && -d "$SELF_GH_TARGET" && ! -L "$SELF_GH_TARGET" && -f "${SELF_GH_TARGET}/plugin.json" ]]; then
  pass "[SELF-HOST-01] Default self-hosting installed standalone physical bundle (not a symlink)"
else
  fail "[SELF-HOST-01] Default self-hosting failed (exit=${SELF_GH_EXIT}, out=${SELF_GH_OUT})"
fi

SELF_GH_MISSING=()
for asset in "${CANONICAL_9_ASSETS[@]}"; do
  if [[ ! -e "${SELF_GH_TARGET}/${asset}" ]]; then
    SELF_GH_MISSING+=("${asset}")
  fi
done
if [[ ${#SELF_GH_MISSING[@]} -eq 0 && ! -e "${SELF_GH_TARGET}/hooks" && ! -e "${SELF_GH_TARGET}/schemas" && -f "${SELF_GH_TARGET}/skills/tdd/release_origin.txt" && ! -e "${SELF_GH_TARGET}/skills/tdd/feature_only.txt" ]]; then
  pass "[SELF-HOST-01] Self-hosting bundle installed 9 assets from GitHub release decoupled from feature-branch edits"
else
  fail "[SELF-HOST-01] Self-hosting bundle asset or decoupling check failed (missing=${SELF_GH_MISSING[*]:-none})"
fi

if [[ -z "$(git -C "${SELFHOST_GH_REPO}" status --porcelain)" ]] && (cd "${SELFHOST_GH_REPO}" && ./scripts/enable-in-project.sh . --verify >/dev/null 2>&1); then
  pass "[SELF-HOST-01] git status clean and --verify exits 0 on physical self-hosting bundle"
else
  fail "[SELF-HOST-01] git status dirty or --verify failed"
fi

# Test 10: [SELF-HOST-02] Explicit --from-local stages externally via mktemp -d without recursive .agents copy
echo "Test 10: [SELF-HOST-02] Explicit --from-local self-hosting opt-in stages externally via mktemp -d"
SELFHOST_LOCAL_REPO="${TEST_TMP_DIR}/selfhost_local_repo"
create_mock_authoring_repo "${SELFHOST_LOCAL_REPO}"
mkdir -p "${SELFHOST_LOCAL_REPO}/.agents/plugins/agy-matt"
echo "stale_old_bundle" > "${SELFHOST_LOCAL_REPO}/.agents/plugins/agy-matt/stale.txt"
echo "keep_other_agent_file" > "${SELFHOST_LOCAL_REPO}/.agents/other.txt"
echo "UNCOMMITTED_LOCAL_SKILL_EDIT" > "${SELFHOST_LOCAL_REPO}/skills/tdd/local_uncommitted.txt"
printf '#!/usr/bin/env python3\n# LOCAL_UNCOMMITTED_SCRIPT_EDIT\nprint("local")\n' > "${SELFHOST_LOCAL_REPO}/scripts/agy-matt"
chmod 644 "${SELFHOST_LOCAL_REPO}/scripts/agy-matt"
mkdir -p "${SELFHOST_LOCAL_REPO}/scripts/agy_matt/__pycache__"
touch "${SELFHOST_LOCAL_REPO}/scripts/agy_matt/__pycache__/cached.cpython-312.pyc"
touch "${SELFHOST_LOCAL_REPO}/scripts/agy_matt/stale.pyc"

LOCAL_CUSTOM_TMP="${TEST_TMP_DIR}/local_custom_tmp"
mkdir -p "${LOCAL_CUSTOM_TMP}"

set +e
SELF_LOCAL_OUT=$(
  cd "${SELFHOST_LOCAL_REPO}" && \
  TMPDIR="${LOCAL_CUSTOM_TMP}" \
  ./scripts/enable-in-project.sh . --from-local 2>&1
)
SELF_LOCAL_EXIT=$?
set -e

SELF_LOCAL_TARGET="${SELFHOST_LOCAL_REPO}/.agents/plugins/agy-matt"
LOCAL_PYCACHE=$(find "${SELF_LOCAL_TARGET}" -type d -name "__pycache__" 2>/dev/null | wc -l)
LOCAL_PYC=$(find "${SELF_LOCAL_TARGET}" -type f -name "*.pyc" 2>/dev/null | wc -l)
LEFTOVER_STAGE=$(find "${LOCAL_CUSTOM_TMP}" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)

if [[ "$SELF_LOCAL_EXIT" -eq 0 && -d "$SELF_LOCAL_TARGET" && ! -L "$SELF_LOCAL_TARGET" && \
      -f "${SELF_LOCAL_TARGET}/skills/tdd/local_uncommitted.txt" && \
      -x "${SELF_LOCAL_TARGET}/scripts/agy-matt" && ! -e "${SELF_LOCAL_TARGET}/hooks" && ! -e "${SELF_LOCAL_TARGET}/schemas" ]] && \
   grep -q "LOCAL_UNCOMMITTED_SCRIPT_EDIT" "${SELF_LOCAL_TARGET}/scripts/agy-matt"; then
  pass "[SELF-HOST-02] --from-local installed uncommitted local changes with +x scripts and zero hooks/schemas"
else
  fail "[SELF-HOST-02] --from-local failed (exit=${SELF_LOCAL_EXIT}, out=${SELF_LOCAL_OUT})"
fi

if [[ ! -e "${SELF_LOCAL_TARGET}/.agents" && ! -e "${SELF_LOCAL_TARGET}/tests" && ! -e "${SELF_LOCAL_TARGET}/evals" && \
      ! -e "${SELF_LOCAL_TARGET}/docs" && ! -e "${SELF_LOCAL_TARGET}/.git" && ! -e "${SELF_LOCAL_TARGET}/.scratch" && \
      ! -e "${SELF_LOCAL_TARGET}/stale.txt" && "$LOCAL_PYCACHE" -eq 0 && "$LOCAL_PYC" -eq 0 && \
      "$LEFTOVER_STAGE" -eq 0 && -f "${SELFHOST_LOCAL_REPO}/.agents/other.txt" ]]; then
  pass "[SELF-HOST-02] Zero recursive .agents/, zero authoring dirs, zero bytecode caches, and clean mktemp staging"
else
  fail "[SELF-HOST-02] Isolation or cleanup assertion failed (pycache=${LOCAL_PYCACHE}, pyc=${LOCAL_PYC}, leftover=${LEFTOVER_STAGE})"
fi

# Verification Diagnostic (--verify) baseline
echo "Test 10b: Verification Diagnostic (--verify) missing vs healthy physical directory"
VERIFY_PROJ="${TEST_TMP_DIR}/verify_project"
mkdir -p "$VERIFY_PROJ"

# Case A: Plugin not installed -> verify must fail (exit code 1)
if "$ENABLE_SCRIPT" "$VERIFY_PROJ" --verify >/dev/null 2>&1; then
  fail "--verify should have failed on non-installed project"
else
  pass "--verify cleanly failed on project without agy-matt"
fi

# Case B: Healthy physical directory -> verify must pass (exit code 0)
"$ENABLE_SCRIPT" "$VERIFY_PROJ" --path "$PLUGIN_ROOT" >/dev/null
if "$ENABLE_SCRIPT" "$VERIFY_PROJ" --verify >/dev/null 2>&1; then
  pass "--verify cleanly succeeded on healthy physical directory"
else
  fail "--verify failed on healthy physical directory"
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

# Test 12: [SELF-HOST-03] Consumer --copy default and --submodule initialization + --verify
echo "Test 12: [SELF-HOST-03] Consumer --copy default and --submodule initialization + --verify"
TRANS_PROJ="${TEST_TMP_DIR}/trans_project"
mkdir -p "$TRANS_PROJ"
git -C "$TRANS_PROJ" init -q -b main
git -C "$TRANS_PROJ" config user.name "Test User"
git -C "$TRANS_PROJ" config user.email "test@example.com"
touch "${TRANS_PROJ}/README.md"
git -C "$TRANS_PROJ" add README.md
git -C "$TRANS_PROJ" commit -m "init" -q

# Step A: Default --copy installs clean physical bundle without .gitignore pollution and passes --verify
"$ENABLE_SCRIPT" "$TRANS_PROJ" --path "$PLUGIN_ROOT" >/dev/null
if [[ -d "${TRANS_PROJ}/.agents/plugins/agy-matt" && ! -L "${TRANS_PROJ}/.agents/plugins/agy-matt" ]] && \
   [[ ! -f "${TRANS_PROJ}/.gitignore" || ! $(grep -Fxq ".agents/plugins/agy-matt" "${TRANS_PROJ}/.gitignore" 2>/dev/null) ]] && \
   "$ENABLE_SCRIPT" "$TRANS_PROJ" --verify >/dev/null 2>&1; then
  pass "[SELF-HOST-03] Consumer default --copy installed physical bundle without .gitignore pollution and passed --verify"
else
  fail "[SELF-HOST-03] Consumer default --copy or --verify failed"
fi

# Step B: Transition to --submodule mode -> initializes submodule cleanly and passes --verify
DUMMY_REMOTE="${TEST_TMP_DIR}/dummy_remote.git"
git init --bare -q "$DUMMY_REMOTE"
git clone -q "$PLUGIN_ROOT" "${TEST_TMP_DIR}/dummy_clone"
git -C "${TEST_TMP_DIR}/dummy_clone" remote set-url origin "$DUMMY_REMOTE"
git -C "${TEST_TMP_DIR}/dummy_clone" push -q origin HEAD:main

"$ENABLE_SCRIPT" "$TRANS_PROJ" --submodule --repo "$DUMMY_REMOTE" >/dev/null

if [[ -d "${TRANS_PROJ}/.agents/plugins/agy-matt/.git" || -f "${TRANS_PROJ}/.agents/plugins/agy-matt/.git" ]] && \
   [[ -f "${TRANS_PROJ}/.agents/plugins/agy-matt/plugin.json" ]] && \
   "$ENABLE_SCRIPT" "$TRANS_PROJ" --verify >/dev/null 2>&1; then
  pass "[SELF-HOST-03] Consumer --submodule initialized cleanly and passed --verify"
else
  fail "[SELF-HOST-03] Submodule initialization or --verify failed"
fi

# Test 13: Bi-Directional Transition: Submodule back to Copy
echo "Test 13: Bi-Directional Transition: Submodule back to Copy"
"$ENABLE_SCRIPT" "$TRANS_PROJ" --copy --path "$PLUGIN_ROOT" >/dev/null

if [[ -d "${TRANS_PROJ}/.agents/plugins/agy-matt" && ! -L "${TRANS_PROJ}/.agents/plugins/agy-matt" && ! -e "${TRANS_PROJ}/.agents/plugins/agy-matt/.git" ]] && \
   "$ENABLE_SCRIPT" "$TRANS_PROJ" --verify >/dev/null 2>&1; then
  pass "Successfully transitioned submodule back to clean standalone physical copy"
else
  fail "Submodule was not cleanly converted back to physical copy"
fi

# Test 14: [ERR-SELF-HOST-01] Hard rejection of --dev, --symlink, -s and --verify failure on any symlink
echo "Test 14: [ERR-SELF-HOST-01] Hard rejection of --dev, --symlink, -s and --verify on symlinks"
DEV_PROJ="${TEST_TMP_DIR}/dev_reject_project"
mkdir -p "${DEV_PROJ}/.agents/plugins/agy-matt"
echo "preserve_me" > "${DEV_PROJ}/.agents/plugins/agy-matt/sentinel.txt"

for retired_flag in "--dev" "--symlink" "-s"; do
  set +e
  RETIRE_OUT=$("$ENABLE_SCRIPT" "$DEV_PROJ" "$retired_flag" --path "$PLUGIN_ROOT" 2>&1)
  RETIRE_EXIT=$?
  set -e
  if [[ "$RETIRE_EXIT" -eq 1 ]] && \
     echo "$RETIRE_OUT" | grep -qiE "(retired|removed|copy|agy-matt update)" && \
     [[ -f "${DEV_PROJ}/.agents/plugins/agy-matt/sentinel.txt" && ! -f "${DEV_PROJ}/.gitignore" ]]; then
    pass "[ERR-SELF-HOST-01] Rejected retired flag ${retired_flag} with exit 1 and zero mutations"
  else
    fail "[ERR-SELF-HOST-01] Flag ${retired_flag} not properly rejected (exit=${RETIRE_EXIT}, out=${RETIRE_OUT})"
  fi
done

# --verify rejects valid ../.. symlink, valid absolute symlink, and broken symlink
SYM_DOTDOT_REPO="${TEST_TMP_DIR}/verify_sym_dotdot"
mkdir -p "${SYM_DOTDOT_REPO}/.agents/plugins"
echo '{"name": "agy-matt"}' > "${SYM_DOTDOT_REPO}/plugin.json"
ln -s ../.. "${SYM_DOTDOT_REPO}/.agents/plugins/agy-matt"

SYM_ABS_PROJ="${TEST_TMP_DIR}/verify_sym_abs"
mkdir -p "${SYM_ABS_PROJ}/.agents/plugins"
ln -s "${PLUGIN_ROOT}" "${SYM_ABS_PROJ}/.agents/plugins/agy-matt"

SYM_BROKEN_PROJ="${TEST_TMP_DIR}/verify_sym_broken"
mkdir -p "${SYM_BROKEN_PROJ}/.agents/plugins"
ln -s "${TEST_TMP_DIR}/does_not_exist_target" "${SYM_BROKEN_PROJ}/.agents/plugins/agy-matt"

for sym_case in "dotdot:${SYM_DOTDOT_REPO}" "absolute:${SYM_ABS_PROJ}" "broken:${SYM_BROKEN_PROJ}"; do
  case_label="${sym_case%%:*}"
  case_dir="${sym_case#*:}"
  set +e
  SYM_VER_OUT=$("$ENABLE_SCRIPT" "$case_dir" --verify 2>&1)
  SYM_VER_EXIT=$?
  set -e
  if [[ "$SYM_VER_EXIT" -eq 1 ]] && \
     echo "$SYM_VER_OUT" | grep -qi "UNHEALTHY\|symlink" && \
     echo "$SYM_VER_OUT" | grep -q "agy-matt update" && \
     echo "$SYM_VER_OUT" | grep -q "install.sh"; then
    pass "[ERR-SELF-HOST-01] --verify rejected ${case_label} symlink with exit 1 and migration guidance"
  else
    fail "[ERR-SELF-HOST-01] --verify did not reject ${case_label} symlink properly (exit=${SYM_VER_EXIT}, out=${SYM_VER_OUT})"
  fi
done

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
mkdir -p "${MOCK_SRC_ENABLE}/skills" "${MOCK_SRC_ENABLE}/agents" "${MOCK_SRC_ENABLE}/rules" "${MOCK_SRC_ENABLE}/scripts" "${MOCK_SRC_ENABLE}/templates"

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

# Test 19: [PARITY-03] & [EDGE-PARITY-02] Executable scripts/agy-matt, recursive bytecode purging, and obsolete module cleanup
echo "Test 19: [PARITY-03] & [EDGE-PARITY-02] agy-matt parity, recursive bytecode purging, and upgrade cleanup"
MOCK_SRC_P3="${TEST_TMP_DIR}/mock_src_parity03"
mkdir -p "${MOCK_SRC_P3}"
echo '{"name": "agy-matt"}' > "${MOCK_SRC_P3}/plugin.json"
echo '{"hooks": []}' > "${MOCK_SRC_P3}/hooks.json"
echo "fake-icon" > "${MOCK_SRC_P3}/icon.png"
echo "# agy-matt" > "${MOCK_SRC_P3}/README.md"
mkdir -p "${MOCK_SRC_P3}/skills/tdd" "${MOCK_SRC_P3}/agents" "${MOCK_SRC_P3}/rules" "${MOCK_SRC_P3}/templates"
mkdir -p "${MOCK_SRC_P3}/scripts/agy_matt/__pycache__" "${MOCK_SRC_P3}/scripts/internal/__pycache__"
printf '#!/usr/bin/env python3\nprint("ok")\n' > "${MOCK_SRC_P3}/scripts/agy-matt"
chmod 644 "${MOCK_SRC_P3}/scripts/agy-matt"
echo "" > "${MOCK_SRC_P3}/scripts/agy_matt/__init__.py"
echo "def main(): return 0" > "${MOCK_SRC_P3}/scripts/agy_matt/cli.py"
touch "${MOCK_SRC_P3}/scripts/agy_matt/__pycache__/cli.cpython-310.pyc"
touch "${MOCK_SRC_P3}/scripts/agy_matt/stale.pyc"
touch "${MOCK_SRC_P3}/scripts/internal/__pycache__/old.cpython-310.pyc"
touch "${MOCK_SRC_P3}/scripts/internal/old.pyc"

EDGE_PROJ="${TEST_TMP_DIR}/edge_parity02_proj"
mkdir -p "${EDGE_PROJ}/.agents/plugins/agy-matt/scripts/agy_matt/__pycache__"
echo "obsolete = True" > "${EDGE_PROJ}/.agents/plugins/agy-matt/scripts/agy_matt/obsolete_module.py"
touch "${EDGE_PROJ}/.agents/plugins/agy-matt/scripts/agy_matt/__pycache__/obsolete_module.cpython-310.pyc"

"$ENABLE_SCRIPT" "$EDGE_PROJ" --path "$MOCK_SRC_P3" --copy >/dev/null
EDGE_INST="${EDGE_PROJ}/.agents/plugins/agy-matt"
EDGE_PYCACHE=$(find "${EDGE_INST}/scripts" -type d -name "__pycache__" | wc -l)
EDGE_PYC=$(find "${EDGE_INST}/scripts" -type f -name "*.pyc" | wc -l)
if [[ -x "${EDGE_INST}/scripts/agy-matt" && -f "${EDGE_INST}/scripts/agy_matt/cli.py" && ! -e "${EDGE_INST}/scripts/agy_matt/obsolete_module.py" && "$EDGE_PYCACHE" -eq 0 && "$EDGE_PYC" -eq 0 ]]; then
  pass "enable-in-project.sh --copy deployed +x scripts/agy-matt, purged all bytecode caches, and removed obsolete_module.py"
else
  fail "enable-in-project.sh --copy parity/upgrade check failed (pycache=${EDGE_PYCACHE}, pyc=${EDGE_PYC})"
fi

# Test 20: [DRIFT-01] Actionable [DRIFT-WARNING] emitted on --verify when consumer has stale scripts/internal copies
echo "Test 20: [DRIFT-01] Consumer script-drift detection in --verify"
DRIFT_VERIFY_PROJ="${TEST_TMP_DIR}/drift_verify_proj"
mkdir -p "${DRIFT_VERIFY_PROJ}/scripts/internal"
"$ENABLE_SCRIPT" "$DRIFT_VERIFY_PROJ" --path "$PLUGIN_ROOT" --copy >/dev/null
echo "# stale" > "${DRIFT_VERIFY_PROJ}/scripts/internal/resolve_ticket.py"
echo "# stale" > "${DRIFT_VERIFY_PROJ}/scripts/internal/verify_integrity.py"

set +e
DRIFT_VERIFY_OUT=$("$ENABLE_SCRIPT" "$DRIFT_VERIFY_PROJ" --verify 2>&1)
DRIFT_VERIFY_EXIT=$?
set -e

if [[ "$DRIFT_VERIFY_EXIT" -eq 0 ]] && \
   echo "$DRIFT_VERIFY_OUT" | grep -q "\[DRIFT-WARNING\]" && \
   echo "$DRIFT_VERIFY_OUT" | grep -q "scripts/internal/resolve_ticket.py" && \
   echo "$DRIFT_VERIFY_OUT" | grep -q "scripts/internal/verify_integrity.py" && \
   echo "$DRIFT_VERIFY_OUT" | grep -q "\.agents/plugins/agy-matt/scripts/agy-matt" && \
   [[ -f "${DRIFT_VERIFY_PROJ}/scripts/internal/resolve_ticket.py" && -f "${DRIFT_VERIFY_PROJ}/scripts/internal/verify_integrity.py" ]]; then
  pass "--verify emitted [DRIFT-WARNING] listing stale legacy scripts and remediation without deleting files"
else
  fail "--verify drift detection failed (exit=${DRIFT_VERIFY_EXIT}, out=${DRIFT_VERIFY_OUT})"
fi

# Test 21: [ERR-DRIFT-01] Dangling legacy symlink and chmod 000 scripts/internal handled safely
echo "Test 21: [ERR-DRIFT-01] Dangling symlink and unreadable scripts/internal handling"
ERR_DRIFT_SYM="${TEST_TMP_DIR}/err_drift_symlink"
mkdir -p "${ERR_DRIFT_SYM}/scripts/internal"
"$ENABLE_SCRIPT" "$ERR_DRIFT_SYM" --path "$PLUGIN_ROOT" --copy >/dev/null
ln -s "${ERR_DRIFT_SYM}/nonexistent/resolve_ticket.py" "${ERR_DRIFT_SYM}/scripts/internal/resolve_ticket.py"

set +e
SYM_OUT=$("$ENABLE_SCRIPT" "$ERR_DRIFT_SYM" --verify 2>&1)
SYM_EXIT=$?
set -e
if [[ "$SYM_EXIT" -eq 0 ]] && echo "$SYM_OUT" | grep -q "\[DRIFT-WARNING\]" && echo "$SYM_OUT" | grep -q "scripts/internal/resolve_ticket.py"; then
  pass "--verify flagged dangling symlink matching stale legacy filename in [DRIFT-WARNING]"
else
  fail "--verify failed on dangling legacy symlink (exit=${SYM_EXIT}, out=${SYM_OUT})"
fi

ERR_DRIFT_PERM="${TEST_TMP_DIR}/err_drift_perm"
mkdir -p "${ERR_DRIFT_PERM}/scripts/internal"
"$ENABLE_SCRIPT" "$ERR_DRIFT_PERM" --path "$PLUGIN_ROOT" --copy >/dev/null
chmod 000 "${ERR_DRIFT_PERM}/scripts/internal"

set +e
PERM_OUT=$("$ENABLE_SCRIPT" "$ERR_DRIFT_PERM" --verify 2>&1)
PERM_EXIT=$?
set -e
chmod 755 "${ERR_DRIFT_PERM}/scripts/internal"

if [[ "$PERM_EXIT" -eq 0 ]] && echo "$PERM_OUT" | grep -qiE "(advisory|warning|permission|unreadable|cannot inspect)"; then
  pass "--verify handled chmod 000 scripts/internal safely with non-crashing diagnostic advisory (exit 0)"
else
  fail "--verify crashed or missed advisory on chmod 000 scripts/internal (exit=${PERM_EXIT}, out=${PERM_OUT})"
fi

# Test 22: [EDGE-DRIFT-01] Authoring repository and clean consumer workspace emit zero [DRIFT-WARNING]
echo "Test 22: [EDGE-DRIFT-01] Zero false-positive drift warnings on authoring repo and clean consumer"
SELFHOST_MOCK="${TEST_TMP_DIR}/selfhost_mock"
mkdir -p "${SELFHOST_MOCK}/scripts/internal" "${SELFHOST_MOCK}/.agents/plugins/agy-matt"
echo '{"name": "agy-matt"}' > "${SELFHOST_MOCK}/plugin.json"
echo '{"name": "agy-matt"}' > "${SELFHOST_MOCK}/.agents/plugins/agy-matt/plugin.json"
echo "# real" > "${SELFHOST_MOCK}/scripts/internal/resolve_ticket.py"

set +e
SELFHOST_VERIFY_OUT=$("$ENABLE_SCRIPT" "$SELFHOST_MOCK" --verify 2>&1)
SELFHOST_VERIFY_EXIT=$?
set -e
if [[ "$SELFHOST_VERIFY_EXIT" -eq 0 ]] && ! echo "$SELFHOST_VERIFY_OUT" | grep -q "\[DRIFT-WARNING\]"; then
  pass "--verify skipped self-hosting agy-matt authoring checkout with zero [DRIFT-WARNING]"
else
  fail "--verify emitted false-positive drift warning on authoring checkout (exit=${SELFHOST_VERIFY_EXIT}, out=${SELFHOST_VERIFY_OUT})"
fi

CLEAN_CONSUMER="${TEST_TMP_DIR}/clean_consumer"
mkdir -p "${CLEAN_CONSUMER}/scripts/internal"
"$ENABLE_SCRIPT" "$CLEAN_CONSUMER" --path "$PLUGIN_ROOT" --copy >/dev/null
echo "# consumer helper" > "${CLEAN_CONSUMER}/scripts/internal/app_helper.py"

set +e
CLEAN_OUT=$("$ENABLE_SCRIPT" "$CLEAN_CONSUMER" --verify 2>&1)
CLEAN_EXIT=$?
set -e
if [[ "$CLEAN_EXIT" -eq 0 ]] && ! echo "$CLEAN_OUT" | grep -q "\[DRIFT-WARNING\]"; then
  pass "--verify emitted zero [DRIFT-WARNING] on clean consumer workspace with unrelated scripts/internal/app_helper.py"
else
  fail "--verify emitted false-positive drift warning on clean consumer (exit=${CLEAN_EXIT}, out=${CLEAN_OUT})"
fi

# Test 23: [ERR-SELF-HOST-02] Network or IO failure during self-hosting aborts cleanly without mutating root or existing bundle
echo "Test 23: [ERR-SELF-HOST-02] Network/IO/missing-asset failure aborts cleanly without mutating root or existing bundle"
ERR_SELFHOST_A="${TEST_TMP_DIR}/err_selfhost_a"
create_mock_authoring_repo "${ERR_SELFHOST_A}"
mkdir -p "${ERR_SELFHOST_A}/.agents/plugins/agy-matt"
echo "PRE_EXISTING_BUNDLE" > "${ERR_SELFHOST_A}/.agents/plugins/agy-matt/sentinel.txt"
ERR_TMP_A="${TEST_TMP_DIR}/err_tmp_a"
mkdir -p "${ERR_TMP_A}"

set +e
ERR_A_OUT=$(
  cd "${ERR_SELFHOST_A}" && \
  TMPDIR="${ERR_TMP_A}" \
  AGY_MATT_RELEASE_URL="${BASE_MOCK_URL}/nonexistent-404.tar.gz" \
  AGY_MATT_BRANCH_URL="${BASE_MOCK_URL}/nonexistent-branch-404.tar.gz" \
  ./scripts/enable-in-project.sh . 2>&1
)
ERR_A_EXIT=$?
set -e

ERR_A_LEFTOVER=$(find "${ERR_TMP_A}" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)
if [[ "$ERR_A_EXIT" -ne 0 && "$ERR_A_OUT" =~ Error && ! "$ERR_A_OUT" =~ "successfully enabled" && \
      "$ERR_A_LEFTOVER" -eq 0 && -f "${ERR_SELFHOST_A}/.agents/plugins/agy-matt/sentinel.txt" && \
      -f "${ERR_SELFHOST_A}/plugin.json" && -d "${ERR_SELFHOST_A}/skills" && -d "${ERR_SELFHOST_A}/scripts" ]]; then
  pass "[ERR-SELF-HOST-02] Unreachable GitHub URLs aborted cleanly, cleaned temp dir, and preserved root & existing bundle"
else
  fail "[ERR-SELF-HOST-02] Case (a) failed (exit=${ERR_A_EXIT}, leftover=${ERR_A_LEFTOVER}, out=${ERR_A_OUT})"
fi

# Case (b1): .agents/plugins read-only (chmod 555) under --from-local
ERR_SELFHOST_B1="${TEST_TMP_DIR}/err_selfhost_b1"
create_mock_authoring_repo "${ERR_SELFHOST_B1}"
mkdir -p "${ERR_SELFHOST_B1}/.agents/plugins/agy-matt"
echo "PRE_EXISTING_RO_BUNDLE" > "${ERR_SELFHOST_B1}/.agents/plugins/agy-matt/sentinel.txt"
ERR_TMP_B1="${TEST_TMP_DIR}/err_tmp_b1"
mkdir -p "${ERR_TMP_B1}"
chmod 555 "${ERR_SELFHOST_B1}/.agents/plugins"

set +e
ERR_B1_OUT=$(
  cd "${ERR_SELFHOST_B1}" && \
  TMPDIR="${ERR_TMP_B1}" \
  ./scripts/enable-in-project.sh . --from-local 2>&1
)
ERR_B1_EXIT=$?
set -e
chmod 755 "${ERR_SELFHOST_B1}/.agents/plugins"

ERR_B1_LEFTOVER=$(find "${ERR_TMP_B1}" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)
if [[ "$ERR_B1_EXIT" -ne 0 && "$ERR_B1_OUT" =~ Error && ! "$ERR_B1_OUT" =~ "successfully enabled" && \
      "$ERR_B1_LEFTOVER" -eq 0 && -f "${ERR_SELFHOST_B1}/.agents/plugins/agy-matt/sentinel.txt" && \
      -f "${ERR_SELFHOST_B1}/plugin.json" ]]; then
  pass "[ERR-SELF-HOST-02] Read-only .agents/plugins under --from-local aborted cleanly and preserved existing bundle"
else
  fail "[ERR-SELF-HOST-02] Case (b1) failed (exit=${ERR_B1_EXIT}, leftover=${ERR_B1_LEFTOVER}, out=${ERR_B1_OUT})"
fi

# Case (b2): Missing required runtime asset under --from-local
ERR_SELFHOST_B2="${TEST_TMP_DIR}/err_selfhost_b2"
create_mock_authoring_repo "${ERR_SELFHOST_B2}"
mkdir -p "${ERR_SELFHOST_B2}/.agents/plugins/agy-matt"
echo "PRE_EXISTING_MISSING_ASSET_BUNDLE" > "${ERR_SELFHOST_B2}/.agents/plugins/agy-matt/sentinel.txt"
rm -f "${ERR_SELFHOST_B2}/icon.png"
ERR_TMP_B2="${TEST_TMP_DIR}/err_tmp_b2"
mkdir -p "${ERR_TMP_B2}"

set +e
ERR_B2_OUT=$(
  cd "${ERR_SELFHOST_B2}" && \
  TMPDIR="${ERR_TMP_B2}" \
  ./scripts/enable-in-project.sh . --from-local 2>&1
)
ERR_B2_EXIT=$?
set -e

ERR_B2_LEFTOVER=$(find "${ERR_TMP_B2}" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)
if [[ "$ERR_B2_EXIT" -ne 0 && "$ERR_B2_OUT" =~ Error && ! "$ERR_B2_OUT" =~ "successfully enabled" && \
      "$ERR_B2_LEFTOVER" -eq 0 && -f "${ERR_SELFHOST_B2}/.agents/plugins/agy-matt/sentinel.txt" && \
      -f "${ERR_SELFHOST_B2}/plugin.json" && -d "${ERR_SELFHOST_B2}/skills" && -d "${ERR_SELFHOST_B2}/scripts" ]]; then
  pass "[ERR-SELF-HOST-02] Missing runtime asset under --from-local aborted cleanly and preserved existing bundle"
else
  fail "[ERR-SELF-HOST-02] Case (b2) failed (exit=${ERR_B2_EXIT}, leftover=${ERR_B2_LEFTOVER}, out=${ERR_B2_OUT})"
fi

# Test 24: [EDGE-SELF-HOST-01] Idempotent transition from legacy ../.. symlink to physical bundle
echo "Test 24: [EDGE-SELF-HOST-01] Idempotent transition from legacy ../.. symlink to physical bundle"
EDGE_SELFHOST="${TEST_TMP_DIR}/edge_selfhost_transition"
create_mock_authoring_repo "${EDGE_SELFHOST}"
mkdir -p "${EDGE_SELFHOST}/.agents/plugins"
ln -s ../.. "${EDGE_SELFHOST}/.agents/plugins/agy-matt"
ROOT_MANIFEST_BEFORE="$(cat "${EDGE_SELFHOST}/plugin.json")"
ROOT_SKILL_COUNT_BEFORE="$(find "${EDGE_SELFHOST}/skills" -type f | wc -l)"
ROOT_SCRIPT_COUNT_BEFORE="$(find "${EDGE_SELFHOST}/scripts" -type f | wc -l)"

set +e
EDGE_RUN1_OUT=$(cd "${EDGE_SELFHOST}" && ./scripts/enable-in-project.sh . --from-local 2>&1)
EDGE_RUN1_EXIT=$?
EDGE_VERIFY1_OUT=$(cd "${EDGE_SELFHOST}" && ./scripts/enable-in-project.sh . --verify 2>&1)
EDGE_VERIFY1_EXIT=$?
EDGE_RUN2_OUT=$(cd "${EDGE_SELFHOST}" && ./scripts/enable-in-project.sh . --from-local 2>&1)
EDGE_RUN2_EXIT=$?
EDGE_VERIFY2_OUT=$(cd "${EDGE_SELFHOST}" && ./scripts/enable-in-project.sh . --verify 2>&1)
EDGE_VERIFY2_EXIT=$?
set -e

ROOT_MANIFEST_AFTER="$(cat "${EDGE_SELFHOST}/plugin.json" 2>/dev/null || echo "")"
ROOT_SKILL_COUNT_AFTER="$(find "${EDGE_SELFHOST}/skills" -type f 2>/dev/null | wc -l)"
ROOT_SCRIPT_COUNT_AFTER="$(find "${EDGE_SELFHOST}/scripts" -type f 2>/dev/null | wc -l)"

if [[ "$EDGE_RUN1_EXIT" -eq 0 && "$EDGE_VERIFY1_EXIT" -eq 0 && "$EDGE_RUN2_EXIT" -eq 0 && "$EDGE_VERIFY2_EXIT" -eq 0 && \
      -d "${EDGE_SELFHOST}/.agents/plugins/agy-matt" && ! -L "${EDGE_SELFHOST}/.agents/plugins/agy-matt" && \
      "$ROOT_MANIFEST_BEFORE" == "$ROOT_MANIFEST_AFTER" && \
      "$ROOT_SKILL_COUNT_BEFORE" == "$ROOT_SKILL_COUNT_AFTER" && \
      "$ROOT_SCRIPT_COUNT_BEFORE" == "$ROOT_SCRIPT_COUNT_AFTER" ]]; then
  pass "[EDGE-SELF-HOST-01] Legacy ../.. symlink cleanly replaced across two --from-local runs without mutating root files and passed --verify"
else
  fail "[EDGE-SELF-HOST-01] Transition failed (r1=${EDGE_RUN1_EXIT}, v1=${EDGE_VERIFY1_EXIT}, r2=${EDGE_RUN2_EXIT}, v2=${EDGE_VERIFY2_EXIT})"
fi

# Test 25: CLI argument validation (conflicting flags, missing values, unknown flags)
echo "Test 25: CLI argument validation (conflicting flags, missing values, unknown flags)"
CLI_TEST_PROJ="${TEST_TMP_DIR}/cli_test_proj"
mkdir -p "${CLI_TEST_PROJ}"

for bad_args in \
  "--from-local --submodule" \
  "--copy --submodule" \
  "--submodule --copy" \
  "--unknown-flag" \
  "--repo" \
  "--repo --submodule" \
  "--path" \
  "--path --copy"; do
  set +e
  # shellcheck disable=SC2086
  BAD_OUT=$("$ENABLE_SCRIPT" "$CLI_TEST_PROJ" $bad_args 2>&1)
  BAD_EXIT=$?
  set -e
  if [[ "$BAD_EXIT" -ne 0 && "$BAD_OUT" =~ Error ]]; then
    pass "Rejected invalid CLI combination: ${bad_args}"
  else
    fail "Accepted or failed silently on invalid CLI combination '${bad_args}' (exit=${BAD_EXIT}, out=${BAD_OUT})"
  fi
done

# Test 26: Resilience edge cases (symlinked target pwd -P, list plugins.json, .gitignore comment precision, atomic stage cleanup)
echo "Test 26: Resilience edge cases (symlinked self-host target, non-dict plugins.json, .gitignore safety, clean staging)"
SYMLINK_SELFHOST="${TEST_TMP_DIR}/symlink_to_selfhost"
ln -s "${SELFHOST_GH_REPO}" "${SYMLINK_SELFHOST}"
set +e
SYM_SELFHOST_OUT=$(
  cd "${SELFHOST_GH_REPO}" && \
  AGY_MATT_RELEASE_URL="${BASE_MOCK_URL}/agy-matt.tar.gz" \
  AGY_MATT_BRANCH_URL="${BASE_MOCK_URL}/missing-branch.tar.gz" \
  ./scripts/enable-in-project.sh "${SYMLINK_SELFHOST}" 2>&1
)
SYM_SELFHOST_EXIT=$?
set -e
if [[ "$SYM_SELFHOST_EXIT" -eq 0 ]] && echo "$SYM_SELFHOST_OUT" | grep -q "Delegating to scripts/install.sh"; then
  pass "Symlinked authoring target path resolved canonically (pwd -P) to self-hosting delegation"
else
  fail "Symlinked authoring target bypassed self-hosting delegation (exit=${SYM_SELFHOST_EXIT}, out=${SYM_SELFHOST_OUT})"
fi

RESIL_PROJ="${TEST_TMP_DIR}/resil_proj"
mkdir -p "${RESIL_PROJ}/.agents"
echo "[]" > "${RESIL_PROJ}/.agents/plugins.json"
cat << 'EOF' > "${RESIL_PROJ}/.gitignore"
my-agy-matt-notes.txt
# Added by agy-matt
.agents/plugins/agy-matt
EOF

if "$ENABLE_SCRIPT" "$RESIL_PROJ" --path "$PLUGIN_ROOT" >/dev/null 2>&1; then
  STAGE_LEFTOVERS=$(find "${RESIL_PROJ}/.agents/plugins" -maxdepth 1 -name ".agy-matt.*" 2>/dev/null | wc -l)
  if grep -Fxq "my-agy-matt-notes.txt" "${RESIL_PROJ}/.gitignore" && \
     ! grep -Fxq ".agents/plugins/agy-matt" "${RESIL_PROJ}/.gitignore" && \
     [[ "$STAGE_LEFTOVERS" -eq 0 ]]; then
    pass "Handled non-dict plugins.json, preserved non-comment .gitignore lines, and left zero .agy-matt.* stage/backup artifacts"
  else
    fail "Resilience assertion failed on .gitignore or leftover stage files (leftovers=${STAGE_LEFTOVERS})"
  fi
else
  fail "enable-in-project.sh crashed on non-dict plugins.json"
fi

# Test 27: [PARITY-05] [ERR-PARITY-05] [EDGE-PARITY-03] 9-asset parity, deduplicated helper, agy plugin validate --verify, and legacy hooks/schemas cleanup
echo "Test 27: [PARITY-05] [ERR-PARITY-05] [EDGE-PARITY-03] Deduplication, agy plugin validate in --verify, and legacy hooks/schemas cleanup"
if grep -qE 'source\s+"\$\{?SCRIPT_DIR\}?/install\.sh"' "$ENABLE_SCRIPT" && \
   ! grep -q '^is_self_hosting_repo()' "$ENABLE_SCRIPT" && \
   ! grep -q '^check_consumer_script_drift()' "$ENABLE_SCRIPT"; then
  pass "[PARITY-05] enable-in-project.sh sources scripts/install.sh without duplicating drift/self-hosting helpers"
else
  fail "[PARITY-05] enable-in-project.sh still duplicates helpers instead of sourcing scripts/install.sh"
fi

if ! grep -qiE '25\s+([a-z-]+\s+){0,3}skills|7\s+([a-z-]+\s+){0,3}rules' "$ENABLE_SCRIPT"; then
  pass "[PARITY-05] enable-in-project.sh contains zero hardcoded '25 skills' or '7 rules' banners"
else
  fail "[PARITY-05] enable-in-project.sh still contains hardcoded count banners"
fi

PARITY_PROJ="${TEST_TMP_DIR}/parity05_proj"
mkdir -p "${PARITY_PROJ}/.agents/plugins/agy-matt/hooks" "${PARITY_PROJ}/.agents/plugins/agy-matt/schemas" "${PARITY_PROJ}/.scratch/live"
echo "legacy-hook" > "${PARITY_PROJ}/.agents/plugins/agy-matt/hooks/research-cache.sh"
echo "{}" > "${PARITY_PROJ}/.agents/plugins/agy-matt/schemas/workflow-schema.json"
echo "live-state" > "${PARITY_PROJ}/.scratch/live/state.json"

"$ENABLE_SCRIPT" "$PARITY_PROJ" --path "$PLUGIN_ROOT" --copy >/dev/null
PARITY_TARGET="${PARITY_PROJ}/.agents/plugins/agy-matt"
if [[ ! -e "${PARITY_TARGET}/hooks" && ! -e "${PARITY_TARGET}/schemas" && \
      -f "${PARITY_TARGET}/plugin.json" && -f "${PARITY_PROJ}/.scratch/live/state.json" ]]; then
  pass "[EDGE-PARITY-03] enable-in-project.sh upgrade removed legacy hooks/ and schemas/ while preserving live state"
else
  fail "[EDGE-PARITY-03] legacy hooks/ or schemas/ remained after upgrade or live state was disturbed"
fi

VERIFY_PARITY_OUT=$("$ENABLE_SCRIPT" "$PARITY_PROJ" --verify 2>&1)
if echo "$VERIFY_PARITY_OUT" | grep -q "agy plugin validate"; then
  pass "[PARITY-05] --verify executed native agy plugin validate check on healthy consumer bundle"
else
  fail "[PARITY-05] --verify did not report agy plugin validate execution (out: ${VERIFY_PARITY_OUT})"
fi

# [ERR-PARITY-05]: Consumer bundle failing agy plugin validate --json must fail --verify with exit 1
if command -v agy >/dev/null 2>&1 || [[ -x "/home/agyuser/.local/bin/agy" ]]; then
  echo "# Missing trigger frontmatter" > "${PARITY_TARGET}/rules/broken-rule.md"
  set +e
  BAD_VERIFY_OUT=$("$ENABLE_SCRIPT" "$PARITY_PROJ" --verify 2>&1)
  BAD_VERIFY_EXIT=$?
  set -e
  if [[ "$BAD_VERIFY_EXIT" -eq 1 ]] && echo "$BAD_VERIFY_OUT" | grep -qiE "(agy plugin validate|broken-rule\.md|trigger)"; then
    pass "[ERR-PARITY-05] --verify failed with exit 1 and agy plugin validate diagnostic on invalid consumer bundle"
  else
    fail "[ERR-PARITY-05] --verify did not fail cleanly on invalid consumer bundle (exit=${BAD_VERIFY_EXIT}, out=${BAD_VERIFY_OUT})"
  fi
fi

# [EDGE-PARITY-03]: Symlinked enable-in-project.sh invocation & exported AGY_MATT_LIB_ONLY=1 guard
SYM_BIN_DIR="${TEST_TMP_DIR}/sym_bin"
mkdir -p "${SYM_BIN_DIR}"
ln -s "${ENABLE_SCRIPT}" "${SYM_BIN_DIR}/enable-agy-matt"
SYM_CALL_PROJ="${TEST_TMP_DIR}/sym_call_proj"
mkdir -p "${SYM_CALL_PROJ}"
if "${SYM_BIN_DIR}/enable-agy-matt" "${SYM_CALL_PROJ}" --path "$PLUGIN_ROOT" >/dev/null 2>&1 && \
   [[ -f "${SYM_CALL_PROJ}/.agents/plugins/agy-matt/plugin.json" ]]; then
  pass "[EDGE-PARITY-03] Symlinked enable-in-project.sh resolved SCRIPT_DIR and sourced scripts/install.sh cleanly"
else
  fail "[EDGE-PARITY-03] Symlinked enable-in-project.sh failed to resolve SCRIPT_DIR/install.sh"
fi

rm -rf "${SELFHOST_GH_REPO}/.agents/plugins/agy-matt"
set +e
LIB_ENV_OUT=$(
  cd "${SELFHOST_GH_REPO}" && \
  AGY_MATT_LIB_ONLY=1 \
  AGY_MATT_RELEASE_URL="${BASE_MOCK_URL}/agy-matt.tar.gz" \
  AGY_MATT_BRANCH_URL="${BASE_MOCK_URL}/missing-branch.tar.gz" \
  ./scripts/enable-in-project.sh . 2>&1
)
LIB_ENV_EXIT=$?
set -e
if [[ "$LIB_ENV_EXIT" -eq 0 && -f "${SELFHOST_GH_REPO}/.agents/plugins/agy-matt/plugin.json" ]]; then
  pass "[EDGE-PARITY-03] Exported AGY_MATT_LIB_ONLY=1 did not suppress self-hosting delegation to scripts/install.sh"
else
  fail "[EDGE-PARITY-03] Exported AGY_MATT_LIB_ONLY=1 broke self-hosting delegation (exit=${LIB_ENV_EXIT}, out=${LIB_ENV_OUT})"
fi

# Test 28: [ERR-TRANS-01] & [EDGE-TRANS-01] Validating curl shim security checks and request log verification
echo "Test 28: [ERR-TRANS-01] & [EDGE-TRANS-01] Validating curl shim security invariants and request log parity"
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

if grep -Fxq "/agy-matt.tar.gz" "${MOCK_REQ_LOG}" && grep -Fxq "/nonexistent-404.tar.gz" "${MOCK_REQ_LOG}" && [[ "${SHIM_BIN_DIR}" == "${TEST_TMP_DIR}/"* ]]; then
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

