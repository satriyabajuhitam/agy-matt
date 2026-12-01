#!/usr/bin/env bash
# scripts/verify-plugin-integrity.sh
# Entrypoint for the Antigravity Plugin Mechanical Integrity Validator and regression gate.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required to run the Antigravity plugin integrity validator." >&2
    exit 1
fi

RUN_TESTS=false
SKIP_ROUTING=false
INTEGRITY_ARGS=()
UNITTEST_ARGS=()
VALIDATE_ROOT="${REPO_ROOT}"

idx=0
args=("$@")
while [[ $idx -lt ${#args[@]} ]]; do
    arg="${args[$idx]}"
    if [[ "$arg" == "--run-tests" || "$arg" == "--with-tests" ]]; then
        RUN_TESTS=true
    elif [[ "$arg" == "--skip-routing" ]]; then
        SKIP_ROUTING=true
    elif [[ "$arg" == "--root" ]]; then
        if [[ $((idx + 1)) -ge ${#args[@]} ]]; then
            echo "Error: --root requires a directory argument." >&2
            exit 2
        fi
        VALIDATE_ROOT="${args[$((idx + 1))]}"
        idx=$((idx + 1))
    elif [[ "$arg" == --root=* ]]; then
        VALIDATE_ROOT="${arg#--root=}"
    elif [[ "$arg" == "--verbose" || "$arg" == "--no-color" || "$arg" == "--check-collisions" ]]; then
        INTEGRITY_ARGS+=("$arg")
    else
        INTEGRITY_ARGS+=("$arg")
        UNITTEST_ARGS+=("$arg")
    fi
    idx=$((idx + 1))
done

resolve_agy_bin() {
    # Allow explicit override (including empty string) so CI-absence tests remain deterministic on hosts with agy installed.
    if [[ -n "${AGY_CLI_BIN+x}" ]]; then
        if [[ -n "${AGY_CLI_BIN}" && -x "${AGY_CLI_BIN}" ]]; then
            echo "${AGY_CLI_BIN}"
            return 0
        fi
        return 1
    fi
    if command -v agy >/dev/null 2>&1; then
        command -v agy
        return 0
    fi
    if [[ -x "/home/agyuser/.local/bin/agy" ]]; then
        echo "/home/agyuser/.local/bin/agy"
        return 0
    fi
    return 1
}

GATE_EXIT=0

set +e
if [ ${#INTEGRITY_ARGS[@]} -eq 0 ]; then
    python3 "${SCRIPT_DIR}/internal/verify_integrity.py" --root "${VALIDATE_ROOT}"
else
    python3 "${SCRIPT_DIR}/internal/verify_integrity.py" --root "${VALIDATE_ROOT}" "${INTEGRITY_ARGS[@]}"
fi
INT_EXIT=$?
set -e
if [[ "${INT_EXIT}" -ne 0 ]]; then
    GATE_EXIT=1
fi

AGY_BIN="$(resolve_agy_bin || true)"
if [[ -n "${AGY_BIN}" ]]; then
    set +e
    AGY_VAL_OUT="$("${AGY_BIN}" plugin validate --json "${VALIDATE_ROOT}" 2>&1)"
    AGY_VAL_EXIT=$?
    set -e
    if ! python3 - "${AGY_VAL_EXIT}" "${AGY_VAL_OUT}" <<'PYEOF'
import json
import sys

exit_code = int(sys.argv[1])
raw_output = sys.argv[2]

if exit_code != 0:
    print(f"Error: agy plugin validate --json exited with status {exit_code}:", file=sys.stderr)
    print(raw_output, file=sys.stderr)
    sys.exit(1)

try:
    payload = json.loads(raw_output)
except json.JSONDecodeError as exc:
    print(f"Error: agy plugin validate --json emitted invalid JSON ({exc}):", file=sys.stderr)
    print(raw_output, file=sys.stderr)
    sys.exit(1)

findings = payload.get("findings", [])
if not isinstance(findings, list):
    print("Error: agy plugin validate --json returned non-list findings:", file=sys.stderr)
    print(raw_output, file=sys.stderr)
    sys.exit(1)

blocking = []
ignored_root_agents = 0
for item in findings:
    if not isinstance(item, dict):
        blocking.append(item)
        continue
    severity = str(item.get("severity", "")).lower()
    fpath = str(item.get("file", ""))
    message = str(item.get("message", ""))
    # Per Google Antigravity build-plugins CI guidance, root authoring AGENTS.md is safely ignored at runtime.
    if (
        severity == "warning"
        and fpath == "AGENTS.md"
        and "never loaded: plugins load rules only from rules/" in message
    ):
        ignored_root_agents += 1
        continue
    if severity in ("error", "warning"):
        blocking.append(item)

if blocking:
    print("Error: Native agy plugin validate --json reported blocking errors or warnings:", file=sys.stderr)
    print(json.dumps(blocking, indent=2), file=sys.stderr)
    sys.exit(1)

note = f" (filtered {ignored_root_agents} root authoring AGENTS.md notice)" if ignored_root_agents else ""
print(f"✓ Verified native agy plugin validate --json (0 errors, 0 plugin warnings){note}")
PYEOF
    then
        GATE_EXIT=1
    fi
else
    echo "Note: agy CLI not found on PATH or /home/agyuser/.local/bin/agy; skipping native agy plugin validate check."
fi

if [[ "$SKIP_ROUTING" == "false" ]]; then
    set +e
    python3 "${SCRIPT_DIR}/internal/verify_routing.py" \
        --skills-dir "${VALIDATE_ROOT}/skills" \
        --evals-dir "${VALIDATE_ROOT}/evals/cases"
    ROUTING_EXIT=$?
    set -e
    if [[ "${ROUTING_EXIT}" -ne 0 ]]; then
        GATE_EXIT=1
    fi
fi

CODE_ROOT="${REPO_ROOT}"
if [[ -d "${VALIDATE_ROOT}/scripts/agy_matt" ]]; then
    CODE_ROOT="${VALIDATE_ROOT}"
fi

set +e
python3 "${CODE_ROOT}/scripts/internal/verify_research.py" --self-test
RESEARCH_EXIT=$?
set -e
if [[ "${RESEARCH_EXIT}" -ne 0 ]]; then
    GATE_EXIT=1
fi

if command -v mypy >/dev/null 2>&1 || python3 -m mypy --version >/dev/null 2>&1; then
    MYPY_TARGETS=(
        "scripts/agy_matt/"
        "scripts/internal/verify_research.py"
        "scripts/internal/adaptive_gate.py"
        "scripts/internal/verify_integrity.py"
        "scripts/internal/verify_routing.py"
        "scripts/internal/verify_architecture_workspace.py"
    )
    if [[ -d "${CODE_ROOT}/tests" ]]; then
        for test_file in \
            "${CODE_ROOT}/tests/test_research_swarm.py" \
            "${CODE_ROOT}/tests/test_dual_scope_github.py" \
            "${CODE_ROOT}"/tests/test_agy_matt_*.py; do
            if [[ -f "${test_file}" ]]; then
                MYPY_TARGETS+=("tests/$(basename "${test_file}")")
            fi
        done
    fi
    if ! (cd "${CODE_ROOT}" && python3 -m mypy --strict --explicit-package-bases "${MYPY_TARGETS[@]}" >/dev/null 2>&1); then
        echo "Error: Static typing verification failed under mypy --strict ([TYPE-01])." >&2
        (cd "${CODE_ROOT}" && python3 -m mypy --strict --explicit-package-bases "${MYPY_TARGETS[@]}" >&2) || true
        GATE_EXIT=1
    else
        echo "✓ Verified static typing under mypy --strict for agy_matt, research, swarm & gate modules ([TYPE-01])"
    fi
fi

if [[ "$RUN_TESTS" == "true" ]]; then
    TESTS_ROOT="${REPO_ROOT}"
    if [[ -d "${VALIDATE_ROOT}/tests" ]]; then
        TESTS_ROOT="${VALIDATE_ROOT}"
    fi
    echo ""
    echo "=== Running Automated Regression Test Suites ==="
    echo "1. Python Unit Test Suite:"
    set +e
    if [ ${#UNITTEST_ARGS[@]} -gt 0 ]; then
        (cd "${TESTS_ROOT}" && python3 -m unittest "${UNITTEST_ARGS[@]}")
    else
        python3 -m unittest discover -s "${TESTS_ROOT}/tests" -t "${TESTS_ROOT}" -p "test_*.py"
    fi
    UNITTEST_EXIT=$?
    set -e
    if [[ "${UNITTEST_EXIT}" -ne 0 ]]; then
        GATE_EXIT=1
    fi

    for sh_test in "${TESTS_ROOT}"/tests/test_*.sh; do
        if [[ -x "${sh_test}" ]]; then
            echo ""
            echo "Running Shell Behavioral Suite: $(basename "${sh_test}")"
            set +e
            "${sh_test}"
            SH_EXIT=$?
            set -e
            if [[ "${SH_EXIT}" -ne 0 ]]; then
                GATE_EXIT=1
            fi
        fi
    done

    if [[ "${GATE_EXIT}" -eq 0 ]]; then
        echo ""
        echo "Status: ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED."
    fi
fi

if [[ "${GATE_EXIT}" -ne 0 ]]; then
    echo "Status: FAILED — Integrity gate reported errors." >&2
    exit 1
fi
