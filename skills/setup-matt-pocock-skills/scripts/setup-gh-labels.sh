#!/usr/bin/env bash
# ==============================================================================
# setup-gh-labels.sh
# Bootstraps the five canonical triage labels for Matt Pocock's skills on GitHub.
# ==============================================================================
set -euo pipefail

# Ensure gh is installed
if ! command -v gh >/dev/null 2>&1; then
  echo "Error: gh CLI is not installed or not in PATH." >&2
  exit 1
fi

# Ensure gh is authenticated
if ! gh auth status >/dev/null 2>&1; then
  echo "Error: gh CLI is not authenticated. Please run 'gh auth login' first." >&2
  exit 1
fi

echo "==> Checking and creating canonical triage labels..."

declare -A LABELS=(
  ["needs-triage"]="FBCA04:Maintainer needs to evaluate this issue"
  ["needs-info"]="D93F0B:Waiting on reporter for more information"
  ["ready-for-agent"]="0E8A16:Fully specified, ready for an AFK agent"
  ["ready-for-human"]="1D76DB:Requires human implementation"
  ["wontfix"]="FFFFFF:Will not be actioned"
)

# Fetch existing labels
EXISTING_LABELS=$(gh label list --json name --jq '.[].name' 2>/dev/null || echo "")

for LABEL in "${!LABELS[@]}"; do
  CONFIG="${LABELS[$LABEL]}"
  COLOR="${CONFIG%%:*}"
  DESC="${CONFIG#*:}"

  if echo "$EXISTING_LABELS" | grep -qx "$LABEL"; then
    echo "  [skip] Label '$LABEL' already exists."
  else
    echo "  [create] Creating label '$LABEL' ($COLOR)..."
    gh label create "$LABEL" --color "$COLOR" --description "$DESC"
  fi
done

echo "==> Done. All canonical triage labels are active."
