# ADR 0012: Clean Standalone Plugin Distribution as Canonical Default

## Status
Accepted — Supersedes ADR 0010 and ADR 0011 Default Activation Strategy (Symlink Mode).

## Context
ADR 0010 established workspace-scoped plugin activation (`.agents/plugins/agy-matt`), and ADR 0011 hardened its context isolation and bidirectional transitions. However, both ADRs defaulted to creating machine-local symbolic links (`.agents/plugins/agy-matt -> /path/to/agy-matt`) alongside automated `.gitignore` mutation.

In real-world deployment across downstream consumer projects (such as `/srv/agy-workspaces/okara`), this symlink-by-default architecture introduced critical non-canonical behaviors and operational friction:

1. **Machine-Bound Fragility & Broken Clones**:
   - Symbolic links pointing to absolute developer paths (`/srv/agy-workspaces/booster/agy-matt`) break immediately when repositories are cloned on other developer workstations, CI/CD runners, or cloud containers.
2. **Project Workspace Pollution**:
   - Consumer project repositories were forced to carry local exclusion rules in `.gitignore` or manage complex Git submodule state just to access agent engineering capabilities.
3. **Divergence from Official Antigravity Specifications**:
   - According to official Google Antigravity documentation ([`https://antigravity.google/docs/plugins/`](https://antigravity.google/docs/plugins/)), workspace plugins in `.agents/plugins/` are intended to be physical, self-contained bundles committed directly with the project or cleanly staged, rather than external symlinks tied to authoring directories.
4. **Developer Monorepo Leaks**:
   - Copying or symlinking the full repository exposed internal authoring artifacts (`evals/`, `tests/`, `docs/adr/`, `PROJECT_STATE.md`, `.scratch/`, and `.agents/` memory) into consumer projects that only need the deployable runtime asset.

## Decision

We establish four binding architectural standards:

### 1. Clean Standalone Distribution as Default Standard
- The canonical and default deployment mode for `agy-matt` across all target projects is **Clean Standalone Distribution (Physical Directory Copy)**.
- Target project integration installs a self-contained runtime bundle directly into `.agents/plugins/agy-matt/` with zero symlinks and zero automated `.gitignore` modifications.
- Downstream projects can safely commit `.agents/plugins/agy-matt/` into version control, granting all teammates immediate, zero-configuration access to Matt Pocock skills, subagents, and quality gates upon `git clone`.

### 2. Strict Runtime Plugin Bundle Boundary
- A distributed `agy-matt` bundle contains strictly the runtime assets required for Antigravity agent operation:
  - `plugin.json` (Manifest)
  - `hooks.json` (Adaptive quality gate and cache hooks)
  - `skills/` (25 Matt Pocock standalone skills)
  - `agents/` (8 dedicated subagent templates)
  - `rules/` (7 engineering standards rules: `AGENTS.md`, etc.)
  - `scripts/` (Runtime executables: `adaptive-gate.sh`, `internal/adaptive_gate.py`, etc.)
  - `hooks/` (Runtime hook scripts: `research-cache.sh`)
  - `templates/` (Domain templates: `CONSTRAINTS.md`, `DOD.md`, report templates)
  - `README.md` (Plugin overview)
- All development-only artifacts (`.git/`, `evals/`, `tests/`, `docs/`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, `.agents/`, `.scratch/`) are strictly excluded from the bundle.

### 3. Dual-Channel Clean Distribution Engine
- **Local Channel (`scripts/enable-in-project.sh`)**:
  - The default invocation (`./scripts/enable-in-project.sh /path/to/target`) performs an idempotent, non-destructive physical copy of the runtime bundle into `.agents/plugins/agy-matt/`.
  - Machine-local symbolic linking is strictly relegated to an explicit developer flag (`--dev` or `--symlink`), reserved solely for internal plugin authoring and dogfooding.
  - Verification diagnostic (`--verify`) treats a complete, physical directory with `plugin.json` as the primary healthy state.
- **Remote / GitHub Channel (`scripts/package-bundle.sh` & `scripts/install.sh`)**:
  - `scripts/package-bundle.sh` packages the clean runtime bundle into `dist/agy-matt.tar.gz`.
  - `scripts/install.sh` provides a lightweight, zero-dependency one-liner installer:
    ```bash
    curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash
    ```
    extracting the clean runtime bundle directly into `.agents/plugins/agy-matt/` of any target project.

### 4. Deprecation and Supersession Notice
- The symlink-by-default behavior defined in ADR 0010 and ADR 0011 is formally deprecated and superseded.
- Existing consumer projects with symlinks or `.gitignore` entries can be safely upgraded to physical clean bundles by running `enable-in-project.sh` or the remote installer.

## Consequences

- **Complete Portability**: Target projects with `agy-matt` can be pushed, pulled, and branched across any machine without broken symlinks.
- **Zero Pollution**: No unexpected machine-specific entries are injected into consumer `.gitignore` files.
- **Decoupled Lifecycle**: Downstream projects are completely insulated from upstream changes, rebases, or experimental branches in the `agy-matt` development repository until they explicitly choose to update.
- **Fast, Bandwidth-Efficient Updates**: Upgrades can be performed cleanly via local script or GitHub release tarball in $<1$ second without cloning the entire git history or authoring test suite.
