# ADR 0061: Spec Drift Hygiene, Spawner Production Parity, Defensive Signal Hardening, and Sandbox-Native Test Transport

## Status
Accepted — Extends [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) and [ADR 0060](./0060-egm-adversarial-hardening-spec-drift-and-lite-mode.md); supersedes detached OS watcher daemon behavior in [ADR 0051](./0051-hybrid-watcher-strict-reconciliation-and-unified-spawner.md) Section 3.

## Context

Post-release operational dogfooding following Track 67 ([PR #65](https://github.com/satriyabajuhitam/agy-matt/pull/65)) surfaced four concrete reliability, hygiene, and verification gaps across `agy-matt`:

1. **Living Spec Historical Drift & Illustrative False Positives**:
   - Executing `./scripts/agy-matt spec drift agy-matt --json` exited `2` (`DRIFT_DETECTED`, `50` `missing_path` findings) against `docs/specs/agy-matt/spec.md`: `28` genuinely stale Track 47–64 requirement descriptions referencing Track 66-retired shims/rules, `18` deleted-file paths enumerated in one *Clean-Cut deletion* sentence (`spec.md#L1059`), and `4` illustrative prose examples (`docs/.scratch/missing.md`, `src/app.ts`, `docs/domain-model.md`, `scripts/mod.py`).
2. **Silent No-Op Claim & Ignored `--auto` Flag in `agy-matt spawn`**:
   - In `scripts/agy_matt/spawner.py#L1896-L1899`, the production `else:` branch computed `should_spawn = not is_live_host_agentapi`, evaluating to `False` whenever `AGENTAPI_PATH` and `AGENTAPI_BIN` were unset. Consequently, `agy-matt spawn` mutated ticket frontmatter to `Status: in-progress`, skipped calling `agentapi`, and exited `0`—leaving orphaned `in-progress` tickets.
   - `args.auto` was parsed in `build_spawn_parser()` (`spawner.py#L1675`) but ignored in `spawn_main()` (`spawner.py#L1926`), so `--frontier --auto` exited immediately without entering `run_multi_wave_loop()`.
3. **Security Audit Low-Severity Hardening Advisories (`SEC-01` & `SEC-02`)**:
   - `SpecDriftChecker` (`scripts/agy_matt/spec.py#L1751-L1788`, `#L1963-L1968`, `#L2003-L2007`) read spec and seam source files without pre-read size ceilings and appended `rel_posix` to `checked_specs` before `read_bytes().decode("utf-8")` succeeded.
   - `format_phase_signal()` (`scripts/agy_matt/phase.py#L435-L510`) did not collapse embedded `\r`/`\n` in free-text fields (`summary`, `findings`, `axis_standards`, `axis_spec`), allowing multi-line strings to introduce synthetic key-value lines into `*_RESULT` payloads.
4. **Loopback Socket Failures in Standard Sandbox Verification**:
   - `./scripts/verify-plugin-integrity.sh --run-tests` failed in Standard Sandbox (`BypassSandbox: false`) on `tests/test_agy_matt_updater.py` and `tests/test_enable_in_project.sh` (Tests 9 & 26) because loopback `127.0.0.1` HTTP server sockets are blocked by the sandbox, while production `updater.py` and `install.sh` intentionally reject `file://` URLs as a security control.

## Decision

We resolve all four areas in a single coordinated `--delta agy-matt` hardening track:

1. **Additive Living Spec Reconciliation & Deterministic Drift Exemptions**:
   - Reconcile all `46` retired Track 66 path references in `docs/specs/agy-matt/spec.md` via `## MODIFIED Requirements` in `--delta agy-matt`—updating legacy requirement descriptions to active seams (`scripts/agy-matt`, `scripts/agy_matt/*.py`, `rules/AGENTS.md`) and summarizing the *Clean-Cut deletion* clause by category/ADR 0059 while relying on `SpecReconciler` to preserve 100% of baseline `#### Scenario:` entries (**Anti-Scenario-Loss**).
   - Extend `SpecDriftChecker` (`scripts/agy_matt/spec.py`) with two deterministic, zero-NLP-heuristic rules:
     1. **Nested Ephemeral Path Exemption**: Ignore candidate paths containing ephemeral directory segments (`.scratch`, `.worktrees`, `.agents`) anywhere in their path components (e.g., `docs/.scratch/missing.md`), matching `verify_integrity.py`'s Universal Ephemeral Gitignored Link Exemption.
     2. **Explicit Drift-Ignore Directive (`<!-- drift-ignore -->`)**: Detect `<!-- drift-ignore -->` on non-fenced lines prior to HTML comment masking to exempt strictly `missing_path` and `missing_symbol` checks on that line, while NEVER suppressing `lingering_assumption_tag` detection.
   - Annotate or templatize the remaining illustrative prose examples in `docs/specs/agy-matt/spec.md` so `./scripts/agy-matt spec drift agy-matt --json` exits `0` (`CLEAN`).

2. **Strict Production Spawn Matrix & Unified In-Process `--auto` Watch**:
   - Fix `spawn_main()` (`scripts/agy_matt/spawner.py`) with an explicit 3-mode execution matrix:
     - **Production Default** (`AGY_SPAWN_TABS` unset and `AGY_TEST_MODE != 1`): `should_spawn = True`, auto-resolving `AGENTAPI_PATH` -> `AGENTAPI_BIN` -> `shutil.which("agentapi")` -> `"agentapi"`. Any missing binary or spawn failure MUST trigger atomic `_rollback_claims()`, emit the 4-backtick manual `/implement ...` fallback block, and exit `1`.
     - **Claim-Only Test Mode** (`AGY_SPAWN_TABS=0`): Preserves existing CLI test contracts that exercise claim/reconcile/unclaim state transitions without launching tabs.
     - **Pure Dry-Run Test Mode** (`AGY_TEST_MODE=1` with `AGY_SPAWN_TABS` unset and no custom executable/`AGENTAPI_PATH`/`AGENTAPI_BIN`): Skips both disk claim mutations and tab spawning for BOTH `--frontier` and explicit ticket ID targets.
   - Route `--auto` uniformly into in-process `run_multi_wave_loop()` (equivalent to `--native-watch`, honoring `--single-wave`) across both Antigravity Command Center (`ANTIGRAVITY_AGENT=1`) and standalone terminals, updating `skills/implement-spawn/SKILL.md` to retire legacy detached OS daemon / `AGY_DETACH_WATCHER=1` prose (superseding ADR 0051 Section 3 under ADR 0059 Native-First Alignment).

3. **Defensive Hardening (`SEC-01` & `SEC-02`)**:
   - **Bounded Drift Inspection (`SEC-01`)**: Enforce explicit pre-read byte ceilings in `SpecDriftChecker`—`2 MiB` (`2_097_152` bytes) for Living Spec Markdown files and `5 MiB` (`5_242_880` bytes) for `.py`/`.ts`/`.tsx`/`.js`/`.jsx` seam source files—recording clean `"status": "ERROR"` (`exit_code: 1`) diagnostics when exceeded. Append `rel_posix` to `checked_specs` in both `check_spec_file()` and `check_all()` strictly AFTER bounded read and UTF-8 decode succeed.
   - **Single-Line Signal Hygiene (`SEC-02`)**: Collapse all `\r`/`\n` line breaks into single spaces across all free-text fields (`summary`, `findings`, `axis_standards`, `axis_spec`, `phase`, `verdict`) inside `format_phase_signal()` and `format_stop_turn_banner()` (`scripts/agy_matt/phase.py`), preventing multi-line payload injection of synthetic key-value lines.

4. **Sandbox-Native Test Transport (Zero Weakening of Production Security)**:
   - Keep strict `http://`/`https://`-only URL validation untouched in production `scripts/agy_matt/updater.py` and `scripts/install.sh` (`--proto '=http,https'`).
   - Refactor `tests/test_agy_matt_updater.py` to execute in-process `run_self_update()` unit tests via an in-process `urllib` opener mock (preserving full coverage of `_validate_http_url("http://...")`, `_SafeRedirectHandler`, 4-tier fallback, timeouts, tar confinement, and atomic swap without loopback sockets), while probing loopback capability for subprocess CLI tests.
   - Update `tests/test_enable_in_project.sh` to probe loopback `127.0.0.1` availability: execute real loopback HTTP + `curl` when permitted (host/CI/`BypassSandbox: true`), and seamlessly switch to a test-only `curl` shim in `PATH` (asserting `--proto '=http,https'` and serving fixtures from `MOCK_DIST`) when the sandbox blocks loopback sockets—achieving 100% test execution (`0 skipped`) in Standard Sandbox with zero *False Green*.

## Considered Options

- **Natural-Language Heuristics (`e.g.`, `like`, `such as`) in `SpecDriftChecker` (Rejected)**: Brittle regex matching on English prose risks silently masking real drifted paths written inside parenthetical examples.
- **Retaining Detached OS Watcher Daemon for Standalone `--auto` (Rejected)**: Perpetuates orphan background processes and contradicts ADR 0059's Native-First anti-daemon discipline.
- **Allowing `file://` URLs in Production `updater.py` / `install.sh` (Rejected)**: Directly weakens an established SSRF/local-file-read security invariant solely to accommodate sandboxed unit tests.
- **Skipping Loopback Tests Silently in Standard Sandbox (Rejected)**: Introduces *False Green* verification blind spots where updater/installer regressions go untested during sandboxed TDD loops.

## Consequences

### Positive
- `./scripts/agy-matt spec drift agy-matt --json` reaches clean `exit 0` (`CLEAN`) with auditable opt-outs and zero scenario loss.
- `/implement-spawn --frontier --auto` spawns worker tabs reliably via `agentapi` on `PATH`, rolls back atomically on failure, and drives in-process multi-wave watching without silent exits or orphaned `in-progress` tickets.
- Closes `SEC-01` and `SEC-02` defense-in-depth advisories with deterministic bounds and single-line signal guarantees.
- `./scripts/verify-plugin-integrity.sh --run-tests` runs 100% of unit and shell behavioral suites (`0 skipped`) in Standard Sandbox (`BypassSandbox: false`) while preserving real loopback HTTP verification on host/CI runs.

### Negative
- Living spec authors adding hypothetical file path examples outside fenced blocks or `<...>` placeholders must explicitly append `<!-- drift-ignore -->`.
- Standalone CLI operators invoking `agy-matt spawn --auto` keep the watcher attached in-process (matching native Antigravity backgrounding) rather than detaching a daemon to `.watcher.log`.
