# ADR 0053: Workspace Boundary Guards for Lifecycle Hooks

## Status
Accepted — Extends [ADR 0010](./0010-workspace-scoped-plugin-distribution.md), [ADR 0011](./0011-workspace-plugin-hardening-and-context-isolation.md), [ADR 0012](./0012-clean-standalone-plugin-distribution.md), and [ADR 0052](./0052-global-github-install-safety-and-fresh-clone-integrity.md).

## Context

When `agy-matt` is installed globally (`~/.gemini/config/plugins/agy-matt/`), Antigravity loads `hooks.json` across all conversation sessions on the developer machine:
- **`matt-quality-gate`** (`Stop` hook): executes `./scripts/adaptive-gate.sh` (timeout 60s).
- **`matt-research-cache`** (`PreToolUse` hook): executes `./hooks/research-cache.sh` (timeout 30s).

In unrelated workspaces (projects not utilizing `agy-matt`), this triggers two critical failure modes:
1. **Missing Script / PWD Error (127: Not Found)**:
   When Antigravity runs hook commands with the current working directory (`PWD`) set to the active user workspace, relative commands like `./scripts/adaptive-gate.sh` or `./hooks/research-cache.sh` do not exist, triggering shell errors (`No such file or directory`) or execution failures.
2. **False-Positive Gate Hijacking & Filesystem Pollution**:
   When Antigravity runs hook commands with `PWD` set to the plugin directory (`~/.gemini/config/plugins/agy-matt/`), `./scripts/adaptive-gate.sh` succeeds in finding `adaptive_gate.py`. However, `adaptive_gate.py` resolves `workspacePaths[0]` to the unrelated host project. If that unrelated project contains tests or typecheck configurations with errors, `adaptive_gate.py` executes verification suites against the unrelated project and issues a blocking `decision: "block"`, trapping the agent in a foreign project. Furthermore, `hooks/research-cache.sh` creates `${BASE_DIR}/.scratch/cache` via `mkdir -p`, polluting foreign repositories with unwanted `.scratch/` artifacts.

---

## Decision

We establish a **Defense-in-Depth Workspace Boundary Guard** across `hooks.json`, `adaptive_gate.py`, and `research-cache.sh`:

```mermaid
flowchart TD
    HookEvent["Antigravity Lifecycle Event<br/>(Stop or PreToolUse)"] --> ShellGuard{"hooks.json Shell Pre-Check:<br/>Does target script exist in PWD?"}
    ShellGuard -->|No (Foreign Workspace PWD)| ShellExit["exit 0 (Instant No-Op <5ms)"]
    ShellGuard -->|Yes| ExecScript["Execute Hook Script<br/>(adaptive-gate.sh or research-cache.sh)"]
    ExecScript --> HeuristicCheck{"Workspace Qualification Heuristic:<br/>Is target workspace an agy-matt project?"}
    HeuristicCheck -->|No| DisarmExit["Disarm immediately (return {} / exit 0)<br/>Zero foreign project gating or pollution"]
    HeuristicCheck -->|Yes| RunGate["Run Tier 1-4 Adaptive Quality Gate<br/>or HTTP 304 Web Cache"]
```

### 1. Shell Pre-Check Wrapper in `hooks.json`
To protect against environments where Antigravity executes hook commands with `PWD` set to the user workspace:
- Wrap `matt-quality-gate` command with a POSIX shell test:
  ```bash
  bash -c '[ -f "./scripts/adaptive-gate.sh" ] && exec ./scripts/adaptive-gate.sh || exit 0'
  ```
- Wrap `matt-research-cache` command with a POSIX shell test:
  ```bash
  bash -c '[ -f "./hooks/research-cache.sh" ] && exec ./hooks/research-cache.sh || exit 0'
  ```
If the relative script does not exist in the active `PWD`, the hook exits 0 immediately without spawning Python or failing with exit code 127.

### 2. Workspace Qualification Heuristic in `adaptive_gate.py`
In `scripts/internal/adaptive_gate.py`, when resolving the target repository from `workspacePaths[0]`:
A target workspace is qualified to run the Adaptive Quality Gate if and only if it satisfies at least one of **3 canonical markers**:
1. **Source Repository**: The target workspace is the `agy-matt` authoring repository itself (contains `scripts/adaptive-gate.sh` and `plugin.json` declaring `agy-matt`).
2. **Workspace-Scoped Plugin Installation**: The target workspace contains `.agents/plugins/agy-matt/` (canonical distribution per ADR 0010/0012).
3. **Declarative Quality Configuration**: The target workspace contains `CONSTRAINTS.md` or `.agents/matt-gate.json` (declarative quality thresholds per ADR 0002/0009).

If the resolved workspace does not meet any of these criteria, `resolve_target_repo()` returns `None` immediately, causing `run_adaptive_gate()` to output `{}` and exit 0 without executing any project commands.

### 3. Non-Polluting Cache Isolation in `hooks/research-cache.sh`
In `hooks/research-cache.sh`:
- Before invoking `mkdir -p "${CACHE_DIR}"` or creating any filesystem directories, inspect whether the target repository is an `agy-matt` project (matching the 3 canonical markers or possessing an existing `.scratch/` directory).
- If the target workspace is an unrelated foreign project, exit 0 immediately. The web research tool (`read_url_content`) proceeds normally without caching and without polluting the workspace with `.scratch/` directories.

---

## Consequences

### Positive
- **Zero Foreign Project Interference**: Global installations of `agy-matt` will never hijack, test, or block agent sessions in unrelated codebases.
- **Zero Execution Latency on Unrelated Workspaces**: When `hooks.json` runs in a foreign PWD, the shell guard terminates in $<5$ms with exit code 0.
- **Clean Filesystem Discipline**: No extraneous `.scratch/cache` directories are created in non-`agy-matt` projects during web research.
- **Full Backward Compatibility**: All `agy-matt` developer workflows, local authoring, and consumer projects declaring `.agents/plugins/agy-matt` continue to operate with 100% fidelity.

### Negative
- **Global Quality Gating Disabled by Default on Non-Configured Repos**: Users who install `agy-matt` globally cannot enforce quality gates on arbitrary projects without explicitly running `./scripts/enable-in-project.sh <project>` or adding `CONSTRAINTS.md` to that project.
