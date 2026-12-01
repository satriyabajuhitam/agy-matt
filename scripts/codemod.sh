#!/usr/bin/env bash
# .agents/plugins/agy-matt/scripts/codemod.sh
# Deterministic Polyglot AST Codemod Runner with 3-Step Auto-Rollback Gate.
# Executes AST transformation scripts across target codebases in <2s,
# protected by clean-tree pre-checks and automatic git rollback on compiler errors.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

SCRIPT_PATH=""
TARGET_GLOB="**/*.{ts,tsx}"
DRY_RUN=false
VERBOSE=false
COMPILER_CMD=""
COMPILER_CHECK_EXPLICIT=false
RUNNER=""

show_usage() {
    cat << 'EOF'
Usage: .agents/plugins/agy-matt/scripts/codemod.sh --script <path> [options]

Deterministic Polyglot AST Codemod Runner with 3-Step Auto-Rollback Gate.

Required Arguments:
  -s, --script <path>         Path to the AST transformer script (.ts, .tsx, .js, .py, .go, .sh, or executable)

Optional Arguments:
  -t, --target <glob>         File glob or path pattern to transform (default: "**/*.{ts,tsx}")
  -d, --dry-run               Execute transform, display git diff --stat, and automatically rollback
  -v, --verbose               Enable detailed diagnostic output
      --compiler-check <cmd>  Command for post-transform verification (overrides 4-tier compiler cascade)
      --runner <cmd>          Custom runner to invoke script (e.g. "python3", "npx tsx", "node", "go run")
  -h, --help                  Show this help message and exit

Auto-Rollback Gate Protocol:
  Step 1: Pre-flight Clean Git Status Check (rejects dirty working tree)
  Step 2: Deterministic AST Execution (<2s transform execution)
  Step 3: Verification & Auto-Rollback Gate (4-tier compiler cascade, git checkout -- . on error or dry-run)
EOF
}

# -----------------------------------------------------------------------------
# Runner Resolution & Runtime Pre-flight Validation
# -----------------------------------------------------------------------------
resolve_runner() {
    local script="${1:-$SCRIPT_PATH}"

    # If explicitly specified via CLI flag or CODEMOD_RUNNER env var, keep it
    if [[ -n "$RUNNER" ]]; then
        return 0
    fi
    if [[ -n "${CODEMOD_RUNNER:-}" ]]; then
        RUNNER="$CODEMOD_RUNNER"
        return 0
    fi

    # Auto-detection based on file extension and executable permissions
    case "$script" in
        *.py)
            if [[ -n "${VIRTUAL_ENV:-}" && -x "${VIRTUAL_ENV}/bin/python3" ]]; then
                RUNNER="${VIRTUAL_ENV}/bin/python3"
            elif [[ -n "${VIRTUAL_ENV:-}" && -x "${VIRTUAL_ENV}/bin/python" ]]; then
                RUNNER="${VIRTUAL_ENV}/bin/python"
            else
                RUNNER="python3"
            fi
            ;;
        *.ts|*.tsx)
            if command -v npx >/dev/null 2>&1; then
                RUNNER="npx tsx"
            elif command -v tsx >/dev/null 2>&1; then
                RUNNER="tsx"
            else
                RUNNER="node"
            fi
            ;;
        *.js)
            RUNNER="node"
            ;;
        *.go)
            RUNNER="go run"
            ;;
        *.sh|*.bash)
            RUNNER="bash"
            ;;
        *)
            if [[ -x "$script" ]]; then
                RUNNER=""
            else
                RUNNER="node"
            fi
            ;;
    esac
}

