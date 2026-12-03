# ADR 0062: Explicit Security Gate Bypass and PR Clearance Contract

## Status
Accepted — Amends and strictly enforces [ADR 0048](./0048-explicit-evaluation-phase-readiness-and-lifecycle-states.md), [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md), and [ADR 0057](./0057-retro-consumer-boundary-guard-and-three-stage-main-flow.md).

## Context
End-to-end execution of the Main Flow pipeline (`Phase 5 /code-review` $\to$ `Phase 6 /security-audit bypass` $\to$ `Phase 7 /pr`) exposed an integration deadlock between the Command Center, the unified Python CLI (`scripts/agy_matt/`), and `/pr`:

1. **ADR 0048 Violation & Dual-Gate Asymmetry**:
   - In `scripts/agy_matt/phase.py`, `report_phase(..., "code-review", "PASS")` simultaneously transitioned Phase 6 to `⏳ ready-for-audit` **and** Phase 7 to `⏳ ready-for-pr`, violating [ADR 0048](./0048-explicit-evaluation-phase-readiness-and-lifecycle-states.md) (which mandates Phase 7 wait for Phase 6 `PASS` or `bypassed`).
   - Meanwhile, `scripts/agy_matt/cli.py` (`_cmd_validate_phase_prerequisites` for `"pr"`) strictly enforced `_phase_completed(state, "6")` (`✅` / `completed` / `⏭️` / `bypassed` / `verdict == PASS`), whereas `scripts/agy_matt/phase.py` (`_validate_start_prerequisites` for `"7"`) permitted `start_phase(..., "pr")` while Phase 6 was still `⬜ pending` or `⏳ ready-for-audit`.
2. **Unpersisted Phase 6 Bypass**:
   - Command Center routing documentation (`skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md`) instructed updating `activePhase: "pr"` upon detecting zero Dual-Domain attack-surface files, without commanding execution of `agy-matt report security-audit PASS --bypassed ...`. Consequently, `state.json` left `phases["6"]` at `⏳ ready-for-audit`, causing fresh-tab `/pr` sessions to abort immediately with `[ERR-EXCL-02]`.
   - Independently, `skills/security-audit/SKILL.md` Step 1.4 (*Lean Bypass*) exited early after `report security-audit --start` had already set Phase 6 to `🟡 in-progress` without recording `report security-audit PASS --bypassed`, stranding Phase 6 in-progress.
3. **Ambiguous `/pr` Handling of Bypassed Security Audits**:
   - `skills/pr/SKILL.md` and `skills/pr/references/pr-template-and-publishing.md` equated the absence of `.scratch/<feature-slug>/security-audit.md` with standalone `/ship` mode, triggering redundant `security-auditor` fallback dispatches and lacking a `BYPASSED (<reason>)` format in `## Ship Decision`.

---

## Decision

We establish the **Explicit Security Gate Bypass** and **Stale-Bypass Trigger H Guard** across the CLI runtime and Main Flow skills:

### 1. Unified Strict Phase 6 $\to$ Phase 7 Gate (`phase.py` & `cli.py`)
- **`report code-review PASS`**: Transitions Phase 5 to `✅ completed` and Phase 6 from `⬜ pending` to `⏳ ready-for-audit`. It MUST NOT transition Phase 7 (`phases["7"]` remains `⬜ pending`).
- **`report security-audit PASS` (full or `--bypassed`)**: Transitions Phase 7 from `⬜ pending` (or `⏳ ready-for-audit`) to `⏳ ready-for-pr`.
- **Symmetric Prerequisite Enforcement**: `_validate_start_prerequisites` for Phase 7 (`start_phase(..., "pr")`) in `scripts/agy_matt/phase.py` MUST enforce the exact same prerequisite as `_cmd_validate_phase_prerequisites(..., "pr")` in `scripts/agy_matt/cli.py`: Phase 4 tickets 100% resolved, Phase 5 completed/PASS, AND Phase 6 completed/PASS or `⏭️ bypassed`. Pending or `⏳ ready-for-audit` Phase 6 states MUST raise `StateConflictError`.

