# ADR 0068: Lock-Free Read-Only Git Probing, Subagent-Aware Stall Observability, and WSL Resilience

## Status
Accepted — Extends [ADR 0056](./0056-unified-plugin-cli-multi-wave-observability-and-flow-hygiene.md), [ADR 0064](./0064-per-wave-command-center-sync-and-canonical-progress-card.md), [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md), and [ADR 0067](./0067-brownfield-workflow-resilience-multi-context-preflight-and-cc-ergonomics.md).

## Context
A 3-ticket serial `/implement-spawn --frontier --auto` execution on a WSL/NTFS mount (`/mnt/d/trading-labs`) exposed two tightly coupled reliability bugs in the maintenance-only spawner runtime (`scripts/agy_matt/spawner.py`) alongside two minor workflow ergonomics gaps:

1. **Self-Inflicted 0-Byte `.git/index.lock` Contention (6× Watcher Aborts)**:
   - `_collect_git_activity_mtimes()` in `scripts/agy_matt/spawner.py` executed `git status --porcelain -uall` with `timeout=2.0` on every `2.0s` poll tick—including inside the `except GitLockError:` deferral branch—without `--no-optional-locks` or `GIT_OPTIONAL_LOCKS=0`.
   - By default, `git status` opens a 0-byte `.git/index.lock` (`O_CREAT | O_EXCL`) to refresh the index stat cache before scanning the working tree. On DrvFs/NTFS (`/mnt/d/`), `lstat()` frequently exceeds `2.0s`, causing Python's `subprocess.run()` to send `SIGKILL` before Git's cleanup handler can unlink `.git/index.lock`. The watcher itself manufactured orphaned 0-byte lockfiles with zero active `git` processes, tripping `reconcile_feature()`'s lock guard on the very next tick and aborting 60 seconds later with `[ERR-RECONCILE-FAILED]`.
   - An empirical codebase audit found `21` `git` `subprocess.run` sites (`34` logical invocations) across `scripts/agy_matt/` and `scripts/internal/` with zero usage of `--no-optional-locks` or `GIT_OPTIONAL_LOCKS=0`, including additional `git status` calls in `spec.py` and `adaptive_gate.py`.
2. **False-Positive `[STALL_DETECTED]` During Long Subagent Runs & Slow NTFS Status**:
   - During Ticket `02`, `probe_worker_activity()` reported `700s` inactivity (`threshold: 600s`) even though `ind-fibomusang.ex4` and `test_ind_fibomusang.py` (~9,900 lines) had been updated `< 60s` earlier.
   - Two blind spots compounded: (a) `git status` silently timed out at `2.0s` (and could not see `.gitignore`d compiled `.ex4` artifacts or handle quoted paths without `-z`), and (b) `/implement` delegates heavy work to a child `invoke_subagent` (`spec-implementer` / Stage 2), whose own `transcript.jsonl` updates continuously while the parent worker's `transcript.jsonl` sits silent until `send_message`.
   - Empirical inspection of Antigravity's `transcript.jsonl` confirmed that `invoke_subagent` produces a deterministic `type: "GENERIC"`, `status: "DONE"` JSONL record containing `"Created the following subagent:\n{ \"conversationId\": \"<uuid>\", ... }"`.
3. **Excessive Re-Attach Churn & Sandbox-Unfriendly Python Verification Commands**:
   - The 6× lock aborts and 1× false stall inflated a 3-ticket serial run into 9× `BypassSandbox: true` spawn/watch invocations plus manual `rm -f .git/index.lock` cleanup.
   - Bare `uv run pytest` commands in ticket `**Verification:**` fields failed under standard sandbox mode (`BypassSandbox: false`) because `uv` attempted to write temp/cache files under `~/.local/share/uv/tools/`.

---

## Decision

Strictly within [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md)'s maintenance-only reliability bugfix scope and preserving [ADR 0067](./0067-brownfield-workflow-resilience-multi-context-preflight-and-cc-ergonomics.md)'s zero-auto-delete invariant (`[ERR-GITLOCK-01]`), we adopt four coordinated improvements:

