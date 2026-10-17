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

Deterministic TypeScript AST Codemod Runner with 3-Step Auto-Rollback Gate.

Required Arguments:
  -s, --script <path>         Path to the AST transformer script (.ts, .js, or executable)

Optional Arguments:
  -t, --target <glob>         File glob or path pattern to transform (default: "**/*.{ts,tsx}")
  -d, --dry-run               Execute transform, display git diff --stat, and automatically rollback
  -v, --verbose               Enable detailed diagnostic output
      --compiler-check <cmd>  Command for post-transform verification (default: "npx tsc --noEmit")
      --runner <cmd>          Custom runner to invoke script (e.g. "npx tsx", "node", "tsx")
  -h, --help                  Show this help message and exit

Auto-Rollback Gate Protocol:
  Step 1: Pre-flight Clean Git Status Check (rejects dirty working tree)
  Step 2: Deterministic AST Execution (<2s transform execution)
  Step 3: Verification & Auto-Rollback Gate (git checkout -- . on error or dry-run)
EOF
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
# Determine runner
if [[ -z "$RUNNER" ]]; then
    if [[ -n "${CODEMOD_RUNNER:-}" ]]; then
        RUNNER="$CODEMOD_RUNNER"
    elif [[ "$SCRIPT_PATH" == *.ts || "$SCRIPT_PATH" == *.tsx ]]; then
        if command -v tsx >/dev/null 2>&1; then
            RUNNER="tsx"
        elif command -v npx >/dev/null 2>&1; then
            RUNNER="npx tsx"
        else
            RUNNER="node"
        fi
    else
        RUNNER="node"
    fi
fi

if [[ "$VERBOSE" == "true" ]]; then
    echo "[VERBOSE] Step 2: Executing AST transformer: $RUNNER \"$SCRIPT_PATH\" --target \"$TARGET_GLOB\""
fi

set +e
eval "$RUNNER \"$SCRIPT_PATH\" --target \"$TARGET_GLOB\""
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
