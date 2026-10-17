#!/usr/bin/env bash
# ==============================================================================
# scripts/prune-worktrees.sh
# Swarm Hygiene & Git Worktree Pruner for agy-matt / Antigravity Swarms
#
# Cleans detached Git worktree registrations ('git worktree prune') and safely
# deletes merged temporary swarm branches ('worktree-ticket-*', 'subagent-*', 'ticket/*')
# using 'git branch -d'.
#
# Defaults to --dry-run mode to prevent accidental deletion. Requires --force
# for destructive branch deletion. Protects unmerged branches unconditionally.
# ==============================================================================

set -euo pipefail

# Default options
DRY_RUN=true
FORCE=false
VERBOSE=false

show_help() {
  cat <<'EOF'
Usage: ./scripts/prune-worktrees.sh [OPTIONS]

Safely cleans detached worktree registrations and prunes merged subagent
swarm branches ('worktree-ticket-*', 'subagent-*', 'ticket/*').

Options:
  --dry-run       Show what would be cleaned without modifying Git state (default).
  --force         Execute worktree pruning and delete merged swarm branches.
  --verbose, -v   Print detailed diagnostics and Git command output.
  --help, -h      Display this help documentation.

Safety Guarantees:
  - Operates in --dry-run mode unless --force is explicitly provided.
  - Never deletes unmerged branches (warns and preserves).
  - Never touches branches outside 'worktree-ticket-*', 'subagent-*', and 'ticket/*'.
  - Never deletes the currently checked-out branch.
EOF
}

# Parse CLI arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      FORCE=false
      shift
      ;;
    --force)
      FORCE=true
      DRY_RUN=false
      shift
      ;;
    --verbose|-v)
      VERBOSE=true
      shift
      ;;
    --help|-h)
      show_help
      exit 0
      ;;
    *)
      echo "Error: Unknown argument '$1'. Run with --help for usage." >&2
      exit 1
      ;;
  esac
done

# Ensure we are inside a Git repository
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Error: Not inside a git repository." >&2
  exit 1
fi

REPO_ROOT="$(git rev-parse --show-toplevel)"
CURRENT_BRANCH="$(git symbolic-ref --short HEAD 2>/dev/null || true)"

log_verbose() {
  if [[ "${VERBOSE}" == true ]]; then
    echo "[VERBOSE] $1"
  fi
}

echo "=== Swarm Hygiene & Worktree Pruner ==="
if [[ "${DRY_RUN}" == true ]]; then
  echo "Mode: DRY-RUN (safe simulation; pass --force to execute changes)"
else
  echo "Mode: FORCE (executing worktree pruning and branch cleanup)"
fi
echo "Repository: ${REPO_ROOT}"
echo "Current Branch: ${CURRENT_BRANCH:-DETACHED_HEAD}"
echo "----------------------------------------"

# ------------------------------------------------------------------------------
# 1. Inspect Detached Worktrees
# ------------------------------------------------------------------------------
log_verbose "Scanning registered worktrees via 'git worktree list --porcelain'..."

DETACHED_WORKTREES=()
while IFS= read -r line; do
  if [[ "$line" =~ ^worktree[[:space:]]+(.*)$ ]]; then
    wt_path="${BASH_REMATCH[1]}"
    if [[ ! -e "${wt_path}" ]]; then
      DETACHED_WORKTREES+=("${wt_path}")
    fi
  fi
done < <(git worktree list --porcelain)

