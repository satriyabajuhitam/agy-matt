#!/usr/bin/env bash
# ==============================================================================
# hooks/research-cache.sh
# Antigravity PreToolUse WebFetch Research Cache Hook
# Intercepts web research tool calls (read_url_content), computes SHA-256 hash
# of the target URL, and uses HTTP 304 conditional revalidation with ETag
# headers to bypass redundant external downloads and conserve LLM context tokens.
#
# Contract:
# - HTTP 304 Not Modified: streams cached body to stdout and exits with code 2
#   (signals Antigravity to bypass external execution and use hook response).
# - Cache Miss or HTTP 200 Modified: caches new body/ETag and exits with code 0.
# - Network/Parse Error: exits with code 0 (allows tool to execute unmodified).
# ==============================================================================

set -euo pipefail

TARGET_URL=""

# 1. Resolve Target URL from CLI argument or stdin JSON
if [[ -n "${1:-}" ]]; then
  TARGET_URL="$1"
else
  # Extract URL using python stdlib json parser from stdin
  TARGET_URL=$(python3 -c '
import json, sys

try:
    data = sys.stdin.read().strip()
    if not data:
        sys.exit(0)
    try:
        obj = json.loads(data)
        url = ""
        if isinstance(obj, dict):
            tc = obj.get("toolCall")
            if isinstance(tc, dict):
                args = tc.get("args")
                if isinstance(args, dict):
                    url = args.get("Url") or args.get("url") or ""
            if not url:
                url = obj.get("Url") or obj.get("url") or ""
        if isinstance(url, str) and url.strip():
            print(url.strip())
    except Exception:
        if data.startswith("http://") or data.startswith("https://"):
            print(data)
except Exception:
    pass
' 2>/dev/null || true)
fi

if [[ -z "${TARGET_URL}" ]]; then
  # No target URL found; allow normal tool execution
  exit 0
fi

# Only cache HTTP/HTTPS requests
if [[ ! "${TARGET_URL}" =~ ^https?://[^[:space:]]+ ]]; then
  exit 0
fi

# 2. Determine Cache Directory and SHA-256 Hash
BASE_DIR=$(cd "${REPO_ROOT:-$(pwd)}" 2>/dev/null && pwd -P || echo "${REPO_ROOT:-$(pwd)}")

# Workspace qualification check ([CACHE-ISOL-01], [CACHE-NOPOLL-01])
# Must satisfy at least one canonical marker or existing .scratch/ directory:
# 1. plugin.json declaring "name": "agy-matt"
# 2. .agents/plugins/agy-matt/ directory
# 3. CONSTRAINTS.md or .agents/matt-gate.json
# OR
# 4. An existing .scratch/ directory
IS_QUALIFIED=0
if [[ -d "${BASE_DIR}/.scratch" ]]; then
  IS_QUALIFIED=1
elif [[ -d "${BASE_DIR}/.agents/plugins/agy-matt" ]]; then
  IS_QUALIFIED=1
elif [[ -f "${BASE_DIR}/CONSTRAINTS.md" || -f "${BASE_DIR}/.agents/matt-gate.json" ]]; then
  IS_QUALIFIED=1
elif [[ -f "${BASE_DIR}/plugin.json" ]]; then
  if python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and data.get("name") == "agy-matt":
        sys.exit(0)
except Exception:
    pass
sys.exit(1)
' "${BASE_DIR}/plugin.json" 2>/dev/null; then
    IS_QUALIFIED=1
  fi
fi

if [[ "${IS_QUALIFIED}" -eq 0 ]]; then
  exit 0
fi

CACHE_DIR="${BASE_DIR}/.scratch/cache"
if ! mkdir -p "${CACHE_DIR}" 2>/dev/null; then
  # Fail safe on read-only filesystem or revoked permissions
  exit 0
fi

URL_HASH=$(echo -n "${TARGET_URL}" | sha256sum 2>/dev/null | awk '{print $1}' || true)
if [[ -z "${URL_HASH}" ]]; then
  exit 0
fi

CACHE_FILE="${CACHE_DIR}/${URL_HASH}.json"

TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/research-cache-XXXXXX" 2>/dev/null || true)
if [[ -z "${TMP_DIR}" || ! -d "${TMP_DIR}" ]]; then
  exit 0
fi

cleanup() {
  if [[ -n "${TMP_DIR:-}" && -d "${TMP_DIR}" ]]; then
    rm -rf "${TMP_DIR}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# 3. Check for Existing Cache Entry (cache_lookup seam)
cache_lookup() {
  local cache_file="$1"
  local target_url="$2"
  local tmp_dir="$3"

  if [[ ! -f "${cache_file}" ]]; then
    return 0
  fi

  # Safely parse cache entry; gracefully handle corrupt, truncated, or invalid JSON.
  # The cache entry is only usable if it is valid JSON, a dict, has a non-empty string ETag,
  # and has a non-null string body.
  local cached_etag
  cached_etag=$(python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8", errors="replace") as f:
        data = f.read().strip()
    if not data:
        sys.exit(1)
    obj = json.loads(data)
    if isinstance(obj, dict):
        etag = obj.get("etag")
        body = obj.get("body")
        if isinstance(etag, str) and etag.strip() and isinstance(body, str):
            print(etag.strip())
            sys.exit(0)
except Exception:
    pass
sys.exit(1)
' "${cache_file}" 2>/dev/null || true)

  if [[ -z "${cached_etag}" ]]; then
    # Corrupt, truncated, or invalid cache entry.
    # Invalidate corrupt file and proceed to fresh fetch.
    rm -f "${cache_file}" 2>/dev/null || true
    return 0
  fi

  # Perform conditional HTTP validation using HEAD request with If-None-Match header
  local head_output="${tmp_dir}/head_headers.txt"
  if curl -s --connect-timeout 3 --max-time 10 -I --header "If-None-Match: ${cached_etag}" "${target_url}" > "${head_output}" 2>/dev/null; then
    if grep -qiE '^HTTP/[0-9.]+ 304|304 Not Modified' "${head_output}"; then
      # HTTP 304 Not Modified: Cache hit!
      # Stream cached body and return exit code 2 immediately if body extraction succeeds.
      if python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8", errors="replace") as f:
        d = json.load(f)
    if isinstance(d, dict):
        body = d.get("body")
        if isinstance(body, str):
            sys.stdout.write(body)
            sys.exit(0)
except Exception:
    pass
sys.exit(1)
' "${cache_file}" 2>/dev/null; then
        exit 2
      fi
    fi
  fi

  return 0
}

cache_lookup "${CACHE_FILE}" "${TARGET_URL}" "${TMP_DIR}"

# 4. Cache Miss or Resource Modified (Fetch fresh content and update cache)
FETCH_HEADERS="${TMP_DIR}/fetch_headers.txt"
FETCH_BODY="${TMP_DIR}/fetch_body.txt"

if curl -s --connect-timeout 3 --max-time 10 -D "${FETCH_HEADERS}" -o "${FETCH_BODY}" "${TARGET_URL}" 2>/dev/null; then
  # Extract ETag header if present
  NEW_ETAG=$(grep -i '^etag:' "${FETCH_HEADERS}" 2>/dev/null | head -n 1 | sed -e 's/^[eE][tT][aA][gG]:[[:space:]]*//' -e 's/[[:space:]\r\n]*$//' || true)
  NEW_LAST_MOD=$(grep -i '^last-modified:' "${FETCH_HEADERS}" 2>/dev/null | head -n 1 | sed -e 's/^[lL][aA][sS][tT]-[mM][oO][dD][iI][fF][iI][eE][dD]:[[:space:]]*//' -e 's/[[:space:]\r\n]*$//' || true)

  # Save to cache JSON
  python3 -c '
import json, sys, time
url = sys.argv[1]
url_hash = sys.argv[2]
etag = sys.argv[3]
last_mod = sys.argv[4]
body_file = sys.argv[5]
out_file = sys.argv[6]

try:
    with open(body_file, "r", encoding="utf-8", errors="replace") as f:
        body = f.read()
    payload = {
        "url": url,
        "hash": url_hash,
        "etag": etag,
        "last_modified": last_mod,
        "cached_at": int(time.time()),
        "body": body
    }
    with open(out_file, "w", encoding="utf-8") as out:
        json.dump(payload, out, indent=2)
except Exception:
    pass
' "${TARGET_URL}" "${URL_HASH}" "${NEW_ETAG}" "${NEW_LAST_MOD}" "${FETCH_BODY}" "${CACHE_FILE}" 2>/dev/null || true
fi

# Exit 0 allows tool to proceed normally or marks initial harvest complete
exit 0
