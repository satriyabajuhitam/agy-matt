# ADR 0058: Strict Workspace-Scoped GitHub Distribution, Isolated Physical Self-Hosting, and Atomic Self-Update

## Status
Accepted — Supersedes dual-scope global support in [ADR 0052](./0052-global-github-install-safety-and-fresh-clone-integrity.md) and global CLI symlink exposure in [ADR 0056](./0056-unified-plugin-cli-multi-wave-observability-and-flow-hygiene.md); extends [ADR 0010](./0010-workspace-scoped-plugin-distribution.md) and [ADR 0012](./0012-clean-standalone-plugin-distribution.md).

## Context

Prior iterations introduced global installation convenience (`~/.gemini/config/plugins/agy-matt` and `~/.local/bin/agy-matt` symlink) alongside a self-hosting symlink (`.agents/plugins/agy-matt -> ../..`) inside the `agy-matt` authoring repository. In practice, this architecture created four structural hazards:

1. **Global Context & Version Leakage**: Installing `agy-matt` globally injects rules, skills, and hooks across unrelated repositories, risks version skew between `~/.local/bin/agy-matt` and workspace bundles, and contradicts Antigravity workspace isolation.
2. **Self-Bricking Risk During Self-Hosting**: Symlinking `.agents/plugins/agy-matt -> ../..` inside `agy-matt` couples live runtime execution directly to uncommitted feature-branch edits in `skills/`, `rules/`, and `scripts/`, risking broken Stop hooks or workflow regressions mid-implementation.
3. **Dual-Context Bloat in Root `AGENTS.md`**: Antigravity loads both root `AGENTS.md` (~10.8 KB containing a full, partially stale catalog of 25 skills, 8 subagents, and 7 rules) and `.agents/plugins/agy-matt/rules/AGENTS.md` (~18 KB expanded) on every turn in this repository.
4. **Lack of Built-In Per-Project Self-Update**: Consumer workspaces had to re-run external `curl ... | bash` one-liners or rely on external maintainer batch scans rather than invoking a built-in update command directly from their installed plugin bundle.

## Decision