DETACHED_COUNT=${#DETACHED_WORKTREES[@]}

if [[ ${DETACHED_COUNT} -gt 0 ]]; then
  echo "Found ${DETACHED_COUNT} detached worktree registration(s):"
  for wt in "${DETACHED_WORKTREES[@]}"; do
    if [[ "${DRY_RUN}" == true ]]; then
      echo "  [DRY-RUN] Detached worktree directory missing: ${wt} (would prune metadata)"
    else
      echo "  [PRUNING] Detached worktree directory missing: ${wt}"
    fi
  done
else
  echo "No detached worktrees detected."
fi

# ------------------------------------------------------------------------------
# 2. Inspect Swarm Branches ('worktree-ticket-*', 'subagent-*', and 'ticket/*')
# ------------------------------------------------------------------------------
log_verbose "Scanning local branches for swarm patterns ('worktree-ticket-*', 'subagent-*', 'ticket/*')..."

MERGED_SWARM_BRANCHES=()
UNMERGED_SWARM_BRANCHES=()

# Retrieve all local branch names
while IFS= read -r branch; do
  [[ -z "${branch}" ]] && continue

  # Match swarm branch patterns
  case "${branch}" in
    worktree-ticket-*|subagent-*|ticket/*)
      if [[ -n "${CURRENT_BRANCH}" && "${branch}" == "${CURRENT_BRANCH}" ]]; then
        echo "  [INFO] Swarm branch '${branch}' is currently checked out on HEAD (protected, skipping)"
        continue
      fi

      # Check if branch is fully merged into HEAD
      if git merge-base --is-ancestor "${branch}" HEAD 2>/dev/null; then
        MERGED_SWARM_BRANCHES+=("${branch}")
      else
        UNMERGED_SWARM_BRANCHES+=("${branch}")
      fi
      ;;
    *)
      # Ignore regular non-swarm branches
      ;;
  esac
done < <(git for-each-ref --format='%(refname:short)' refs/heads/)

MERGED_COUNT=${#MERGED_SWARM_BRANCHES[@]}
UNMERGED_COUNT=${#UNMERGED_SWARM_BRANCHES[@]}

echo ""
echo "Found ${MERGED_COUNT} merged swarm branch(es) and ${UNMERGED_COUNT} unmerged swarm branch(es):"

# Report unmerged branches (Always protected)
for branch in "${UNMERGED_SWARM_BRANCHES[@]}"; do
  echo "  [WARN] Unmerged swarm branch detected: ${branch} (protected, preserving work in progress)"
done

# Report / Process merged branches
for branch in "${MERGED_SWARM_BRANCHES[@]}"; do
  if [[ "${DRY_RUN}" == true ]]; then
    echo "  [DRY-RUN] Merged swarm branch: ${branch} (would delete via 'git branch -d')"
  fi
done

# ------------------------------------------------------------------------------
# 3. Execution (When --force is active)
# ------------------------------------------------------------------------------
PRUNED_WORKTREES=0
DELETED_BRANCHES=0

if [[ "${FORCE}" == true ]]; then
  echo ""
  echo "Executing cleanup..."

  # Prune dead worktree metadata
  if [[ ${DETACHED_COUNT} -gt 0 ]]; then
    log_verbose "Running 'git worktree prune'..."
    if [[ "${VERBOSE}" == true ]]; then
      git worktree prune -v
    else
      git worktree prune
    fi
    PRUNED_WORKTREES=${DETACHED_COUNT}
    echo "  [PRUNED] Cleaned up ${PRUNED_WORKTREES} detached worktree registration(s)."
  fi

  # Delete merged swarm branches
  for branch in "${MERGED_SWARM_BRANCHES[@]}"; do
    log_verbose "Deleting branch '${branch}' via 'git branch -d'..."
    if git branch -d "${branch}" >/dev/null 2>&1; then
      echo "  [PRUNED] Deleted merged swarm branch: ${branch}"
      DELETED_BRANCHES=$((DELETED_BRANCHES + 1))
    else
      echo "  [ERROR] Failed to safely delete merged branch '${branch}'" >&2
    fi
  done
fi

# ------------------------------------------------------------------------------
# 4. Final Summary
# ------------------------------------------------------------------------------
echo ""
echo "----------------------------------------"
echo "Swarm Worktree Hygiene Summary:"
if [[ "${DRY_RUN}" == true ]]; then
  echo "  Status: DRY-RUN COMPLETED (no git changes made)"
  echo "  Detached worktrees found: ${DETACHED_COUNT}"
  echo "  Merged swarm branches found: ${MERGED_COUNT}"
  echo "  Unmerged swarm branches protected: ${UNMERGED_COUNT}"
  echo ""
  echo "To apply these changes, re-run with: ./scripts/prune-worktrees.sh --force"
else
  echo "  Status: CLEANUP APPLIED"
  echo "  Detached worktree metadata pruned: ${PRUNED_WORKTREES}"
  echo "  Merged swarm branches deleted: ${DELETED_BRANCHES}"
  echo "  Unmerged swarm branches protected: ${UNMERGED_COUNT}"
fi
echo "----------------------------------------"

exit 0
