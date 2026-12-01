# ADR 0052: Global GitHub Install Safety, No-Project Gate Bypass, and Fresh-Clone Integrity

## Status
Superseded by [ADR 0058](./0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md) (global install retired; strictly workspace-scoped `.agents/plugins/agy-matt/`; `.scratch/` link exemption preserved) — Originally extended [ADR 0010](./0010-workspace-scoped-plugin-distribution.md), [ADR 0011](./0011-workspace-plugin-hardening-and-context-isolation.md), and [ADR 0012](./0012-clean-standalone-plugin-distribution.md).

## Context

Public distribution of `agy-matt` via GitHub exposes two critical failure modes when users clone or install the plugin via Antigravity's global plugin directory (`~/.gemini/config/plugins/agy-matt`) rather than strictly via workspace-scoped `.agents/plugins/agy-matt`:

1. **No-Project Stop Hook Self-Targeting Trap**:
   - Antigravity invokes plugin lifecycle hooks (`./scripts/adaptive-gate.sh`) with `PWD` set to the plugin's own installation directory (`~/.gemini/config/plugins/agy-matt`).
   - In sessions started without an active project ("no project", e.g., invoking `/agy-switch` to inspect quotas), the hook `stdin` payload provides an empty or missing `workspacePaths` array.
   - `scripts/internal/adaptive_gate.py::resolve_target_repo()` currently falls back to `git rev-parse --show-toplevel` and `Path.cwd()`. Because a GitHub-cloned global plugin contains `.git/` and `scripts/verify-plugin-integrity.sh`, the Adaptive Quality Gate falsely resolves onto the plugin installation directory itself and executes `./scripts/verify-plugin-integrity.sh` against `~/.gemini/config/plugins/agy-matt`, blocking agent termination at the end of unrelated sessions.

2. **Fresh GitHub Clone Integrity Failure on Gitignored `.scratch/` Links**:
   - Tracked repository documentation (`PROJECT_STATE.md`) contains 420+ historical markdown links referencing `./.scratch/...` artifacts.
   - Because `.scratch/` is excluded in `.gitignore`, fresh `git clone` checkouts (including public user installs and CI checkouts) do not contain `.scratch/`.
   - `scripts/internal/verify_integrity.py` only exempts `.scratch/` targets inside `templates/`, `resources/`, and `*-template.md` files, causing `./scripts/verify-plugin-integrity.sh` to fail with hundreds of `BROKEN_INTERNAL_LINK` errors on any fresh GitHub clone or after local `.scratch/` cleanup.

---

## Decision

We establish three binding architectural standards to make global GitHub installations and fresh repository clones safe by default:

```mermaid
flowchart TD
    StopHook["Antigravity Stop Hook<br/>(hooks.json -> adaptive-gate.sh)"] --> CheckPayload{"Hook stdin has<br/>non-empty workspacePaths?"}
    CheckPayload -->|No / Empty| BypassNoProject["Return {} (No-Project Gate Bypass)"]
    CheckPayload -->|Yes| CheckSelf{"Target resolves to installed<br/>plugin directory without --root?"}
    CheckSelf -->|Yes| BypassSelf["Return {} (Plugin Self-Target Guard)"]
    CheckSelf -->|No| RunCascade["Run Adaptive Quality Gate<br/>(Tier 1-4 on active project)"]
```

### 1. No-Project Gate Bypass & Plugin Self-Target Guard (`adaptive_gate.py`)
- **Empty `workspacePaths` Bypass on Hook Invocations**: When `run_adaptive_gate()` is triggered from a hook `stdin` payload (no explicit `--root` CLI override) and `workspacePaths` is missing or empty (`[]`), the gate MUST immediately disarm and return `{}` instead of falling back to `git rev-parse` or `Path.cwd()`.
- **Plugin Directory Self-Target Guard**: Even when `workspacePaths` is populated or fallback heuristics run without an explicit `--root` argument, if the resolved target directory is an installed plugin directory (e.g., matching `REPO_ROOT` under `*/.gemini/config/plugins/*` or `*/.agents/plugins/*`), the gate MUST disarm (`{}`) rather than gating the plugin installation bundle itself.
- **Explicit CLI & Dev Workspace Preservation**: Explicit `--root <path>` CLI invocations and active development directly inside the `agy-matt` source repository (where `workspacePaths[0]` explicitly equals the source repo root and is not under a plugin install path) continue to execute Tier 1–4 normally.

### 2. Universal Ephemeral Gitignored Link Exemption (`verify_integrity.py`)
- Markdown links targeting ephemeral, gitignored local runtime directories (`.scratch/`, `.worktrees/`, `.agents/`) MUST be universally exempted from `BROKEN_INTERNAL_LINK` failures across all scanned markdown files (including `PROJECT_STATE.md`), regardless of whether `.scratch/` currently exists on disk.
- All links targeting tracked repository assets (`skills/`, `agents/`, `docs/`, `scripts/`, `rules/`, `templates/`, `schemas/`) continue to be strictly validated for existence and anchor accuracy.

### 3. Dual-Scope GitHub Compatibility Policy
- **Workspace-Scoped Recommended for Isolation**: Installing into `.agents/plugins/agy-matt` (via `scripts/install.sh` or `scripts/enable-in-project.sh`) remains the recommended pattern for per-project token and rule isolation.
- **Safe Global GitHub Support**: Global installation via GitHub (`~/.gemini/config/plugins/agy-matt`) is officially supported as a safe, zero-false-positive deployment path: no-project sessions bypass cleanly, and Tier 1–4 quality gates continue to operate normally whenever the user opens a real project workspace (`workspacePaths` non-empty).

---

## Consequences

### Positive
- **Zero False-Positive Blocks in No-Project Sessions**: Utility commands such as `/agy-switch` in no-project Antigravity sessions terminate cleanly without triggering plugin self-verification.
- **100% Fresh-Clone & CI Integrity Pass Rate**: Public users and CI runners cloning `agy-matt` from GitHub pass `./scripts/verify-plugin-integrity.sh` immediately without needing untracked `.scratch/` folders.
- **Consistent Local Maintainer Experience**: Cleaning up old `.scratch/<feature>` folders locally no longer causes `PROJECT_STATE.md` link failures.

### Negative
- **Unchecked Typos in `.scratch/` Links**: Broken relative links specifically targeting `.scratch/`, `.worktrees/`, or `.agents/` inside `PROJECT_STATE.md` will no longer trigger `BROKEN_INTERNAL_LINK` errors in `verify-plugin-integrity.sh`.
- **Global Scope Still Active in Open Projects**: Users who install `agy-matt` globally will still have Tier 1–4 gates run when they open real project workspaces (`workspacePaths` non-empty) unless they disable the plugin or set `AGY_MATT_SKIP_GATE=1`.
