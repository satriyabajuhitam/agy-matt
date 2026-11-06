#!/usr/bin/env bash
# ==============================================================================
# tests/test_codemod.sh
# Comprehensive integration test suite for scripts/codemod.sh
# Verifies the 4-Tier Polyglot Compiler Auto-Rollback Cascade [CASCADE-02, CASCADE-04]
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CODEMOD_SCRIPT="${REPO_ROOT}/scripts/codemod.sh"

PASSED_COUNT=0
FAILED_COUNT=0

pass() {
    local msg="$1"
    echo "  ✓ PASS: ${msg}"
    PASSED_COUNT=$((PASSED_COUNT + 1))
}

fail() {
    local msg="$1"
    echo "  ✗ FAIL: ${msg}" >&2
    FAILED_COUNT=$((FAILED_COUNT + 1))
}

echo "=== Running Codemod 4-Tier Compiler Cascade Integration Tests ==="

# -----------------------------------------------------------------------------
# Helper: Setup disposable git repository
# -----------------------------------------------------------------------------
setup_test_repo() {
    local test_dir
    test_dir=$(mktemp -d "/tmp/codemod-test-XXXXXX")
    cd "$test_dir"
    git init -q
    git config user.name "Test Agent"
    git config user.email "agent@example.com"
    echo "export const greeting = 'initial';" > sample.ts
    git add sample.ts
    git commit -qm "initial commit"
    echo "$test_dir"
}

# -----------------------------------------------------------------------------
# Test 1: Tier 1 CLI explicit --compiler-check flag overrides all others
# -----------------------------------------------------------------------------
test_tier_1_explicit() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    # Create verify-build.sh to ensure Tier 1 overrides it
    mkdir -p scripts
    cat << 'EOF' > scripts/verify-build.sh
#!/usr/bin/env bash
echo "TIER 2 EXECUTED" >&2
exit 1
EOF
    chmod +x scripts/verify-build.sh

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --compiler-check "echo 'TIER 1 SUCCESS'" --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "TIER 1 SUCCESS" && ! echo "$output" | grep -q "TIER 2 EXECUTED"; then
        pass "Tier 1: Explicit --compiler-check overrides verify-build.sh and manifests"
    else
        fail "Tier 1: Explicit --compiler-check failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 2: Tier 2 Executable ./scripts/verify-build.sh in workspace root
# -----------------------------------------------------------------------------
test_tier_2_verify_build() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    mkdir -p scripts
    cat << 'EOF' > scripts/verify-build.sh
#!/usr/bin/env bash
echo "TIER 2 VERIFY BUILD EXECUTED"
exit 0
EOF
    chmod +x scripts/verify-build.sh

    # Manifest to ensure Tier 2 takes precedence over Tier 3
    touch pyproject.toml

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "TIER 2 VERIFY BUILD EXECUTED"; then
        pass "Tier 2: Executable ./scripts/verify-build.sh executes with priority over Tier 3"
    else
        fail "Tier 2: verify-build.sh execution failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 3: Tier 2 Non-executable ./scripts/verify-build.sh is bypassed
# -----------------------------------------------------------------------------
test_tier_2_non_executable_bypassed() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    mkdir -p scripts
    cat << 'EOF' > scripts/verify-build.sh
#!/usr/bin/env bash
echo "SHOULD NOT RUN" >&2
exit 1
EOF
    chmod 644 scripts/verify-build.sh  # Non-executable

    cat << 'EOF' > Cargo.toml
[package]
name = "dummy"
EOF

    # Mock cargo
    mkdir -p mock_bin
    cat << 'EOF' > mock_bin/cargo
