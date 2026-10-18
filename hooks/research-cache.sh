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
  INPUT=$(cat || true)
  if [[ -n "${INPUT}" ]]; then
    # Extract URL using python stdlib json parser
    TARGET_URL=$(python3 -c '
import json, sys
data = sys.argv[1].strip()
if not data:
    sys.exit(0)
try:
    obj = json.loads(data)
    if isinstance(obj, dict):
        url = (
            obj.get("toolCall", {}).get("args", {}).get("Url")
            or obj.get("toolCall", {}).get("args", {}).get("url")
            or obj.get("Url")
            or obj.get("url")
            or ""
        )
        print(url)
except Exception:
    if data.startswith("http://") or data.startswith("https://"):
        print(data)
' "${INPUT}" 2>/dev/null || true)
  fi
fi

if [[ -z "${TARGET_URL}" ]]; then
  # No target URL found; allow normal tool execution
  exit 0
fi

# Only cache HTTP/HTTPS requests
if [[ ! "${TARGET_URL}" =~ ^https?:// ]]; then
  exit 0
fi

# 2. Determine Cache Directory and SHA-256 Hash
BASE_DIR="${REPO_ROOT:-$(pwd)}"
CACHE_DIR="${BASE_DIR}/.scratch/cache"
mkdir -p "${CACHE_DIR}"

URL_HASH=$(echo -n "${TARGET_URL}" | sha256sum | awk '{print $1}')
CACHE_FILE="${CACHE_DIR}/${URL_HASH}.json"

TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/research-cache-XXXXXX")
cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

# 3. Check for Existing Cache Entry
if [[ -f "${CACHE_FILE}" ]]; then
  CACHED_ETAG=$(python3 -c '
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print(d.get("etag", "").strip())
except Exception:
    pass
' "${CACHE_FILE}" 2>/dev/null || true)

  if [[ -n "${CACHED_ETAG}" ]]; then
    # Perform conditional HTTP validation using HEAD request with If-None-Match header
    HEAD_OUTPUT="${TMP_DIR}/head_headers.txt"
    if curl -s --connect-timeout 3 --max-time 10 -I --header "If-None-Match: ${CACHED_ETAG}" "${TARGET_URL}" > "${HEAD_OUTPUT}" 2>/dev/null; then
      if grep -qiE '^HTTP/[0-9.]+ 304|304 Not Modified' "${HEAD_OUTPUT}"; then
        # HTTP 304 Not Modified: Cache hit!
        # Output cached body and return exit code 2 immediately
        python3 -c '
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(d.get("body", ""))
except Exception:
    pass
' "${CACHE_FILE}"
        exit 2
      fi
    fi
  fi
fi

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