validate_runtime() {
    local runner="${1:-$RUNNER}"
    local script="${2:-$SCRIPT_PATH}"
    local runner_bin=""

    if [[ -n "$runner" ]]; then
        # Extract base executable of runner (preserve full path when executable itself contains spaces)
        if [[ -x "$runner" ]]; then
            runner_bin="$runner"
        else
            runner_bin="${runner%% *}"
        fi
    elif [[ -x "$script" ]]; then
        if [[ "$script" != */* ]]; then
            runner_bin="./$script"
        else
            runner_bin="$script"
        fi
    else
        echo "Error: Script '$script' is not executable (+x) and no runner could be detected." >&2
        exit 1
    fi

    if ! command -v "$runner_bin" >/dev/null 2>&1; then
        echo "Error: Required runner executable '$runner_bin' not found in PATH for script '$script'." >&2
        exit 1
    fi
}

# -----------------------------------------------------------------------------
# Rollback Protocol
# -----------------------------------------------------------------------------
execute_rollback() {
    local reason="${1:-Compiler verification failed!}"
    echo "[AUTO-ROLLBACK] $reason" >&2
    echo "[AUTO-ROLLBACK] Reverting all file modifications across working tree..." >&2
    git checkout -- . 2>/dev/null || true
    git clean -fd 2>/dev/null || true
    echo "[AUTO-ROLLBACK] Workspace successfully restored to clean state." >&2
}

# -----------------------------------------------------------------------------
# Polyglot Compiler Auto-Rollback Cascade
# -----------------------------------------------------------------------------
resolve_compiler_check() {
    # Tier 1: Explicit CLI flag (--compiler-check)
    if [[ "$COMPILER_CHECK_EXPLICIT" == "true" ]]; then
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 1 - CLI argument): $COMPILER_CMD"
        fi
        return 0
    fi

    local repo_root
    repo_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"

    # Tier 2: Workspace root script (./scripts/verify-build.sh)
    if [[ -x "./scripts/verify-build.sh" ]]; then
        COMPILER_CMD="./scripts/verify-build.sh"
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 2 - ./scripts/verify-build.sh): $COMPILER_CMD"
        fi
        return 0
    elif [[ -x "${repo_root}/scripts/verify-build.sh" ]]; then
        COMPILER_CMD="${repo_root}/scripts/verify-build.sh"
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 2 - ${repo_root}/scripts/verify-build.sh): $COMPILER_CMD"
        fi
        return 0
    fi

    # Tier 3: Manifest heuristics
    # Language match heuristic for polyglot monorepos [EDGE-CASCADE-01]
    case "$SCRIPT_PATH" in
        *.py)
            if [[ -f "pyproject.toml" || -f "mypy.ini" || -f "setup.cfg" || \
                  -f "${repo_root}/pyproject.toml" || -f "${repo_root}/mypy.ini" || -f "${repo_root}/setup.cfg" ]]; then
                if command -v mypy >/dev/null 2>&1 || python3 -m mypy --version >/dev/null 2>&1; then
                    COMPILER_CMD="python3 -m mypy ."
                elif command -v ruff >/dev/null 2>&1; then
                    COMPILER_CMD="ruff check ."
                else
                    COMPILER_CMD="python3 -m mypy ."
                fi
                if [[ "$VERBOSE" == "true" ]]; then
                    echo "[VERBOSE] Resolved compiler check (Tier 3 - Script language match Python): $COMPILER_CMD"
                fi
                return 0
            fi
            ;;
        *.rs)
            if [[ -f "Cargo.toml" || -f "${repo_root}/Cargo.toml" ]]; then
                COMPILER_CMD="cargo check"
                if [[ "$VERBOSE" == "true" ]]; then
                    echo "[VERBOSE] Resolved compiler check (Tier 3 - Script language match Rust): $COMPILER_CMD"
                fi
                return 0
            fi
            ;;
        *.go)
            if [[ -f "go.mod" || -f "${repo_root}/go.mod" ]]; then
                COMPILER_CMD="go vet ./..."
                if [[ "$VERBOSE" == "true" ]]; then
                    echo "[VERBOSE] Resolved compiler check (Tier 3 - Script language match Go): $COMPILER_CMD"
                fi
                return 0
            fi
            ;;
        *.ts|*.tsx|*.js)
            if [[ -f "tsconfig.json" || -f "package.json" || \
                  -f "${repo_root}/tsconfig.json" || -f "${repo_root}/package.json" ]]; then
                COMPILER_CMD="npx tsc --noEmit"
                if [[ "$VERBOSE" == "true" ]]; then
                    echo "[VERBOSE] Resolved compiler check (Tier 3 - Script language match TypeScript/Node): $COMPILER_CMD"
                fi
                return 0
            fi
            ;;
    esac

    # Standard Tier 3 manifest precedence order [CASCADE-02]
    if [[ -f "pyproject.toml" || -f "mypy.ini" || -f "setup.cfg" || \
          -f "${repo_root}/pyproject.toml" || -f "${repo_root}/mypy.ini" || -f "${repo_root}/setup.cfg" ]]; then
        if command -v mypy >/dev/null 2>&1 || python3 -m mypy --version >/dev/null 2>&1; then
            COMPILER_CMD="python3 -m mypy ."
        elif command -v ruff >/dev/null 2>&1; then
            COMPILER_CMD="ruff check ."
        else
            COMPILER_CMD="python3 -m mypy ."
        fi
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 3 - Python manifest): $COMPILER_CMD"
        fi
        return 0
    elif [[ -f "Cargo.toml" || -f "${repo_root}/Cargo.toml" ]]; then
        COMPILER_CMD="cargo check"
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 3 - Rust manifest Cargo.toml): $COMPILER_CMD"
        fi
        return 0
    elif [[ -f "go.mod" || -f "${repo_root}/go.mod" ]]; then
        COMPILER_CMD="go vet ./..."
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 3 - Go manifest go.mod): $COMPILER_CMD"
        fi
        return 0
    elif [[ -f "tsconfig.json" || -f "package.json" || \
            -f "${repo_root}/tsconfig.json" || -f "${repo_root}/package.json" ]]; then
        COMPILER_CMD="npx tsc --noEmit"
        if [[ "$VERBOSE" == "true" ]]; then
            echo "[VERBOSE] Resolved compiler check (Tier 3 - TypeScript/Node manifest): $COMPILER_CMD"
        fi
        return 0
    fi

    # Tier 4: Advisory fallback (no matching manifest detected)
    echo "Warning: No compiler manifest or verification script detected. Skipping compiler verification (Tier 4 advisory fallback)." >&2
    COMPILER_CMD=""
    return 0
}

# Parse CLI options
while [[ $# -gt 0 ]]; do
    case "$1" in
        -s|--script)
            if [[ -z "${2:-}" || -z "${2//[[:space:]]/}" || "$2" == -* ]]; then
                echo "Error: --script requires a file path argument." >&2
                exit 1
            fi
            SCRIPT_PATH="$2"
            shift 2
            ;;
        -t|--target)
            if [[ -z "${2:-}" || -z "${2//[[:space:]]/}" || "$2" == -* ]]; then
                echo "Error: --target requires a glob pattern argument." >&2
                exit 1
            fi
            TARGET_GLOB="$2"
            shift 2
            ;;
        -d|--dry-run)
            DRY_RUN=true
            shift
            ;;
        -v|--verbose)
            VERBOSE=true
            shift
            ;;
        --compiler-check)
            if [[ -z "${2:-}" || -z "${2//[[:space:]]/}" || "$2" == -* ]]; then
                echo "Error: --compiler-check requires a command string." >&2
                exit 1
            fi
            COMPILER_CMD="$2"
            COMPILER_CHECK_EXPLICIT=true
            shift 2
            ;;
        --runner)
            if [[ -z "${2:-}" || -z "${2//[[:space:]]/}" || "$2" == -* ]]; then
                echo "Error: --runner requires a command string." >&2
                exit 1
            fi
            RUNNER="$2"
            shift 2
            ;;
        -h|--help)
            show_usage
            exit 0
            ;;
        *)
            echo "Error: Unknown argument '$1'. Use --help for usage." >&2
            exit 1
            ;;
    esac
done

# Validate script argument
if [[ -z "$SCRIPT_PATH" ]]; then
    echo "Error: Missing required argument --script <path>. Use --help for usage." >&2
    exit 1
fi

if [[ ! -f "$SCRIPT_PATH" ]]; then
    if [[ -f "${PLUGIN_ROOT}/${SCRIPT_PATH}" ]]; then
        SCRIPT_PATH="${PLUGIN_ROOT}/${SCRIPT_PATH}"
    elif [[ -f "${SCRIPT_DIR}/${SCRIPT_PATH}" ]]; then
        SCRIPT_PATH="${SCRIPT_DIR}/${SCRIPT_PATH}"
    else
        echo "Error: Script file not found: '$SCRIPT_PATH'" >&2
        exit 1
    fi
fi

# Ensure inside a git repository
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Must be run inside a Git repository." >&2
    exit 1
fi

# -----------------------------------------------------------------------------
# STEP 1: Pre-flight Clean Git Status Check
# -----------------------------------------------------------------------------
if [[ "$VERBOSE" == "true" ]]; then
    echo "[VERBOSE] Step 1: Performing pre-flight git working tree status check..."
fi

PORCELAIN_STATUS="$(git status --porcelain)"
if [[ -n "$PORCELAIN_STATUS" ]]; then
    echo "Error: Working tree contains uncommitted changes. Stash or commit before running codemod." >&2
    echo "Uncommitted files detected:" >&2
    echo "$PORCELAIN_STATUS" | head -n 10 >&2
    exit 1
fi

if [[ "$VERBOSE" == "true" ]]; then
    echo "[VERBOSE] Working tree is clean. Proceeding to AST execution."
fi

# -----------------------------------------------------------------------------
# STEP 2: Deterministic AST Transform Execution
# -----------------------------------------------------------------------------
# Resolve runner and validate runtime availability before modifying workspace
resolve_runner
validate_runtime

declare -a EXEC_ARGS=()
if [[ -n "$RUNNER" ]]; then
    if [[ -x "$RUNNER" ]]; then
        EXEC_ARGS=("$RUNNER")
    else
        read -r -a EXEC_ARGS <<< "$RUNNER"
    fi
    EXEC_ARGS+=("$SCRIPT_PATH" --target "$TARGET_GLOB")
else
    if [[ "$SCRIPT_PATH" != */* ]]; then
        EXEC_TARGET="./$SCRIPT_PATH"
    else
        EXEC_TARGET="$SCRIPT_PATH"
    fi
    EXEC_ARGS=("$EXEC_TARGET" --target "$TARGET_GLOB")
fi

if [[ "$VERBOSE" == "true" ]]; then
    echo "[VERBOSE] Step 2: Executing AST transformer: ${EXEC_ARGS[*]}"
fi

set +e
"${EXEC_ARGS[@]}"
TRANSFORM_EXIT_CODE=$?
set -e

if [[ $TRANSFORM_EXIT_CODE -ne 0 ]]; then
    echo "Error: Codemod transformer script execution failed with exit code $TRANSFORM_EXIT_CODE." >&2
    execute_rollback "Reverting any uncommitted file changes..."
    exit "$TRANSFORM_EXIT_CODE"
fi

# -----------------------------------------------------------------------------
# STEP 3: Verification & Auto-Rollback Gate
# -----------------------------------------------------------------------------
if [[ "$DRY_RUN" == "true" ]]; then
    echo "[DRY-RUN] Codemod preview changes:"
    git diff --stat
    echo ""
    if [[ "$VERBOSE" == "true" ]]; then
        echo "[VERBOSE] [DRY-RUN] Detailed diff preview:"
        git diff
    fi
    echo "[DRY-RUN] Rolling back changes to preserve clean working tree..."
    git checkout -- .
    git clean -fd
    echo "[DRY-RUN] Working tree clean."
    exit 0
fi

resolve_compiler_check

if [[ -z "$COMPILER_CMD" ]]; then
    echo "[SUCCESS] Codemod applied successfully (compiler verification skipped by Tier 4 advisory fallback)."
    exit 0
fi

if [[ "$VERBOSE" == "true" ]]; then
    echo "[VERBOSE] Step 3: Running compiler verification: $COMPILER_CMD"
fi

set +e
if [[ "$COMPILER_CHECK_EXPLICIT" == "true" ]]; then
    bash -c "$COMPILER_CMD"
elif [[ "$COMPILER_CMD" == */scripts/verify-build.sh ]]; then
    "$COMPILER_CMD"
else
    read -r -a COMPILER_ARGS <<< "$COMPILER_CMD"
    "${COMPILER_ARGS[@]}"
fi
COMPILER_EXIT_CODE=$?
set -e

if [[ $COMPILER_EXIT_CODE -ne 0 ]]; then
    execute_rollback "Compiler verification failed! (Command: '$COMPILER_CMD')"
    exit 1
fi

echo "[SUCCESS] Codemod applied successfully and verified by compiler check with 0 errors."
exit 0