#!/usr/bin/env bash
echo "MOCK CARGO EXECUTED"
exit 0
EOF
    chmod +x mock_bin/cargo

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$(PATH="$repo_dir/mock_bin:$PATH" "$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "MOCK CARGO EXECUTED" && ! echo "$output" | grep -q "SHOULD NOT RUN"; then
        pass "Tier 2: Non-executable ./scripts/verify-build.sh bypassed to Tier 3"
    else
        fail "Tier 2 non-executable bypass failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 4: Tier 3 Python manifest heuristics (mypy precedence)
# -----------------------------------------------------------------------------
test_tier_3_python() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    touch pyproject.toml
    echo "x: int = 1" > app.py

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "python3 -m mypy ."; then
        pass "Tier 3: pyproject.toml resolves to python3 -m mypy ."
    else
        fail "Tier 3 Python manifest failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 5: Tier 3 Rust Cargo.toml heuristic
# -----------------------------------------------------------------------------
test_tier_3_rust() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    cat << 'EOF' > Cargo.toml
[package]
name = "dummy"
EOF

    mkdir -p mock_bin
    cat << 'EOF' > mock_bin/cargo
#!/usr/bin/env bash
echo "CARGO CHECK EXECUTED"
exit 0
EOF
    chmod +x mock_bin/cargo

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$(PATH="$repo_dir/mock_bin:$PATH" "$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "cargo check"; then
        pass "Tier 3: Cargo.toml resolves to cargo check"
    else
        fail "Tier 3 Rust manifest failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 6: Tier 3 Go go.mod heuristic
# -----------------------------------------------------------------------------
test_tier_3_go() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    cat << 'EOF' > go.mod
module example.com/test
go 1.21
EOF

    mkdir -p mock_bin
    cat << 'EOF' > mock_bin/go
#!/usr/bin/env bash
echo "GO VET EXECUTED"
exit 0
EOF
    chmod +x mock_bin/go

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$(PATH="$repo_dir/mock_bin:$PATH" "$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "go vet ./..."; then
        pass "Tier 3: go.mod resolves to go vet ./..."
    else
        fail "Tier 3 Go manifest failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 7: Tier 3 TypeScript package.json heuristic
# -----------------------------------------------------------------------------
test_tier_3_typescript() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    echo '{"name": "dummy"}' > package.json

    mkdir -p mock_bin
    cat << 'EOF' > mock_bin/npx
#!/usr/bin/env bash
echo "NPX TSC EXECUTED"
exit 0
EOF
    chmod +x mock_bin/npx

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$(PATH="$repo_dir/mock_bin:$PATH" "$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "npx tsc --noEmit"; then
        pass "Tier 3: package.json resolves to npx tsc --noEmit"
    else
        fail "Tier 3 TypeScript manifest failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 8: Tier 4 Advisory fallback when no manifest is detected
# -----------------------------------------------------------------------------
test_tier_4_advisory() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -iE "advisory|warning|skipping"; then
        pass "Tier 4: Advisory warning logged and compiler skipped cleanly"
    else
        fail "Tier 4 advisory fallback failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 9: Deterministic auto-rollback and workspace restoration on compiler failure [CASCADE-04]
# -----------------------------------------------------------------------------
test_auto_rollback_on_failure() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "corrupt changes" >> sample.ts
echo "ephemeral file" > untracked.tmp
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local original_sample
    original_sample=$(cat sample.ts)

    set +e
    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --compiler-check "false" 2>&1)
    local exit_code=$?
    set -e

    local restored_sample
    restored_sample=$(cat sample.ts)

    if [[ $exit_code -eq 1 ]] && echo "$output" | grep -q "\[AUTO-ROLLBACK\]" && \
       [[ "$restored_sample" == "$original_sample" ]] && [[ ! -f "untracked.tmp" ]]; then
        pass "CASCADE-04: Compiler failure triggers [AUTO-ROLLBACK], git checkout -- ., git clean -fd, and exits 1"
    else
        fail "CASCADE-04 auto-rollback failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 10: Preserving gitignored files during auto-rollback [EDGE-CASCADE-02]
# -----------------------------------------------------------------------------
test_preserve_gitignored_files() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    echo "*.ignored" > .gitignore
    echo "preserve me" > important.ignored

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "corrupt changes" >> sample.ts
echo "ephemeral file" > unwanted.tmp
EOF
    chmod +x transform.sh
    git add .gitignore transform.sh && git commit -qm "setup"

    set +e
    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --compiler-check "false" 2>&1)
    local exit_code=$?
    set -e

    if [[ $exit_code -eq 1 ]] && [[ -f "important.ignored" ]] && [[ ! -f "unwanted.tmp" ]]; then
        pass "EDGE-CASCADE-02: Auto-rollback preserves gitignored files"
    else
        fail "EDGE-CASCADE-02 preserving gitignored files failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 11: Complex commands with quotes, pipes, and flags in --compiler-check
# -----------------------------------------------------------------------------
test_complex_compiler_check_command() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --compiler-check "echo 'alpha beta' | grep -q 'beta' && test 1 -eq 1" 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "SUCCESS"; then
        pass "Tier 1: Complex --compiler-check with pipes, quotes, and compound operators executes cleanly"
    else
        fail "Tier 1 complex compiler-check failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 12: Rejection of whitespace-only --compiler-check arguments
# -----------------------------------------------------------------------------
test_whitespace_compiler_check_rejected() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    cat << 'EOF' > transform.sh
#!/usr/bin/env bash
echo "modified" >> sample.ts
EOF
    chmod +x transform.sh
    git add . && git commit -qm "setup"

    set +e
    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --compiler-check "   " 2>&1)
    local exit_code=$?
    set -e

    if [[ $exit_code -eq 1 ]] && echo "$output" | grep -q "Error: --compiler-check requires a command string"; then
        pass "Tier 1: Whitespace-only --compiler-check argument rejected with exit code 1"
    else
        fail "Whitespace compiler-check rejection failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# -----------------------------------------------------------------------------
# Test 13: Subdirectory workspace root discovery for Tier 2 verify-build.sh
# -----------------------------------------------------------------------------
test_subdirectory_workspace_root_discovery() {
    local repo_dir
    repo_dir=$(setup_test_repo)
    cd "$repo_dir"

    mkdir -p scripts subdir
    cat << 'EOF' > scripts/verify-build.sh
#!/usr/bin/env bash
echo "ROOT TIER 2 EXECUTED"
exit 0
EOF
    chmod +x scripts/verify-build.sh

    cat << 'EOF' > subdir/transform.sh
#!/usr/bin/env bash
echo "sub modified" >> ../sample.ts
EOF
    chmod +x subdir/transform.sh
    git add . && git commit -qm "setup"

    cd "$repo_dir/subdir"
    local output
    output=$("$CODEMOD_SCRIPT" --script transform.sh --runner bash --verbose 2>&1)
    local exit_code=$?

    if [[ $exit_code -eq 0 ]] && echo "$output" | grep -q "ROOT TIER 2 EXECUTED"; then
        pass "Tier 2: Invocation from subdirectory correctly discovers verify-build.sh in workspace root"
    else
        fail "Subdirectory workspace root discovery failed (exit: $exit_code, output: $output)"
    fi
    rm -rf "$repo_dir"
}

# Run tests
test_tier_1_explicit
test_tier_2_verify_build
test_tier_2_non_executable_bypassed
test_tier_3_python
test_tier_3_rust
test_tier_3_go
test_tier_3_typescript
test_tier_4_advisory
test_auto_rollback_on_failure
test_preserve_gitignored_files
test_complex_compiler_check_command
test_whitespace_compiler_check_rejected
test_subdirectory_workspace_root_discovery

echo ""
echo "=== Test Summary ==="
echo "Passed: ${PASSED_COUNT}"
echo "Failed: ${FAILED_COUNT}"

if [[ ${FAILED_COUNT} -gt 0 ]]; then
    exit 1
fi

echo "All tests passed successfully!"
exit 0
