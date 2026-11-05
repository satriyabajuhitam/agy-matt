#!/usr/bin/env bash
# scripts/codemod.sh
# Deterministic TypeScript AST Codemod Runner with 3-Step Auto-Rollback Gate.
# Executes AST transformation scripts across target codebases in <2s,
# protected by clean-tree pre-checks and automatic git rollback on compiler errors.

set -euo pipefail

SCRIPT_PATH=""
TARGET_GLOB="**/*.{ts,tsx}"
DRY_RUN=false
VERBOSE=false
COMPILER_CMD="npx tsc --noEmit"
RUNNER=""

show_usage() {
    cat << 'EOF'
Usage: ./scripts/codemod.sh --script <path> [options]

Deterministic Polyglot AST Codemod Runner with 3-Step Auto-Rollback Gate.

Required Arguments:
  -s, --script <path>         Path to the AST transformer script (.ts, .tsx, .js, .py, .go, or executable)

Optional Arguments:
  -t, --target <glob>         File glob or path pattern to transform (default: "**/*.{ts,tsx}")
  -d, --dry-run               Execute transform, display git diff --stat, and automatically rollback
  -v, --verbose               Enable detailed diagnostic output
      --compiler-check <cmd>  Command for post-transform verification (default: "npx tsc --noEmit")
      --runner <cmd>          Custom runner to invoke script (e.g. "python3", "npx tsx", "node", "go run")
  -h, --help                  Show this help message and exit

Auto-Rollback Gate Protocol:
  Step 1: Pre-flight Clean Git Status Check (rejects dirty working tree)
  Step 2: Deterministic AST Execution (<2s transform execution)
  Step 3: Verification & Auto-Rollback Gate (git checkout -- . on error or dry-run)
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
        # Extract base executable of runner
        runner_bin="${runner%% *}"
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

# Parse CLI options
while [[ $# -gt 0 ]]; do
    case "$1" in
        -s|--script)
            if [[ -z "${2:-}" || "$2" == -* ]]; then
                echo "Error: --script requires a file path argument." >&2
                exit 1
            fi
            SCRIPT_PATH="$2"
            shift 2
            ;;
        -t|--target)
            if [[ -z "${2:-}" || "$2" == -* ]]; then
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
            if [[ -z "${2:-}" || "$2" == -* ]]; then
                echo "Error: --compiler-check requires a command string." >&2
                exit 1
            fi
            COMPILER_CMD="$2"
            shift 2
            ;;
        --runner)
            if [[ -z "${2:-}" || "$2" == -* ]]; then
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
    echo "Error: Script file not found: '$SCRIPT_PATH'" >&2
    exit 1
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

if [[ -n "$RUNNER" ]]; then
    EXEC_CMD="$RUNNER \"$SCRIPT_PATH\" --target \"$TARGET_GLOB\""
else
    if [[ "$SCRIPT_PATH" != */* ]]; then
        EXEC_TARGET="./$SCRIPT_PATH"
    else
        EXEC_TARGET="$SCRIPT_PATH"
    fi
    EXEC_CMD="\"$EXEC_TARGET\" --target \"$TARGET_GLOB\""
fi

if [[ "$VERBOSE" == "true" ]]; then
    if [[ -n "$RUNNER" ]]; then
        echo "[VERBOSE] Step 2: Executing AST transformer: $RUNNER \"$SCRIPT_PATH\" --target \"$TARGET_GLOB\""
    else
        echo "[VERBOSE] Step 2: Executing AST transformer: \"$SCRIPT_PATH\" --target \"$TARGET_GLOB\""
    fi
fi

set +e
eval "$EXEC_CMD"
TRANSFORM_EXIT_CODE=$?
set -e

if [[ $TRANSFORM_EXIT_CODE -ne 0 ]]; then
    echo "Error: Codemod transformer script execution failed with exit code $TRANSFORM_EXIT_CODE." >&2
    echo "[AUTO-ROLLBACK] Reverting any uncommitted file changes..." >&2
    git checkout -- . 2>/dev/null || true
    git clean -fd 2>/dev/null || true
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

if [[ "$VERBOSE" == "true" ]]; then
    echo "[VERBOSE] Step 3: Running compiler verification: $COMPILER_CMD"
fi

set +e
eval "$COMPILER_CMD"
COMPILER_EXIT_CODE=$?
set -e

if [[ $COMPILER_EXIT_CODE -ne 0 ]]; then
    echo "[AUTO-ROLLBACK] TypeScript compiler verification failed! (Command: '$COMPILER_CMD')" >&2
    echo "[AUTO-ROLLBACK] Reverting all file modifications across working tree..." >&2
    git checkout -- .
    git clean -fd
    echo "[AUTO-ROLLBACK] Workspace successfully restored to clean state." >&2
    exit 1
fi

echo "[SUCCESS] Codemod applied successfully and verified by compiler check with 0 errors."
exit 0
