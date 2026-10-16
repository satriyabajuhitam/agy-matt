#!/usr/bin/env bash
# Human-in-the-loop reproduction loop for Antigravity.
# Copy this file to a working test script, customize the steps, and execute it.
# The agent executes the script while the human developer performs manual actions in their browser/terminal.
#
# Usage:
#   bash scripts/hitl-loop.sh
#
# Primitives:
#   step "<instruction>"          → Displays instruction, pauses until Enter is pressed
#   capture VAR "<question>"      → Prompts question, records single-line answer into VAR
#
# Output:
#   Captured responses are printed at the end in parseable KEY=VALUE format.
#   Sensitive credentials should NEVER be captured; use environment variables instead.

set -euo pipefail

step() {
  printf '\n>>> %s\n' "$1"
  read -r -p "    [Enter when completed] " _
}

capture() {
  local var="$1" question="$2" answer
  printf '\n>>> %s\n' "$question"
  read -r -p "    > " answer
  printf -v "$var" '%s' "$answer"
}

# --- EDIT SCENARIO BELOW --------------------------------------------------

step "Ensure the local development server is running (e.g. http://localhost:3000) and authenticate."

step "Navigate to the target route or view where the issue manifests."

capture ERRORED "Perform the user action that triggers the symptom. Did the failure or unexpected behavior occur? (y/n)"

capture SYMPTOM_OBSERVED "Describe the exact symptom observed (or paste redacted error snippet / 'none'):"

# --- EDIT SCENARIO ABOVE --------------------------------------------------

printf '\n--- Captured Diagnosis Evidence ---\n'
printf 'ERRORED=%s\n' "$ERRORED"
printf 'SYMPTOM_OBSERVED=%s\n' "$SYMPTOM_OBSERVED"