### 2. Strict CLI Contract for `agy-matt report security-audit PASS --bypassed`
- **Fail-Fast Scope Guard**: Passing `--bypassed` with verdict `FAIL` or on any phase other than `security-audit` (Phase 6) MUST fail fast with `StateValidationError` (CLI exit code `2`) without mutating `state.json`.
- **Canonical Bypass Defaults**:
  - **Status**: `⏭️ bypassed (<reason>)`, defaulting `<reason>` to `"0 attack surface files detected"` when `--bypass-reason` is omitted or blank.
  - **Deliverable**: `"N/A (bypassed)"` when `--deliverable` is not explicitly provided, overwriting the default `.scratch/<slug>/security-audit.md` placeholder so `task-graph.md` never references a non-existent report.
  - **Active Phase**: Defaults `state.activePhase` to `"pr"` when `--active-phase` is not explicitly specified, aligning immediately with Phase 7 handoff.

### 3. Mandatory Bypass Recording Across Both Entry Points
- **Command Center (`skills/to-tickets/SKILL.md` & `skills/to-tickets/references/command-center-routing-and-cockpit.md`)**: When Dual-Domain Attack Surface evaluation detects zero Domain A/B matches (and no manual override is active), the Command Center MUST emit the single-line security gate blockquote AND execute:
  ```bash
  .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>
  ```
  before emitting the 1-line `/pr` command.
- **Direct `/security-audit` Lean Bypass (`skills/security-audit/SKILL.md` Step 1.4)**: When zero Domain A/B attack surfaces are touched and `--all` is omitted, `/security-audit` MUST execute the same `agy-matt report security-audit PASS --bypassed ... --active-phase pr --feature <feature-slug>` command so Phase 6 transitions cleanly from `🟡 in-progress` to `⏭️ bypassed` instead of stalling.

### 4. `/pr` Bypass Consumption & Stale-Bypass Trigger H Guard
- **Authoritative Bypass Recognition (`skills/pr/SKILL.md`)**: When `.scratch/<feature-slug>/state.json` records `phases["6"].status` containing `⏭️ bypassed` / `bypassed` (alongside a verified Phase 5 `code-review.md` `PASS`), `/pr` MUST treat Phase 6 as cleared in Main Flow mode:
  - It MUST NOT fall back to standalone `/ship` fan-out or dispatch `security-auditor`.
  - It MUST render `- **Security Audit:** BYPASSED (<reason from state.json>)` in `## Ship Decision` (omitting fabricated 5-vector `PASS` sub-bullets), per updated `skills/pr/references/pr-template-and-publishing.md`.
- **Stale-Bypass Trigger H Guard**: If `HEAD` contains commits not recorded in `state.reviewedCommits` and the delta between the last reviewed commit and `HEAD` modifies Domain A or Domain B attack-surface files, `/pr` MUST treat the prior bypass as stale and activate Trigger H (`security-auditor`) before permitting `GO`.

---

## Consequences

### Positive
- Eliminates the `[ERR-EXCL-02]` deadlock between Command Center bypass and fresh-tab `/pr` sessions.
- Restores single-source-of-truth parity between `phase.py` (`start_phase`), `cli.py` (`--validate-phase-prerequisites`), and [ADR 0048](./0048-explicit-evaluation-phase-readiness-and-lifecycle-states.md).
- Eliminates phantom `security-audit.md` deliverables in `task-graph.md` and redundant `security-auditor` dispatches during `/pr`.
- Closes the `🟡 in-progress` stall bug in `/security-audit` Step 1.4 (*Lean Bypass*) while preserving safety against post-bypass attack-surface commits.

### Trade-offs & Migration
- Existing tests asserting legacy premature `phases["7"].status == "⏳ ready-for-pr"` immediately after `report_phase(..., "code-review", "PASS")` (e.g. `tests/test_agy_matt_phase.py`) must be updated to record an explicit Phase 6 `PASS` or `--bypassed` transition prior to `start_phase(..., "pr")`.
- Requires an additive Delta Specification against `docs/specs/agy-matt/spec.md` (`/to-spec --delta agy-matt`) prior to implementation and unit-test expansion.
