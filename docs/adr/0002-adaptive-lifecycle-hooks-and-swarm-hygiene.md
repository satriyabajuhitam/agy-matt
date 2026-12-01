# ADR 0002: Adaptive Lifecycle Hooks and Swarm Hygiene

## Status
Accepted — Calibrated by [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md)

## Context
The `agy-matt` plugin enforces strict verification as proof and autonomous subagent execution. However:
1. `hooks.json` previously hardcoded a single validation command (`scripts/verify-plugin-integrity.sh`), failing or staying silent when `agy-matt` was enabled in target codebases with diverse stacks (TypeScript, Node/pnpm/bun, Rust, Go, Python).
2. Parallel subagent swarms spawned via `/implement-spec` in shared Git worktrees (`Workspace: "share"`) occasionally leave behind orphaned worktree metadata and temporary branches (`worktree-ticket-*` / `subagent-*`), creating repository clutter and directory lock contention.
3. The Antigravity lifecycle hooks contract requires specific JSON stdout behavior (`Stop` expects `{"decision": "continue", "reason": "..."}` or `{}`, while `PostToolUse` expects an empty `{}`), demanding strict adherence to prevent runtime hook evaluation errors.

## Decision
1. **Adaptive Quality Gate (`scripts/adaptive-gate.sh`)**:
   We decouple test runner detection into a dedicated POSIX Bash entrypoint backed by a zero-dependency Python 3 runner (`scripts/internal/adaptive_gate.py`).
   The gate evaluates an unyielding 4-tier cascade:
   - Tier 1: Explicit project verification script (`./scripts/verify-build.sh` or `./scripts/verify-plugin-integrity.sh`).
   - Tier 2: Declarative configuration (`.agents/matt-gate.json`).
   - Tier 3: Toolchain heuristics (`tsconfig.json` -> `tsc --noEmit`, `package.json` -> `pnpm/npm test`, `Cargo.toml` -> `cargo test`, `go.mod` -> `go test ./...`, `pytest.ini`/`pyproject.toml` -> `pytest`).
   - Tier 4: Graceful fallback (`{}`) if no test runner is detected (zero false-positive blocks).
2. **Termination Reason Filtering**:
   The gate inspects `terminationReason` on `stdin` and only issues a `decision: "continue"` block when the agent terminates naturally (`NO_TOOL_CALL`). Any termination initiated by the user (`USER_CANCELED`) or fatal system exceptions (`ERROR`) immediately yields `{}` to avoid trapping the user in infinite loops.
3. **Swarm Hygiene (`scripts/prune-worktrees.sh`)**:
   We provide a deterministic hygiene script that executes `git worktree prune` and deletes merged temporary swarm branches (`worktree-ticket-*`, `subagent-*`). The script runs in `--dry-run` mode by default, requiring `--force` for destructive deletion.
4. **Hook Event Alignment**:
   `PostToolUse` is reserved strictly for formatting/side-effects complying with the empty `{}` JSON contract. Non-blocking compiler diagnostic hints are separated into an optional `PreInvocation` advisory hook.

## Consequences
- **Polyglot Portability**: Any project activating `agy-matt` automatically benefits from mechanical quality gates without manual `hooks.json` editing.
- **Swarm Resilience**: Parallel worktree lifecycles can be swept cleanly post-implementation or during CI sweeps without risking active worktrees.
- **Contract Safety**: 100% compliant with Antigravity protojson hook schemas without syntax errors or unhandled shell pipe failures.
