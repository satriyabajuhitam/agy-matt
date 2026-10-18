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

echo "============================================================"
echo "Behavioral Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "============================================================"

if [[ "${FAILED_COUNT}" -gt 0 ]]; then
  exit 1
fi
exit 0