### 1. Lock-Free Read-Only Git Invariant & Lock Contention Forensics (`spawner.py`, `phase.py`, `spec.py`, `state.py`, `cli.py`, `adaptive_gate.py`)
- **Universal Read-Only Lock Suppression**: All read-only Git subprocess invocations (`status`, `log`, `rev-parse`, `symbolic-ref`, `show`, `branch --show-current`, `show-ref`, `for-each-ref`, `diff --cached`) across `scripts/agy_matt/` and `scripts/internal/` MUST pass `--no-optional-locks` and `GIT_OPTIONAL_LOCKS=0` in the child environment, guaranteeing zero optional `.git/index.lock` creation. Write commands (`git clone` in `updater.py`, `checkout`, `add`, `commit` in `spec.py`) remain untouched.
- **Lazy, Throttled, NUL-Delimited Git Activity Probe**:
  - `_collect_git_activity_mtimes()` in `spawner.py` switches to `git --no-optional-locks status --porcelain -z -uall` (eliminating path-quoting bugs) and raises subprocess timeout from `2.0s` to `10.0s` for both `git log` and `git status`.
  - `probe_worker_activity()` exposes an additive `include_git: bool = True` keyword parameter (preserving 100% backward compatibility for direct unit tests). Inside `run_multi_wave_loop()`, expensive `git status` probing is **skipped** whenever: (a) the loop is inside the `except GitLockError:` deferral branch, (b) cheap O(1) probes already report activity `< 15s` old, or (c) `git status` was already polled for that ticket within the last `15s`.
- **Zero-Auto-Delete with Lock Contention Forensics**:
  - Preserve strict zero-auto-delete semantics on `.git/index.lock` across `phase.py` and `spawner.py` (never introducing silent or CLI-flag lock unlinking that could corrupt a concurrent Windows `git.exe` index on WSL mounts).
  - When `run_multi_wave_loop()` exceeds `git_lock_grace_seconds`, enrich the `🛑 [ERR-RECONCILE-FAILED]` diagnostic with non-destructive lock forensics (`size=<N>B`, `age=<M>s`, `local_git_pids=<count|unavailable>`, gracefully degrading on non-Linux hosts or `PermissionError`) and an explicit advisory to confirm no host/IDE Git process is active before removing a suspected stale 0-byte lock.

### 2. Subagent-Aware & Seam-Aware Multi-Layer Activity Probing (`spawner.py`, `cli.py`)
- **Child Subagent Transcript Probing (Depth `<= 2`)**:
  - When probing a worker's `transcript.jsonl`, perform a bounded read to extract child `conversationId` values strictly from JSONL records matching `type == "GENERIC"` whose `content` contains `"Created the following subagent:"` and valid JSON `"conversationId"`.
  - Resolve each child transcript exclusively via `resolve_transcript_path(child_cid, app_data_dir=app_data_dir)` (enforcing the **Path Confinement Invariant**, rejecting traversal/escaping symlinks), traverse up to depth `2` (supporting Level-2 subagents under [ADR 0018](./0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md) with cycle-safe visited tracking), and include the freshest valid mtime as source `"subagent_transcript"`. Degrade silently on missing, unreadable, oversized, or corrupt files.
- **Direct O(1) Seam & Sibling Artifact Probing**:
  - Resolve the active ticket's `**Seam:**` file path under strict workspace confinement (`ws_root`) and stat both the seam file itself and bounded non-recursive direct sibling files in the seam's parent directory (excluding `.git`, `.scratch`, and dotfiles, capped to bound I/O), recording the freshest mtime as source `"seam"`. This detects in-place modifications and gitignored build artifacts (e.g., `.ex4` binaries) in O(1) without spawning `git status`.
- **Preserved Threshold & Heartbeat Contract**:
  - Retain `DEFAULT_STALL_TIMEOUT_SECONDS = 600` (wiring `cli.py` directly to the shared constant instead of duplicating literal `600`) and keep `format_progress_heartbeat()` verbatim (`[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m`) to honor `[EDGE-CCSYNC-01]` and [ADR 0056](./0056-unified-plugin-cli-multi-wave-observability-and-flow-hygiene.md).

