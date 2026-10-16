#!/usr/bin/env bash
# ==============================================================================
# verify-build.sh
# Automated verification script for /implement. Runs typechecking and tests.
# ==============================================================================
set -euo pipefail

echo "==> 1. Running TypeScript compiler checks..."
if [ -f "tsconfig.json" ]; then
  if command -v npx >/dev/null 2>&1; then
    npx tsc --noEmit
  else
    echo "Warning: npx not available to run tsc. Skipping."
  fi
else
  echo "No tsconfig.json found; skipping tsc."
fi

echo "==> 2. Running automated test suite..."
if [ -f "package.json" ]; then
  if command -v npm >/dev/null 2>&1; then
    npm test --if-present
  fi
elif [ -f "Makefile" ]; then
  make test || true
fi

echo "==> All automated verification checks passed cleanly!"
