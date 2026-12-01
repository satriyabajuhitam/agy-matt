# ADR 0011: Workspace Plugin Hardening, Context Isolation, and Activation Lifecycle

## Status
Superseded by [ADR 0012](./0012-clean-standalone-plugin-distribution.md) and [ADR 0058](./0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md)

## Context
Following the implementation of ADR 0010 (Workspace-Scoped Plugin Distribution) and its empirical verification in PR #10, an architectural review and grilling session (`/grill-with-docs`) stress-tested the operational boundaries of `agy-matt` across real-world downstream consumer workspaces (`agy-memory`, `agy-switcher`, `agy-telemote`).

Four critical failure modes and operational gaps were identified:

1. **Cross-Workspace Lifecycle Hook Context Leakage**:
   - According to official Google Antigravity specifications, lifecycle hook commands execute with their working directory (`PWD`) set to the directory containing `hooks.json` (`.agents/plugins/agy-matt`).
   - `scripts/adaptive-gate.sh` previously relied on `git rev-parse --show-toplevel 2>/dev/null || echo "${PWD}"`.
   - In target workspaces where `agy-matt` is mounted as a Git submodule or symbolic link, `git rev-parse` resolves to the `agy-matt` plugin repository itself, **not the host project being developed**. Consequently, the Adaptive Quality Gate inspected `agy-matt` rather than the host repository's build/test suites.
   - Antigravity officially injects `"workspacePaths": ["/path/to/host/project"]` into the hook `stdin` JSON payload.

2. **`.gitignore` vs. Submodule Mutual Exclusivity Conflict**:
   - In default Local / Booster Mode, `scripts/enable-in-project.sh` appends `.agents/plugins/agy-matt` to the target project's `.gitignore` to prevent committing machine-local paths.
   - If a project subsequently transitions to Team Mode (`--submodule`), `git submodule add` aborts with a fatal error because the destination directory is ignored by Git.
   - Conversely, switching from submodule to symlink without de-indexing leaves orphaned `.gitmodules` entries.

3. **Target Workspace Declarative Overrides & Emergency Bypass**:
   - Downstream projects occasionally require temporary gate bypasses during exploratory spikes or non-standard build pipelines.
   - Modifying files inside `.agents/plugins/agy-matt/` is prohibited as it causes upstream Git drift or breaks symbolic link immutability.

4. **Fresh-Clone Silent Failure on Team Repositories**:
   - When a team adopts `--submodule`, developers performing standard `git clone` (without `--recurse-submodules`) receive an empty `.agents/plugins/agy-matt` directory lacking `plugin.json`.
   - Antigravity silently ignores empty directories, resulting in a confusing user experience where `agy-matt` skills and rules are unexpectedly absent without error feedback.

---

## Decision

We establish four binding architectural enhancements to harden workspace plugin distribution:

### 1. Authoritative Host Workspace Target Ingestion
- `scripts/internal/adaptive_gate.py` must parse `workspacePaths[0]` from the Antigravity hook `stdin` payload as the primary, authoritative target workspace path.
- Explicit CLI argument `--root <path>` is preserved strictly for manual terminal invocations.
- If `--root` is not supplied or defaults to PWD, and `workspacePaths` is present in `stdin`, the first entry in `workspacePaths` takes absolute precedence.
- This guarantees that the Adaptive Quality Gate executes against the project the developer is actively editing, preserving multi-tenant workspace isolation.

### 2. Bi-Directional Transition Cleanliness in `enable-in-project.sh`
- **Symlink $\rightarrow$ Submodule Transition**:
  - When `--submodule` is invoked, `scripts/enable-in-project.sh` inspects `.gitignore` and automatically prunes any existing `.agents/plugins/agy-matt` entries prior to executing `git submodule add`.
- **Submodule $\rightarrow$ Symlink Transition**:
  - When symlink mode is invoked and `.agents/plugins/agy-matt` is currently tracked as a Git submodule, the script cleanly de-indexes it (`git submodule deinit -f`, removes the path from Git index and `.gitmodules`) before generating the symbolic link and adding the ignore entry to `.gitignore`.

### 3. Declarative Overrides & Emergency Gate Bypass
- The Adaptive Quality Gate engine checks for the `AGY_MATT_SKIP_GATE=1` (or `true`) environment variable. When present, the gate immediately returns `{}` (bypass) without running verification runners.
- Repositories configure permanent thresholds and expiring exceptions via `CONSTRAINTS.md` at their root, or toggle plugin activation via Antigravity's native `config.json` (`plugins.agy-matt.enabled: false`).

### 4. Submodule Verification & Self-Healing Diagnostics
- `scripts/enable-in-project.sh` introduces a `--verify [TARGET_DIR]` diagnostic command:
  - Validates that `.agents/plugins/agy-matt` exists.
  - Detects empty or uninitialized Git submodules.
  - When uninitialized, outputs an actionable remediation command:
    ```bash
    git submodule update --init --recursive .agents/plugins/agy-matt
    ```
  - Returns exit code 0 for healthy installations and exit code 1 for broken/uninitialized states.
- `skills/setup-matt-pocock-skills/SKILL.md` documents this diagnostic check as part of repository onboarding verification.

---

## Consequences

- **Airtight Workspace Isolation**: Quality gates and lifecycle hooks strictly inspect and test the host project, never leaking into the plugin's own directory structure.
- **Frictionless Team Collaboration**: Developers can switch freely between local machine symlinks and committed Git submodules without `.gitignore` conflicts or git state corruption.
- **Zero Silent Failures**: New team members cloning repositories receive immediate, automated diagnostic feedback if submodules require initialization.
- **Empirical Test Coverage**: Behavioral test suites (`tests/test_enable_in_project.sh` and `tests/test_adaptive_gate.py`) must verify all four behaviors under isolated temporary environments.
