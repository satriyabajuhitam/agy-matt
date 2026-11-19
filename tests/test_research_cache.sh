#!/usr/bin/env bash
# ==============================================================================
# tests/test_research_cache.sh
# Behavioral integration test suite for hooks/research-cache.sh
# Verifies cache hit, HTTP 304 bypass (exit code 2), fallback on modification,
# URL SHA-256 hashing, and graceful offline fallback.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
HOOK_SCRIPT="${REPO_ROOT}/hooks/research-cache.sh"

PASSED_COUNT=0
FAILED_COUNT=0

FILTER_TAG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -t|--tag)
      FILTER_TAG="${2:-}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [-t <tag>]"
      exit 0
      ;;
    *)
      shift
      ;;
  esac
done

should_run() {
  local tag="$1"
  if [[ -z "${FILTER_TAG}" || "${FILTER_TAG}" == "all" ]]; then
    return 0
  fi
  if [[ "${tag}" == *"${FILTER_TAG}"* || "${FILTER_TAG}" == *"${tag}"* ]]; then
    return 0
  fi
  return 1
}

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
TEST_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/research-cache-test-XXXXXX")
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
echo "Running Behavioral Tests: hooks/research-cache.sh"
echo "Sandbox Directory: ${TEST_TMP_DIR}"
echo "============================================================"

# Test 1: Script existence and executable permission (0755) and shebang
echo "Test 1: Script existence, 0755 permissions, and shebang"
if [[ -f "${HOOK_SCRIPT}" ]]; then
  pass "hooks/research-cache.sh exists"
else
  fail "hooks/research-cache.sh does not exist"
fi

if [[ -x "${HOOK_SCRIPT}" ]]; then
  pass "hooks/research-cache.sh is executable (+x)"
else
  fail "hooks/research-cache.sh is not executable"
fi

if [[ -f "${HOOK_SCRIPT}" ]]; then
  MODE=$(stat -c "%a" "${HOOK_SCRIPT}" 2>/dev/null || stat -f "%Op" "${HOOK_SCRIPT}" | tail -c 4)
  if [[ "${MODE}" == "755" ]]; then
    pass "hooks/research-cache.sh has 0755 permissions"
  else
    fail "hooks/research-cache.sh permissions are ${MODE}, expected 755"
  fi

  SHEBANG=$(head -n 1 "${HOOK_SCRIPT}")
  if [[ "${SHEBANG}" == "#!/usr/bin/env bash" ]]; then
    pass "hooks/research-cache.sh has #!/usr/bin/env bash shebang"
  else
    fail "hooks/research-cache.sh has shebang '${SHEBANG}', expected '#!/usr/bin/env bash'"
  fi
fi

# Set up an isolated test cache directory
export REPO_ROOT="${TEST_TMP_DIR}"
mkdir -p "${TEST_TMP_DIR}/.scratch/cache"

# Start lightweight Python mock HTTP server
MOCK_PORT_FILE="${TEST_TMP_DIR}/port.txt"
MOCK_STATE_FILE="${TEST_TMP_DIR}/server_state.json"

cat << 'EOF' > "${TEST_TMP_DIR}/mock_server.py"
import http.server
import json
import socketserver
import sys
from pathlib import Path

state_file = Path(sys.argv[1])
port_file = Path(sys.argv[2])

class MockHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Quiet logs

    def _get_state(self):
        if state_file.exists():
            return json.loads(state_file.read_text(encoding="utf-8"))
        return {"etag": '"v1"', "body": "<html>Hello v1</html>"}

    def do_HEAD(self):
        state = self._get_state()
        req_inm = self.headers.get("If-None-Match")
        if req_inm and req_inm.strip() == state["etag"].strip():
            self.send_response(304)
            self.send_header("ETag", state["etag"])
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("ETag", state["etag"])
        self.send_header("Content-Length", str(len(state["body"].encode("utf-8"))))
        self.end_headers()

    def do_GET(self):
        state = self._get_state()
        req_inm = self.headers.get("If-None-Match")
        if req_inm and req_inm.strip() == state["etag"].strip():
            self.send_response(304)
            self.send_header("ETag", state["etag"])
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("ETag", state["etag"])
        encoded = state["body"].encode("utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self):
        if self.path == "/update":
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            state_file.write_text(json.dumps(payload), encoding="utf-8")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "updated"}')
        elif self.path == "/shutdown":
            self.send_response(200)
            self.end_headers()
            sys.exit(0)

# Bind on localhost ephemeral port
handler = MockHandler
with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
    port = httpd.server_address[1]
    port_file.write_text(str(port), encoding="utf-8")
    httpd.serve_forever()
EOF

# Initialize initial state
echo '{"etag": "\"etag-initial\"", "body": "<html>Initial Content</html>"}' > "${MOCK_STATE_FILE}"

# Launch mock server in background
python3 "${TEST_TMP_DIR}/mock_server.py" "${MOCK_STATE_FILE}" "${MOCK_PORT_FILE}" &
MOCK_SERVER_PID=$!

# Wait for port file to appear
for _ in {1..50}; do
  if [[ -f "${MOCK_PORT_FILE}" ]]; then
    break
  fi
  sleep 0.1
done

if [[ ! -f "${MOCK_PORT_FILE}" ]]; then
  fail "Mock HTTP server failed to bind port"
  exit 1
fi

MOCK_PORT=$(cat "${MOCK_PORT_FILE}")
TARGET_URL="http://127.0.0.1:${MOCK_PORT}/docs"
EXPECTED_HASH=$(echo -n "${TARGET_URL}" | sha256sum | awk '{print $1}')
EXPECTED_CACHE_FILE="${TEST_TMP_DIR}/.scratch/cache/${EXPECTED_HASH}.json"

echo "Mock server running on port ${MOCK_PORT}. Target URL: ${TARGET_URL}"
echo "Expected cache file: ${EXPECTED_CACHE_FILE}"