### 3. Command Center Wave Sync Posture (`skills/implement-spawn/SKILL.md`)
- Retain **Per-Wave Command Center Sync** (`--single-wave`, [ADR 0064](./0064-per-wave-command-center-sync-and-canonical-progress-card.md)) as the default Command Center (`ANTIGRAVITY_AGENT=1`) invocation so live `update_steps` and Canonical CC Progress Card updates persist per wave (dropping a 3-ticket serial run from 9× to 3× cleanly with zero crashes).
- Document clearly in `skills/implement-spawn/SKILL.md` (strictly keeping body size `<= 20,000` bytes) that operators preferring a single hands-off `BypassSandbox: true` invocation across all serial waves until `DAG_COMPLETE` may explicitly opt into `agy-matt spawn --frontier --auto --feature <slug>` without `--single-wave`.

### 4. Sandbox-Friendly Python Verification Guidance (`skills/to-tickets/SKILL.md` & Ticket Templates)
- Update `[UP-01]` in `skills/to-tickets/SKILL.md` (and ticket templates) to recommend sandbox-native Python verification commands (`python3 -m unittest discover ... -k ...`, `.venv/bin/pytest <file> -k "<tag>"`, or `python3 -m pytest <file> -k "<tag>"`, or `UV_CACHE_DIR=/tmp/uv-cache` when `uv` is unavoidable) so ticket `**Verification:**` commands execute cleanly under `BypassSandbox: false` without failing on `~/.local/share/uv/`.

---

## Considered Options
- **Auto-Deleting 0-Byte `.git/index.lock` When WSL `/proc` Shows Zero `git` PIDs (Rejected)**: Linux `/proc` in WSL is blind to Windows-side `git.exe` (VS Code Windows, Git GUI), creating a real `.git/index` corruption hazard on `/mnt/d/` mounts, while violating `[ERR-GITLOCK-01]`'s non-destructive lock contract ([ADR 0067](./0067-brownfield-workflow-resilience-multi-context-preflight-and-cc-ergonomics.md)). Eliminating optional lock acquisition at the source solves the root cause safely.
- **Opt-In `--clean-stale-lock` CLI Flag (Rejected)**: Adds destructive lock-unlinking surface to a maintenance-only fallback spawner with the same WSL/Windows blind-spot footgun; lock forensics on the rare external lock case are safer and cleaner.
- **Bumping `DEFAULT_STALL_TIMEOUT_SECONDS` to `900s` or `1800s` (Rejected)**: Inflating the default timeout masks genuinely hung workers instead of fixing blind probes. With subagent transcript, direct seam, and lock-free `10s` git probing active, healthy workers refresh activity continuously well under `600s` (while `--stall-timeout` remains overridable for extreme single-command builds).
- **Appending `src=<source>` to `format_progress_heartbeat()` Output (Rejected)**: Breaks `[EDGE-CCSYNC-01]`'s verbatim heartbeat format contract in `test_agy_matt_spawner.py`; `ActivityProbeResult.source` already exposes source attribution programmatically without breaking stdout parsers.

---

## Consequences

### Positive
- Eliminates self-inflicted 0-byte `.git/index.lock` aborts across WSL/NTFS and slow filesystems by preventing optional Git lock acquisition across all read-only calls and throttling `git status` overhead by ~7.5×.
- Eliminates false `[STALL_DETECTED]` alarms during long-running Stage 1/Stage 2 subagents and gitignored binary compilation without weakening 10-minute true-hang detection.
- Cuts serial multi-ticket Command Center orchestration from 9× recovery thrashing down to deterministic 1×-per-wave sync (or opt-in 1× hands-off chaining) with zero manual lockfile deletion.
- Reduces standard-sandbox test failures in Python repositories managed with `uv`.

### Trade-offs & Migration
- Requires an additive Delta Specification against `docs/specs/agy-matt/spec.md` (`/to-spec --delta agy-matt`) followed by unit tests covering lock-free git flags, throttled probing, depth-2 subagent transcript extraction with path confinement, seam/sibling probing, lock forensics degradation, and skill size/contract checks.
- Strictly additive and backward-compatible across all existing public seams (`probe_worker_activity`, `format_progress_heartbeat`, `DEFAULT_STALL_TIMEOUT_SECONDS`, `[ERR-GITLOCK-01]`, `[EDGE-CCSYNC-01]`).