1. **Prohibit Global Installation & Global CLI Symlinks (`--global` Hard Rejection)**:
   - Remove global installation support from `install.sh`, `scripts/install.sh`, `uninstall.sh`, `README.md`, and root `AGENTS.md` (Operational Invariant #6).
   - Hard-reject `--global` (`-g`) with a non-zero exit code and actionable workspace-scoped remediation across all installer entrypoints.
   - Change default scope of root `install.sh` and `uninstall.sh` from `--global` to workspace-scoped (`.agents/plugins/agy-matt/`), retaining all 4 distribution channels for `ManifestValidator` 11-asset parity.
   - Provide an explicit `--purge-global` cleanup path in `uninstall.sh` strictly to remove legacy `~/.gemini/config/plugins/agy-matt` and `~/.local/bin/agy-matt` artifacts.
   - Completely retire `~/.local/bin/agy-matt`; standardize all CLI invocations strictly on workspace-scoped `.agents/plugins/agy-matt/scripts/agy-matt <subcommand>`.

2. **Built-In Per-Project Self-Update (`agy-matt update`) & GitHub Bootstrap**:
   - Retain the zero-dependency one-liner (`curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash`) for initial project bootstrap.
   - Add an atomic self-update subcommand (`.agents/plugins/agy-matt/scripts/agy-matt update`, implemented in `scripts/agy_matt/updater.py`) preserving the exact 11 canonical runtime assets (no 12th metadata asset). It mirrors `scripts/install.sh`'s GitHub download cascade (release tarball -> branch archive -> authenticated `gh api` -> `git clone --depth 1` with bounded timeouts), supports `--branch`, `--repo`, `--release-url`, `--branch-url`, and `--dry-run`, validates `plugin.json`, all 11 assets, bytecode stripping, and `+x` bits in staging, and performs an atomic sibling swap (`.agents/plugins/.agy-matt.bak.<pid>`) with automatic rollback on failure. Legacy `.agents/plugins/agy-matt` symlinks are automatically migrated to physical bundles; Git submodules are rejected fail-safe with guidance to run `git submodule update --remote`.
   - Retain `--update-projects <workspace-root>` on `scripts/install.sh` (strictly without `--global`) as an optional maintainer batch sync utility pulling from GitHub.

3. **Isolated Physical Self-Hosting, Symlink Retirement, & Strict `--verify`**:
   - Eliminate `.agents/plugins/agy-matt -> ../..` self-hosting symlinks and hard-reject `--dev` / `--symlink` (`-s`) activation modes (exit 1) in `scripts/enable-in-project.sh` and root `install.sh`.
   - In the `agy-matt` authoring repository itself (`RESOLVED_SOURCE == RESOLVED_DIR`), `scripts/enable-in-project.sh` delegates by default to `scripts/install.sh .` to install a gitignored standalone physical bundle fetched from GitHub (`origin/main`), keeping `git status` clean and completely decoupling active session runtime from feature-branch edits; an explicit `--from-local` opt-in supports testing uncommitted local bundles when needed.
   - Tighten `scripts/enable-in-project.sh --verify` to fail (exit 1) with migration remediation whenever `.agents/plugins/agy-matt` is a legacy symlink rather than a standalone physical directory.
   - Retain `--copy` (default) and `--submodule` in `scripts/enable-in-project.sh`.

4. **Authoring-Only Root `AGENTS.md` Deduplication & Mechanical Parity Guards**:
   - Trim root `AGENTS.md` to lightweight authoring-repo invariants only (~2–3 KB: language policy, pure plugin layout, `PROJECT_STATE.md` / `ARCHITECTURE.md` startup protocol, GitHub-first workspace-scoped release invariant, and `docs/agents/*` pointers), removing duplicated skill/agent/rule catalogs already maintained in `PROJECT_STATE.md`, `ARCHITECTURE.md`, and `plugin.json`, and audit all skill runbooks, rules, and docs to purge `~/.local/bin/agy-matt` and `--global` references.
   - Extend `ManifestValidator` (`scripts/internal/verify_integrity.py`) to maintain 11-asset parity across all 4 installer channels (`install.sh`, `scripts/install.sh`, `scripts/enable-in-project.sh`, `scripts/package-bundle.sh`), verify `scripts/agy_matt/updater.py` and the `update` subcommand, and mechanically fail on any regression re-introducing default `--global` scope or `ln -sfn ../..` self-hosting symlinks.

5. **Safe Self-Bootstrapping Migration (Two-Step Safe Cutover) & Defense-in-Depth Guard Retention**:
   - Execute migration via strict Expand-Contract:
     - *Pre-Implementation Cutover Step 1 (before Ticket 01)*: Replace `.agents/plugins/agy-matt -> ../..` in the authoring repo with an isolated physical snapshot fetched from GitHub `origin/main` so `/to-spec`, `/to-tickets`, `/implement`, `/code-review`, `/pr`, and the Stop hook remain uninterrupted throughout feature development.
     - *Expand then Contract*: Implement `agy-matt update` first, then contract `--global` and symlink logic in atomic slices updating scripts, `ManifestValidator`, and tests in lockstep per commit so `./scripts/verify-plugin-integrity.sh --run-tests` passes at every commit.
     - *Post-PR Merge Cutover Step 2*: After merging to `origin/main`, run `.agents/plugins/agy-matt/scripts/agy-matt update` in `agy-matt` and all consumer workspaces, then execute `./uninstall.sh --purge-global` to permanently remove `~/.gemini/config/plugins/agy-matt` and `~/.local/bin/agy-matt`.
   - Retain defense-in-depth runtime guards in `scripts/internal/adaptive_gate.py` (`No-Project Gate Bypass`, `Plugin Self-Target Guard`) and `skills/retro/SKILL.md` (`Consumer Plugin Boundary Guard`) to protect users who manually place copies under `~/.gemini/config/plugins/`.

## Considered Options

- **Workspace-Aware Global PATH Shim (`~/.local/bin/agy-matt`) (Rejected)**: Preserves short `agy-matt` typing on PATH, but leaves a global machine artifact outside workspaces and introduces an extra shim layer to install, maintain, and troubleshoot.
- **Committed Project Updater Wrapper Scripts (Rejected)**: Copies shell wrappers into consumer repo roots that inevitably drift across projects.
- **Git Submodule as Primary Update Mechanism (Rejected)**: Pulls authoring-only directories (`tests/`, `evals/`, `docs/`) violating ADR 0012 Clean Standalone Distribution and adds submodule checkout friction.
- **Deleting Root `install.sh` & `uninstall.sh` Completely (Rejected)**: Breaks 4-channel parity contracts and drops explicit migration guidance for users invoking legacy `./install.sh --global`.

## Consequences

### Positive
- 100% workspace-scoped isolation with zero global machine footprint and zero cross-project CLI version skew.
- Eliminates self-bricking during feature development in `agy-matt` itself while keeping `.agents/` gitignored.
- Cuts ~8 KB of duplicated root `AGENTS.md` context from every turn in the `agy-matt` authoring repository.
- Every consumer workspace (and `agy-matt` itself) can self-update cleanly from GitHub via one built-in command without copy-paste or wrapper drift.

### Negative
- Invoking CLI subcommands requires the explicit workspace-relative path `.agents/plugins/agy-matt/scripts/agy-matt <subcommand>` rather than bare `agy-matt` on global PATH.
- Authoring changes to `skills/`, `rules/`, or `scripts/` are not live inside the authoring session until pushed/merged to GitHub and pulled via `agy-matt update` (or explicitly tested via local copy/unit tests).