# Test 2: Cache miss on initial fetch (CLI argument)
if should_run "core"; then
echo "Test 2: Cache miss on initial fetch"
if [[ -x "${HOOK_SCRIPT}" ]]; then
  EXIT_CODE=0
  OUT=$("${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Initial fetch returns exit code 0 on cache miss"
  else
    fail "Initial fetch returned exit code ${EXIT_CODE}, expected 0 (output: ${OUT})"
  fi

  if [[ -f "${EXPECTED_CACHE_FILE}" ]]; then
    pass "Cache file created at expected SHA-256 hash location"
    CACHE_CONTENT=$(cat "${EXPECTED_CACHE_FILE}")
    if echo "${CACHE_CONTENT}" | grep -q "Initial Content"; then
      pass "Cache file contains fetched body"
    else
      fail "Cache file missing expected body: ${CACHE_CONTENT}"
    fi
    if echo "${CACHE_CONTENT}" | grep -q "etag-initial"; then
      pass "Cache file contains ETag header"
    else
      fail "Cache file missing expected etag: ${CACHE_CONTENT}"
    fi
  else
    fail "Expected cache file not created: ${EXPECTED_CACHE_FILE}"
  fi
else
  fail "Skipping Test 2: script not executable"
fi

# Test 3: HTTP 304 Not Modified bypass via stdin JSON toolCall
echo "Test 3: HTTP 304 Not Modified bypass (exit code 2 and cached body on stdout)"
if [[ -x "${HOOK_SCRIPT}" ]]; then
  STDIN_JSON="{\"toolCall\": {\"name\": \"read_url_content\", \"args\": {\"Url\": \"${TARGET_URL}\"}}}"
  EXIT_CODE=0
  STDOUT_FILE="${TEST_TMP_DIR}/stdout_304.txt"
  STDERR_FILE="${TEST_TMP_DIR}/stderr_304.txt"
  echo "${STDIN_JSON}" | "${HOOK_SCRIPT}" > "${STDOUT_FILE}" 2> "${STDERR_FILE}" || EXIT_CODE=$?

  if [[ "${EXIT_CODE}" -eq 2 ]]; then
    pass "HTTP 304 response triggers immediate exit code 2"
  else
    fail "HTTP 304 response returned exit code ${EXIT_CODE}, expected 2 (stderr: $(cat "${STDERR_FILE}"))"
  fi

  CAPTURED_BODY=$(cat "${STDOUT_FILE}")
  if echo "${CAPTURED_BODY}" | grep -q "Initial Content"; then
    pass "HTTP 304 bypass streams cached body to stdout"
  else
    fail "HTTP 304 stdout does not match cached body: '${CAPTURED_BODY}'"
  fi
else
  fail "Skipping Test 3: script not executable"
fi

# Test 4: Fallback on modification (server updates content to v2)
echo "Test 4: Fallback on modification (server returns 200 OK with new content and ETag)"
if [[ -x "${HOOK_SCRIPT}" ]]; then
  # Update mock server state
  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-v2\"", "body": "<html>Updated Content v2</html>"}' >/dev/null

  EXIT_CODE=0
  STDOUT_MOD="${TEST_TMP_DIR}/stdout_mod.txt"
  STDERR_MOD="${TEST_TMP_DIR}/stderr_mod.txt"
  "${HOOK_SCRIPT}" "${TARGET_URL}" > "${STDOUT_MOD}" 2> "${STDERR_MOD}" || EXIT_CODE=$?

  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Resource modification falls back gracefully with exit code 0"
  else
    fail "Resource modification returned exit code ${EXIT_CODE}, expected 0 (stderr: $(cat "${STDERR_MOD}"))"
  fi

  NEW_CACHE_CONTENT=$(cat "${EXPECTED_CACHE_FILE}")
  if echo "${NEW_CACHE_CONTENT}" | grep -q "Updated Content v2"; then
    pass "Cache file updated with new body"
  else
    fail "Cache file was not updated with new body: ${NEW_CACHE_CONTENT}"
  fi
  if echo "${NEW_CACHE_CONTENT}" | grep -q "etag-v2"; then
    pass "Cache file updated with new ETag"
  else
    fail "Cache file was not updated with new ETag: ${NEW_CACHE_CONTENT}"
  fi

  # Subsequent call should now hit 304 with etag-v2 and stream v2 body
  EXIT_CODE_V2=0
  STDOUT_V2="${TEST_TMP_DIR}/stdout_v2.txt"
  "${HOOK_SCRIPT}" "${TARGET_URL}" > "${STDOUT_V2}" 2>/dev/null || EXIT_CODE_V2=$?
  if [[ "${EXIT_CODE_V2}" -eq 2 ]] && grep -q "Updated Content v2" "${STDOUT_V2}"; then
    pass "Subsequent call validates against new ETag with exit code 2"
  else
    fail "Subsequent call did not return exit code 2 or new body (exit: ${EXIT_CODE_V2})"
  fi
else
  fail "Skipping Test 4: script not executable"
fi

# Test 5: Graceful fallback on network unreachable or offline
echo "Test 5: Graceful fallback on network error"
if [[ -x "${HOOK_SCRIPT}" ]]; then
  OFFLINE_URL="http://127.0.0.1:59999/unreachable"
  EXIT_CODE_OFFLINE=0
  "${HOOK_SCRIPT}" "${OFFLINE_URL}" >/dev/null 2>&1 || EXIT_CODE_OFFLINE=$?
  if [[ "${EXIT_CODE_OFFLINE}" -eq 0 ]]; then
    pass "Unreachable URL falls back gracefully with exit code 0"
  else
    fail "Unreachable URL exited with code ${EXIT_CODE_OFFLINE}, expected 0"
  fi
fi

# Test 6: Empty input handling
echo "Test 6: Empty input handling"
if [[ -x "${HOOK_SCRIPT}" ]]; then
  EXIT_CODE_EMPTY=0
  echo "" | "${HOOK_SCRIPT}" >/dev/null 2>&1 || EXIT_CODE_EMPTY=$?
  if [[ "${EXIT_CODE_EMPTY}" -eq 0 ]]; then
    pass "Empty input exits 0 without error"
  else
    fail "Empty input exited with code ${EXIT_CODE_EMPTY}, expected 0"
  fi
fi
fi

# Test 7: Workspace Isolation & Non-Pollution ([CACHE-ISOL-01], [CACHE-NOPOLL-01])
if should_run "isolation"; then
  echo "============================================================"
  echo "Test 7: Workspace Isolation & Non-Pollution ([CACHE-ISOL-01], [CACHE-NOPOLL-01])"
  echo "============================================================"

  # 7.1 [CACHE-NOPOLL-01]: Unqualified foreign repository with stdin toolCall
  echo "Scenario 7.1: [CACHE-NOPOLL-01] Unqualified foreign repository with stdin toolCall exits 0 without creating .scratch"
  FOREIGN_DIR="${TEST_TMP_DIR}/foreign_repo_stdin"
  mkdir -p "${FOREIGN_DIR}"
  STDIN_JSON="{\"toolCall\": {\"name\": \"read_url_content\", \"args\": {\"Url\": \"${TARGET_URL}\"}}}"
  EXIT_CODE=0
  echo "${STDIN_JSON}" | REPO_ROOT="${FOREIGN_DIR}" "${HOOK_SCRIPT}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Unqualified foreign repository with stdin exits code 0"
  else
    fail "Unqualified foreign repository with stdin exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${FOREIGN_DIR}/.scratch" ]]; then
    pass "No .scratch directory created in unqualified foreign repository"
  else
    fail "Unqualified foreign repository was polluted with .scratch directory!"
  fi

  # 7.2 [CACHE-NOPOLL-01]: Unqualified foreign repository with CLI argument
  echo "Scenario 7.2: [CACHE-NOPOLL-01] Unqualified foreign repository with CLI argument exits 0 without creating .scratch"
  FOREIGN_DIR_CLI="${TEST_TMP_DIR}/foreign_repo_cli"
  mkdir -p "${FOREIGN_DIR_CLI}"
  EXIT_CODE=0
  REPO_ROOT="${FOREIGN_DIR_CLI}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Unqualified foreign repository with CLI argument exits code 0"
  else
    fail "Unqualified foreign repository with CLI argument exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${FOREIGN_DIR_CLI}/.scratch" ]]; then
    pass "No .scratch directory created in unqualified foreign repository (CLI)"
  else
    fail "Unqualified foreign repository (CLI) was polluted with .scratch directory!"
  fi

  # 7.3 [CACHE-NOPOLL-01]: Unqualified foreign repository with non-agy-matt plugin.json
  echo "Scenario 7.3: Foreign plugin.json (name != agy-matt) exits 0 without creating .scratch"
  FOREIGN_PLUGIN_DIR="${TEST_TMP_DIR}/foreign_plugin"
  mkdir -p "${FOREIGN_PLUGIN_DIR}"
  echo '{"name": "unrelated-plugin", "version": "1.0.0"}' > "${FOREIGN_PLUGIN_DIR}/plugin.json"
  EXIT_CODE=0
  REPO_ROOT="${FOREIGN_PLUGIN_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Foreign plugin repository exits code 0"
  else
    fail "Foreign plugin repository exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${FOREIGN_PLUGIN_DIR}/.scratch" ]]; then
    pass "No .scratch directory created in foreign plugin repository"
  else
    fail "Foreign plugin repository was polluted with .scratch directory!"
  fi

  # 7.4 [CACHE-ISOL-01]: Qualified workspace via plugin.json declaring "name": "agy-matt"
  echo "Scenario 7.4: [CACHE-ISOL-01] Qualified workspace with plugin.json creates cache and handles HTTP 304"
  # Set isolated mock server content
  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-isol\"", "body": "<html>Isolation Body</html>"}' >/dev/null

  QUAL_PLUGIN_DIR="${TEST_TMP_DIR}/qual_plugin"
  mkdir -p "${QUAL_PLUGIN_DIR}"
  echo '{"name": "agy-matt", "version": "1.0.0"}' > "${QUAL_PLUGIN_DIR}/plugin.json"
  EXIT_CODE=0
  REPO_ROOT="${QUAL_PLUGIN_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Initial fetch in plugin.json qualified workspace exits code 0"
  else
    fail "Initial fetch in plugin.json qualified workspace exited with code ${EXIT_CODE}, expected 0"
  fi
  EXPECTED_CACHE_FILE_PLUGIN="${QUAL_PLUGIN_DIR}/.scratch/cache/${EXPECTED_HASH}.json"
  if [[ -f "${EXPECTED_CACHE_FILE_PLUGIN}" ]]; then
    pass "Cache file created in qualified workspace: ${EXPECTED_CACHE_FILE_PLUGIN}"
  else
    fail "Cache file not created in qualified workspace: ${EXPECTED_CACHE_FILE_PLUGIN}"
  fi
  # Second fetch should hit 304 and exit code 2
  EXIT_CODE_304=0
  OUT_304=$(REPO_ROOT="${QUAL_PLUGIN_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>/dev/null) || EXIT_CODE_304=$?
  if [[ "${EXIT_CODE_304}" -eq 2 ]]; then
    pass "HTTP 304 Not Modified in qualified workspace exits with code 2"
  else
    fail "HTTP 304 in qualified workspace returned exit code ${EXIT_CODE_304}, expected 2"
  fi
  if echo "${OUT_304}" | grep -q "Isolation Body"; then
    pass "HTTP 304 in qualified workspace streamed cached body"
  else
    fail "HTTP 304 in qualified workspace did not stream cached body: '${OUT_304}'"
  fi

  # 7.5 [CACHE-ISOL-01]: Qualified workspace via .agents/plugins/agy-matt/ directory
  echo "Scenario 7.5: [CACHE-ISOL-01] Qualified workspace with .agents/plugins/agy-matt/ directory creates cache"
  QUAL_AGENTS_DIR="${TEST_TMP_DIR}/qual_agents"
  mkdir -p "${QUAL_AGENTS_DIR}/.agents/plugins/agy-matt"
  EXIT_CODE=0
  REPO_ROOT="${QUAL_AGENTS_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 && -d "${QUAL_AGENTS_DIR}/.scratch/cache" ]]; then
    pass "Qualified workspace with .agents/plugins/agy-matt/ creates .scratch/cache"
  else
    fail "Failed qualification via .agents/plugins/agy-matt/ (exit: ${EXIT_CODE})"
  fi

  # 7.6 [CACHE-ISOL-01]: Qualified workspace via CONSTRAINTS.md
  echo "Scenario 7.6: [CACHE-ISOL-01] Qualified workspace with CONSTRAINTS.md creates cache"
  QUAL_CONSTRAINTS_DIR="${TEST_TMP_DIR}/qual_constraints"
  mkdir -p "${QUAL_CONSTRAINTS_DIR}"
  echo "# Quality Constraints" > "${QUAL_CONSTRAINTS_DIR}/CONSTRAINTS.md"
  EXIT_CODE=0
  REPO_ROOT="${QUAL_CONSTRAINTS_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 && -d "${QUAL_CONSTRAINTS_DIR}/.scratch/cache" ]]; then
    pass "Qualified workspace with CONSTRAINTS.md creates .scratch/cache"
  else
    fail "Failed qualification via CONSTRAINTS.md (exit: ${EXIT_CODE})"
  fi

  # 7.7 [CACHE-ISOL-01]: Qualified workspace via .agents/matt-gate.json
  echo "Scenario 7.7: [CACHE-ISOL-01] Qualified workspace with .agents/matt-gate.json creates cache"
  QUAL_GATE_DIR="${TEST_TMP_DIR}/qual_gate"
  mkdir -p "${QUAL_GATE_DIR}/.agents"
  echo '{"version": 1}' > "${QUAL_GATE_DIR}/.agents/matt-gate.json"
  EXIT_CODE=0
  REPO_ROOT="${QUAL_GATE_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 && -d "${QUAL_GATE_DIR}/.scratch/cache" ]]; then
    pass "Qualified workspace with .agents/matt-gate.json creates .scratch/cache"
  else
    fail "Failed qualification via .agents/matt-gate.json (exit: ${EXIT_CODE})"
  fi

  # 7.8 [CACHE-ISOL-01]: Qualified workspace via pre-existing .scratch/ directory
  echo "Scenario 7.8: [CACHE-ISOL-01] Qualified workspace with existing .scratch/ directory creates cache"
  QUAL_SCRATCH_DIR="${TEST_TMP_DIR}/qual_scratch"
  mkdir -p "${QUAL_SCRATCH_DIR}/.scratch"
  EXIT_CODE=0
  REPO_ROOT="${QUAL_SCRATCH_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 && -d "${QUAL_SCRATCH_DIR}/.scratch/cache" ]]; then
    pass "Qualified workspace with existing .scratch/ directory creates .scratch/cache"
  else
    fail "Failed qualification via existing .scratch/ directory (exit: ${EXIT_CODE})"
  fi

  # 7.9: Trailing slashes and symlinked workspace roots qualify cleanly
  echo "Scenario 7.9: Symlinked root and trailing slashes qualify and create cache"
  QUAL_REAL_DIR="${TEST_TMP_DIR}/qual_real"
  mkdir -p "${QUAL_REAL_DIR}"
  echo '{"name": "agy-matt"}' > "${QUAL_REAL_DIR}/plugin.json"
  QUAL_SYMLINK_DIR="${TEST_TMP_DIR}/qual_symlink"
  ln -s "${QUAL_REAL_DIR}" "${QUAL_SYMLINK_DIR}"
  EXIT_CODE=0
  REPO_ROOT="${QUAL_SYMLINK_DIR}/" "${HOOK_SCRIPT}" "${TARGET_URL}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 && -d "${QUAL_REAL_DIR}/.scratch/cache" ]]; then
    pass "Symlinked workspace root with trailing slash qualifies and creates cache"
  else
    fail "Failed qualification on symlinked workspace root with trailing slash (exit: ${EXIT_CODE})"
  fi
fi

# Test 8: Fault Tolerance & Hardening ([ERR-CACHE-IO-01], [EDGE-CACHE-MALFORMED-INPUT-01])
if should_run "fault_tolerance"; then
  echo "============================================================"
  echo "Test 8: Fault Tolerance & Hardening ([ERR-CACHE-IO-01], [EDGE-CACHE-MALFORMED-INPUT-01])"
  echo "============================================================"

  # 8.1 [ERR-CACHE-IO-01]: Qualified workspace with read-only .scratch directory (chmod 555)
  echo "Scenario 8.1: [ERR-CACHE-IO-01] Qualified workspace with chmod 555 .scratch exits 0 without fatal error"
  RO_SCRATCH_DIR="${TEST_TMP_DIR}/ro_scratch"
  mkdir -p "${RO_SCRATCH_DIR}/.scratch"
  echo '{"name": "agy-matt"}' > "${RO_SCRATCH_DIR}/plugin.json"
  chmod 555 "${RO_SCRATCH_DIR}/.scratch"
  EXIT_CODE=0
  ERR_OUT=$(REPO_ROOT="${RO_SCRATCH_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || EXIT_CODE=$?
  chmod 755 "${RO_SCRATCH_DIR}/.scratch" 2>/dev/null || true
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Read-only .scratch directory fails safe with exit code 0"
  else
    fail "Read-only .scratch directory terminated with fatal exit code ${EXIT_CODE}: ${ERR_OUT}"
  fi

  # 8.2 [ERR-CACHE-IO-01]: Qualified workspace where .scratch/cache directory exists with chmod 555
  echo "Scenario 8.2: [ERR-CACHE-IO-01] Existing chmod 555 .scratch/cache exits 0 without fatal error"
  RO_CACHE_DIR="${TEST_TMP_DIR}/ro_cache"
  mkdir -p "${RO_CACHE_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${RO_CACHE_DIR}/plugin.json"
  chmod 555 "${RO_CACHE_DIR}/.scratch/cache"
  EXIT_CODE=0
  ERR_OUT=$(REPO_ROOT="${RO_CACHE_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || EXIT_CODE=$?
  chmod 755 "${RO_CACHE_DIR}/.scratch/cache" 2>/dev/null || true
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Read-only .scratch/cache directory fails safe with exit code 0"
  else
    fail "Read-only .scratch/cache directory terminated with fatal exit code ${EXIT_CODE}: ${ERR_OUT}"
  fi

  # 8.3 [ERR-CACHE-IO-01]: Qualified workspace situated on read-only root directory (chmod 555)
  echo "Scenario 8.3: [ERR-CACHE-IO-01] Read-only workspace root (chmod 555) fails safe with exit code 0"
  RO_ROOT_DIR="${TEST_TMP_DIR}/ro_root"
  mkdir -p "${RO_ROOT_DIR}"
  echo '{"name": "agy-matt"}' > "${RO_ROOT_DIR}/plugin.json"
  chmod 555 "${RO_ROOT_DIR}"
  EXIT_CODE=0
  ERR_OUT=$(REPO_ROOT="${RO_ROOT_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || EXIT_CODE=$?
  chmod 755 "${RO_ROOT_DIR}" 2>/dev/null || true
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Read-only workspace root fails safe with exit code 0"
  else
    fail "Read-only workspace root terminated with fatal exit code ${EXIT_CODE}: ${ERR_OUT}"
  fi

  # 8.4 [EDGE-CACHE-MALFORMED-INPUT-01]: Empty stdin input exits 0 immediately without cache creation
  echo "Scenario 8.4: [EDGE-CACHE-MALFORMED-INPUT-01] Empty stdin input exits 0 without cache creation"
  MALFORMED_DIR="${TEST_TMP_DIR}/malformed_tests"
  mkdir -p "${MALFORMED_DIR}"
  echo '{"name": "agy-matt"}' > "${MALFORMED_DIR}/plugin.json"
  EXIT_CODE=0
  echo -n "" | REPO_ROOT="${MALFORMED_DIR}" "${HOOK_SCRIPT}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Empty stdin input exits code 0"
  else
    fail "Empty stdin input exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${MALFORMED_DIR}/.scratch" ]]; then
    pass "Empty stdin input did not create .scratch directory"
  else
    fail "Empty stdin input created .scratch directory"
  fi

  # 8.5 [EDGE-CACHE-MALFORMED-INPUT-01]: Whitespace-only stdin input
  echo "Scenario 8.5: [EDGE-CACHE-MALFORMED-INPUT-01] Whitespace-only stdin input exits 0 without cache creation"
  WS_DIR="${TEST_TMP_DIR}/whitespace_tests"
  mkdir -p "${WS_DIR}"
  echo '{"name": "agy-matt"}' > "${WS_DIR}/plugin.json"
  EXIT_CODE=0
  printf "   \n\t  \r\n" | REPO_ROOT="${WS_DIR}" "${HOOK_SCRIPT}" >/dev/null 2>&1 || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Whitespace stdin input exits code 0"
  else
    fail "Whitespace stdin input exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${WS_DIR}/.scratch" ]]; then
    pass "Whitespace stdin input did not create .scratch directory"
  else
    fail "Whitespace stdin input created .scratch directory"
  fi

  # 8.6 [EDGE-CACHE-MALFORMED-INPUT-01]: Non-JSON plain text input
  echo "Scenario 8.6: [EDGE-CACHE-MALFORMED-INPUT-01] Non-JSON plain text input exits 0 without tracebacks"
  NONJSON_DIR="${TEST_TMP_DIR}/nonjson_tests"
  mkdir -p "${NONJSON_DIR}"
  echo '{"name": "agy-matt"}' > "${NONJSON_DIR}/plugin.json"
  EXIT_CODE=0
  OUT=$(printf "not valid json at all\nrandom line 2" | REPO_ROOT="${NONJSON_DIR}" "${HOOK_SCRIPT}" 2>&1) || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Non-JSON text input exits code 0"
  else
    fail "Non-JSON text input exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${NONJSON_DIR}/.scratch" ]]; then
    pass "Non-JSON text input did not create .scratch directory"
  else
    fail "Non-JSON text input created .scratch directory"
  fi
  if echo "${OUT}" | grep -q "Traceback"; then
    fail "Non-JSON text input dumped Python traceback: ${OUT}"
  else
    pass "Non-JSON text input produced no unhandled Python exceptions"
  fi

  # 8.7 [EDGE-CACHE-MALFORMED-INPUT-01]: Truncated JSON input
  echo "Scenario 8.7: [EDGE-CACHE-MALFORMED-INPUT-01] Truncated JSON input exits 0 without tracebacks"
  TRUNC_DIR="${TEST_TMP_DIR}/trunc_tests"
  mkdir -p "${TRUNC_DIR}"
  echo '{"name": "agy-matt"}' > "${TRUNC_DIR}/plugin.json"
  EXIT_CODE=0
  OUT=$(printf '{"toolCall": {"name": "read_url_content", "args": {"Url": "https://' | REPO_ROOT="${TRUNC_DIR}" "${HOOK_SCRIPT}" 2>&1) || EXIT_CODE=$?
  if [[ "${EXIT_CODE}" -eq 0 ]]; then
    pass "Truncated JSON input exits code 0"
  else
    fail "Truncated JSON input exited with code ${EXIT_CODE}, expected 0"
  fi
  if [[ ! -d "${TRUNC_DIR}/.scratch" ]]; then
    pass "Truncated JSON input did not create .scratch directory"
  else
    fail "Truncated JSON input created .scratch directory"
  fi
  if echo "${OUT}" | grep -q "Traceback"; then
    fail "Truncated JSON input dumped Python traceback: ${OUT}"
  else
    pass "Truncated JSON input produced no unhandled Python exceptions"
  fi

  # 8.8 [EDGE-CACHE-MALFORMED-INPUT-01]: toolCall missing Url arguments (empty, null, non-dict)
  echo "Scenario 8.8: [EDGE-CACHE-MALFORMED-INPUT-01] toolCall missing Url arguments exits 0 without cache creation"
  MISSING_DIR="${TEST_TMP_DIR}/missing_tests"
  mkdir -p "${MISSING_DIR}"
  echo '{"name": "agy-matt"}' > "${MISSING_DIR}/plugin.json"
  PAYLOADS=(
    '{"toolCall": {}}'
    '{"toolCall": {"name": "read_url_content"}}'
    '{"toolCall": {"name": "read_url_content", "args": {}}}'
    '{"toolCall": {"name": "read_url_content", "args": {"Url": null}}}'
    '{"toolCall": {"name": "read_url_content", "args": {"Url": ""}}}'
    '{"toolCall": {"name": "read_url_content", "args": {"other": "value"}}}'
    '{"toolCall": null}'
    '{"toolCall": "not-a-dict"}'
    '{"toolCall": 123}'
    '{"somethingElse": 42}'
    '[]'
  )
  ALL_MISSING_PASSED=1
  for payload in "${PAYLOADS[@]}"; do
    SUB_EXIT=0
    SUB_OUT=$(echo "${payload}" | REPO_ROOT="${MISSING_DIR}" "${HOOK_SCRIPT}" 2>&1) || SUB_EXIT=$?
    if [[ "${SUB_EXIT}" -ne 0 || -d "${MISSING_DIR}/.scratch" ]]; then
      ALL_MISSING_PASSED=0
      fail "Missing/null Url payload '${payload}' failed (exit: ${SUB_EXIT}, out: ${SUB_OUT})"
    fi
  done
  if [[ "${ALL_MISSING_PASSED}" -eq 1 ]]; then
    pass "All malformed/missing Url payloads exit code 0 without creating .scratch"
  fi

  # 8.9 [EDGE-CACHE-MALFORMED-INPUT-01]: Non-HTTP URIs exit 0 without cache creation
  echo "Scenario 8.9: [EDGE-CACHE-MALFORMED-INPUT-01] Non-HTTP URIs exit 0 without cache creation"
  NONHTTP_DIR="${TEST_TMP_DIR}/nonhttp_tests"
  mkdir -p "${NONHTTP_DIR}"
  echo '{"name": "agy-matt"}' > "${NONHTTP_DIR}/plugin.json"
  NON_HTTP_URIS=(
    "file:///etc/hosts"
    "data:text/html;base64,PGgxPkhlbGxvPC9oMT4="
    "ftp://ftp.example.com/file.txt"
    "javascript:void(0)"
    "urn:isbn:0451450523"
  )
  ALL_NONHTTP_PASSED=1
  for uri in "${NON_HTTP_URIS[@]}"; do
    # Test via CLI argument
    CLI_EXIT=0
    REPO_ROOT="${NONHTTP_DIR}" "${HOOK_SCRIPT}" "${uri}" >/dev/null 2>&1 || CLI_EXIT=$?
    if [[ "${CLI_EXIT}" -ne 0 || -d "${NONHTTP_DIR}/.scratch" ]]; then
      ALL_NONHTTP_PASSED=0
      fail "Non-HTTP URI via CLI '${uri}' failed (exit: ${CLI_EXIT})"
    fi

    # Test via stdin JSON
    STDIN_EXIT=0
    JSON_PAYLOAD="{\"toolCall\": {\"name\": \"read_url_content\", \"args\": {\"Url\": \"${uri}\"}}}"
    echo "${JSON_PAYLOAD}" | REPO_ROOT="${NONHTTP_DIR}" "${HOOK_SCRIPT}" >/dev/null 2>&1 || STDIN_EXIT=$?
    if [[ "${STDIN_EXIT}" -ne 0 || -d "${NONHTTP_DIR}/.scratch" ]]; then
      ALL_NONHTTP_PASSED=0
      fail "Non-HTTP URI via stdin '${uri}' failed (exit: ${STDIN_EXIT})"
    fi
  done
  if [[ "${ALL_NONHTTP_PASSED}" -eq 1 ]]; then
    pass "All non-HTTP URIs exit code 0 without creating .scratch via CLI and stdin"
  fi
fi

# Test 9: Pre-Existing Scratch Qualification & Corrupt Cache Recovery ([EDGE-CACHE-EXISTING-SCRATCH-01], [ERR-CACHE-CORRUPT-ENTRY-01])
if should_run "scratch_and_corrupt"; then
  echo "============================================================"
  echo "Test 9: Pre-Existing Scratch Qualification & Corrupt Cache Recovery"
  echo "============================================================"

  # 9.1 [EDGE-CACHE-EXISTING-SCRATCH-01]: Pre-existing .scratch directory in consumer project qualifies workspace
  echo "Scenario 9.1: [EDGE-CACHE-EXISTING-SCRATCH-01] Pre-existing .scratch directory in consumer project qualifies workspace"
  CONSUMER_DIR="${TEST_TMP_DIR}/consumer_existing_scratch"
  mkdir -p "${CONSUMER_DIR}/.scratch/issues"
  echo "active task notes" > "${CONSUMER_DIR}/.scratch/issues/01-task.md"

  # Ensure no agy-matt markers exist
  if [[ -f "${CONSUMER_DIR}/plugin.json" || -d "${CONSUMER_DIR}/.agents" || -f "${CONSUMER_DIR}/CONSTRAINTS.md" ]]; then
    fail "Consumer directory unexpectedly contains agy-matt markers"
  fi

  # Update mock server state
  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-scratch-consumer\"", "body": "<html>Consumer Scratch Body</html>"}' >/dev/null

  # First invocation: initial fetch should create .scratch/cache and store response
  CONSUMER_EXIT=0
  CONSUMER_OUT=$(REPO_ROOT="${CONSUMER_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || CONSUMER_EXIT=$?
  if [[ "${CONSUMER_EXIT}" -eq 0 ]]; then
    pass "Initial fetch in consumer project with existing .scratch exits code 0"
  else
    fail "Initial fetch in consumer project exited with code ${CONSUMER_EXIT}: ${CONSUMER_OUT}"
  fi

  EXPECTED_CONSUMER_CACHE="${CONSUMER_DIR}/.scratch/cache/${EXPECTED_HASH}.json"
  if [[ -f "${EXPECTED_CONSUMER_CACHE}" ]]; then
    pass "Cache file created in consumer .scratch/cache: ${EXPECTED_CONSUMER_CACHE}"
  else
    fail "Cache file not created in consumer .scratch/cache"
  fi

  # Verify payload integrity
  SAVED_ETAG=$(python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        d = json.load(f)
    print(d.get("etag", ""))
except Exception:
    pass
' "${EXPECTED_CONSUMER_CACHE}" 2>/dev/null || true)
  if [[ "${SAVED_ETAG}" == '"etag-scratch-consumer"' ]]; then
    pass "Cache entry in consumer project recorded correct ETag"
  else
    fail "Cache entry in consumer project recorded ETag '${SAVED_ETAG}', expected '\"etag-scratch-consumer\"'"
  fi

  # Non-pollution check: verify nothing created outside .scratch
  OUTSIDE_FILES=$(find "${CONSUMER_DIR}" -mindepth 1 -maxdepth 1 ! -name ".scratch" 2>/dev/null || true)
  if [[ -z "${OUTSIDE_FILES}" ]]; then
    pass "No files or directories created outside .scratch/ in consumer project"
  else
    fail "Consumer project polluted outside .scratch/: ${OUTSIDE_FILES}"
  fi

  # Second invocation: conditional revalidation should hit 304 and exit code 2
  REVAL_EXIT=0
  REVAL_OUT=$(REPO_ROOT="${CONSUMER_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || REVAL_EXIT=$?
  if [[ "${REVAL_EXIT}" -eq 2 ]]; then
    pass "Subsequent request in consumer project with existing .scratch hits 304 and exits code 2"
  else
    fail "Subsequent request returned exit code ${REVAL_EXIT}, expected 2"
  fi
  if echo "${REVAL_OUT}" | grep -q "Consumer Scratch Body"; then
    pass "Subsequent request streamed cached body"
  else
    fail "Subsequent request did not stream cached body: '${REVAL_OUT}'"
  fi

  # 9.2 [EDGE-CACHE-EXISTING-SCRATCH-01]: Pre-existing .scratch directory with stdin JSON toolCall
  echo "Scenario 9.2: [EDGE-CACHE-EXISTING-SCRATCH-01] Pre-existing .scratch directory with stdin toolCall"
  STDIN_JSON="{\"toolCall\": {\"name\": \"read_url_content\", \"args\": {\"Url\": \"${TARGET_URL}\"}}}"
  STDIN_EXIT=0
  STDIN_OUT=$(echo "${STDIN_JSON}" | REPO_ROOT="${CONSUMER_DIR}" "${HOOK_SCRIPT}" 2>&1) || STDIN_EXIT=$?
  if [[ "${STDIN_EXIT}" -eq 2 && "${STDIN_OUT}" == *"Consumer Scratch Body"* ]]; then
    pass "Stdin toolCall in consumer project with .scratch hits 304 and streams cached body"
  else
    fail "Stdin toolCall failed (exit: ${STDIN_EXIT}, out: ${STDIN_OUT})"
  fi

  # 9.3 [ERR-CACHE-CORRUPT-ENTRY-01]: Truncated JSON cache entry falls back to fresh HTTP fetch without failing
  echo "Scenario 9.3: [ERR-CACHE-CORRUPT-ENTRY-01] Truncated JSON cache entry recovers gracefully"
  CORRUPT_TRUNC_DIR="${TEST_TMP_DIR}/corrupt_trunc"
  mkdir -p "${CORRUPT_TRUNC_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${CORRUPT_TRUNC_DIR}/plugin.json"
  TRUNC_FILE="${CORRUPT_TRUNC_DIR}/.scratch/cache/${EXPECTED_HASH}.json"
  printf '{"url": "%s", "hash": "%s", "etag": "abc' "${TARGET_URL}" "${EXPECTED_HASH}" > "${TRUNC_FILE}"

  # Set mock server state for fresh fetch
  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-fresh-trunc\"", "body": "<html>Recovered Truncated</html>"}' >/dev/null

  TRUNC_RUN_EXIT=0
  TRUNC_RUN_OUT=$(REPO_ROOT="${CORRUPT_TRUNC_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || TRUNC_RUN_EXIT=$?
  if [[ "${TRUNC_RUN_EXIT}" -eq 0 ]]; then
    pass "Truncated cache entry handled gracefully, exits code 0"
  else
    fail "Truncated cache entry resulted in fatal exit code ${TRUNC_RUN_EXIT}: ${TRUNC_RUN_OUT}"
  fi

  if echo "${TRUNC_RUN_OUT}" | grep -q "Traceback"; then
    fail "Truncated cache entry dumped Python traceback: ${TRUNC_RUN_OUT}"
  else
    pass "Truncated cache entry produced no Python tracebacks"
  fi

  # Verify that cache file was overwritten with valid fresh content
  RECOVERED_ETAG=$(python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        d = json.load(f)
    print(d.get("etag", ""))
except Exception:
    pass
' "${TRUNC_FILE}" 2>/dev/null || true)
  if [[ "${RECOVERED_ETAG}" == '"etag-fresh-trunc"' ]]; then
    pass "Truncated cache entry was recovered with valid fresh ETag"
  else
    fail "Truncated cache entry was not recovered, ETag is: '${RECOVERED_ETAG}'"
  fi

  # Follow-up request should now hit 304 and exit code 2
  TRUNC_REVAL_EXIT=0
  TRUNC_REVAL_OUT=$(REPO_ROOT="${CORRUPT_TRUNC_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || TRUNC_REVAL_EXIT=$?
  if [[ "${TRUNC_REVAL_EXIT}" -eq 2 && "${TRUNC_REVAL_OUT}" == *"Recovered Truncated"* ]]; then
    pass "Follow-up request hits 304 using recovered cache entry"
  else
    fail "Follow-up request failed on recovered cache entry (exit: ${TRUNC_REVAL_EXIT}, out: ${TRUNC_REVAL_OUT})"
  fi

  # 9.4 [ERR-CACHE-CORRUPT-ENTRY-01]: Non-JSON garbage in cache entry falls back to fresh HTTP fetch
  echo "Scenario 9.4: [ERR-CACHE-CORRUPT-ENTRY-01] Non-JSON garbage cache entry recovers gracefully"
  CORRUPT_GARBAGE_DIR="${TEST_TMP_DIR}/corrupt_garbage"
  mkdir -p "${CORRUPT_GARBAGE_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${CORRUPT_GARBAGE_DIR}/plugin.json"
  GARBAGE_FILE="${CORRUPT_GARBAGE_DIR}/.scratch/cache/${EXPECTED_HASH}.json"
  printf "<<<CORRUPTED_NON_JSON_DATA_12345>>>\n\x00\x01\x02" > "${GARBAGE_FILE}"

  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-fresh-garbage\"", "body": "<html>Recovered Garbage</html>"}' >/dev/null

  GARBAGE_RUN_EXIT=0
  GARBAGE_RUN_OUT=$(REPO_ROOT="${CORRUPT_GARBAGE_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || GARBAGE_RUN_EXIT=$?
  if [[ "${GARBAGE_RUN_EXIT}" -eq 0 ]]; then
    pass "Non-JSON garbage cache entry handled gracefully, exits code 0"
  else
    fail "Non-JSON garbage cache entry failed with fatal exit code ${GARBAGE_RUN_EXIT}: ${GARBAGE_RUN_OUT}"
  fi
  if echo "${GARBAGE_RUN_OUT}" | grep -q "Traceback"; then
    fail "Non-JSON garbage cache entry dumped Python traceback: ${GARBAGE_RUN_OUT}"
  else
    pass "Non-JSON garbage cache entry produced no Python tracebacks"
  fi

  # 9.5 [ERR-CACHE-CORRUPT-ENTRY-01]: Empty (0-byte) cache entry falls back to fresh HTTP fetch
  echo "Scenario 9.5: [ERR-CACHE-CORRUPT-ENTRY-01] Empty (0-byte) cache entry recovers gracefully"
  EMPTY_DIR="${TEST_TMP_DIR}/corrupt_empty"
  mkdir -p "${EMPTY_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${EMPTY_DIR}/plugin.json"
  EMPTY_FILE="${EMPTY_DIR}/.scratch/cache/${EXPECTED_HASH}.json"
  touch "${EMPTY_FILE}"

  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-fresh-empty\"", "body": "<html>Recovered Empty</html>"}' >/dev/null

  EMPTY_RUN_EXIT=0
  EMPTY_RUN_OUT=$(REPO_ROOT="${EMPTY_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || EMPTY_RUN_EXIT=$?
  if [[ "${EMPTY_RUN_EXIT}" -eq 0 ]]; then
    pass "Empty cache entry handled gracefully, exits code 0"
  else
    fail "Empty cache entry failed with fatal exit code ${EMPTY_RUN_EXIT}: ${EMPTY_RUN_OUT}"
  fi
  if echo "${EMPTY_RUN_OUT}" | grep -q "Traceback"; then
    fail "Empty cache entry dumped Python traceback: ${EMPTY_RUN_OUT}"
  else
    pass "Empty cache entry produced no Python tracebacks"
  fi

  # 9.6 [ERR-CACHE-CORRUPT-ENTRY-01]: Non-dict JSON in cache entry (array, null, scalar)
  echo "Scenario 9.6: [ERR-CACHE-CORRUPT-ENTRY-01] Non-dict JSON cache entries recover gracefully"
  NONDICT_DIR="${TEST_TMP_DIR}/corrupt_nondict"
  mkdir -p "${NONDICT_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${NONDICT_DIR}/plugin.json"
  NONDICT_FILE="${NONDICT_DIR}/.scratch/cache/${EXPECTED_HASH}.json"

  NONDICT_CASES=('["an", "array"]' 'null' '"just a string"' '42')
  ALL_NONDICT_OK=1
  for nd_case in "${NONDICT_CASES[@]}"; do
    printf "%s" "${nd_case}" > "${NONDICT_FILE}"
    ND_EXIT=0
    ND_OUT=$(REPO_ROOT="${NONDICT_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || ND_EXIT=$?
    if [[ "${ND_EXIT}" -ne 0 || "${ND_OUT}" == *"Traceback"* ]]; then
      ALL_NONDICT_OK=0
      fail "Non-dict case '${nd_case}' failed (exit: ${ND_EXIT}, out: ${ND_OUT})"
    fi
  done
  if [[ "${ALL_NONDICT_OK}" -eq 1 ]]; then
    pass "All non-dict JSON cache entries handled gracefully without errors"
  fi

  # 9.7 [ERR-CACHE-CORRUPT-ENTRY-01]: Corrupted cache entry with missing/null body must not emit exit 2 with empty body
  echo "Scenario 9.7: [ERR-CACHE-CORRUPT-ENTRY-01] Cache entry with matching ETag but missing/null body does not exit 2"
  MISSING_BODY_DIR="${TEST_TMP_DIR}/corrupt_missing_body"
  mkdir -p "${MISSING_BODY_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${MISSING_BODY_DIR}/plugin.json"
  MB_FILE="${MISSING_BODY_DIR}/.scratch/cache/${EXPECTED_HASH}.json"

  curl -s -X POST "http://127.0.0.1:${MOCK_PORT}/update" \
    -d '{"etag": "\"etag-no-body\"", "body": "<html>Fresh Real Body</html>"}' >/dev/null

  # Write cache entry that has matching ETag but body is null
  echo '{"url": "'"${TARGET_URL}"'", "etag": "\"etag-no-body\"", "body": null}' > "${MB_FILE}"

  MB_EXIT=0
  MB_OUT=$(REPO_ROOT="${MISSING_BODY_DIR}" "${HOOK_SCRIPT}" "${TARGET_URL}" 2>&1) || MB_EXIT=$?
  # It must NOT exit 2 with empty/null or crash with TypeError; it must exit 0 and fetch fresh
  if [[ "${MB_EXIT}" -eq 0 && "${MB_OUT}" != *"Traceback"* ]]; then
    pass "Cache entry with null body bypassed exit 2 and exited 0 without error"
  else
    fail "Cache entry with null body failed (exit: ${MB_EXIT}, out: ${MB_OUT})"
  fi

  # 9.8 [ERR-CACHE-CORRUPT-ENTRY-01]: Corrupted cache entry with unreachable server exits 0 without fatal error
  echo "Scenario 9.8: [ERR-CACHE-CORRUPT-ENTRY-01] Corrupted cache entry with unreachable server exits 0"
  UNREACH_DIR="${TEST_TMP_DIR}/corrupt_unreach"
  mkdir -p "${UNREACH_DIR}/.scratch/cache"
  echo '{"name": "agy-matt"}' > "${UNREACH_DIR}/plugin.json"
  UNREACH_FILE="${UNREACH_DIR}/.scratch/cache/0000000000000000000000000000000000000000000000000000000000000000.json"
  printf "CORRUPTED_ENTRY" > "${UNREACH_FILE}"

  UNREACH_URL="http://127.0.0.1:59999/unreachable-endpoint"
  UNREACH_EXIT=0
  UNREACH_OUT=$(REPO_ROOT="${UNREACH_DIR}" "${HOOK_SCRIPT}" "${UNREACH_URL}" 2>&1) || UNREACH_EXIT=$?
  if [[ "${UNREACH_EXIT}" -eq 0 ]]; then
    pass "Corrupted cache entry with unreachable server exits 0 without error"
  else
    fail "Corrupted cache entry with unreachable server exited with ${UNREACH_EXIT}: ${UNREACH_OUT}"
  fi
  if echo "${UNREACH_OUT}" | grep -q "Traceback"; then
    fail "Corrupted cache entry with unreachable server dumped Python traceback: ${UNREACH_OUT}"
  else
    pass "Corrupted cache entry with unreachable server produced no Python tracebacks"
  fi
fi

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "${FAILED_COUNT}" -gt 0 ]]; then
  exit 1
fi
exit 0
