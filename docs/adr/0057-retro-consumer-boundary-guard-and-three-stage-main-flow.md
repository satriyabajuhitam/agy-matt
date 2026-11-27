# ADR 0057: `/retro` Consumer Plugin Boundary Guard and Three-Stage Main Flow Lifecycle

## Status
Accepted — Extends [ADR 0012](./0012-clean-standalone-plugin-distribution.md), [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md), and [ADR 0056](./0056-unified-plugin-cli-multi-wave-observability-and-flow-hygiene.md).

## Context

Real-world usage of `agy-matt` inside downstream consumer projects surfaced two structural defects in how `/retro` is scoped and positioned:

1. **Vendored Plugin Mutation Leakage in Consumer Projects**:
   - `skills/retro/SKILL.md` directed coding standards to `rules/AGENTS.md` and automated checks to `hooks.json`, while `skills/retro/resources/retro-artifact-template.md` and `hook-proposal-template.json` referenced `hooks.json` and `./skills/implement/scripts/verify-build.sh`.
   - Inside a consumer workspace, those paths point to `agy-matt`'s own vendored bundle (`.agents/plugins/agy-matt/` or `~/.gemini/config/plugins/agy-matt/`), causing agents running `/retro` to propose and apply edits inside the read-only vendor bundle. Such local edits violate Clean Standalone Distribution (ADR 0012) and are overwritten on the next `install.sh --update-projects` sync.
   - Official Antigravity workspace customizations for consumer projects belong strictly in workspace-owned paths (`AGENTS.md`, `CODING_STANDARDS.md`, `.agents/rules/*.md`, `.agents/hooks.json`, project `scripts/`, and project CI/linter configs).
2. **Mandatory Stage IV / Phase 8 Friction in Main Flow**:
   - `skills/retro/SKILL.md` explicitly states that smooth sessions should not trigger `/retro`. Likewise, `schemas/workflow-schema.json` already terminates at `"pr"`.
   - Despite that, `skills/ask-matt/SKILL.md`, `scripts/agy_matt/state.py`, `scripts/agy_matt/phase.py`, `scripts/agy_matt/renderer.py`, `scripts/agy_matt/cli.py`, `skills/to-tickets/resources/task-graph-template.md`, and `scripts/internal/verify_integrity.py` enforced a mandatory **Stage IV: Retrospective (Phase 8)** row. Every shipped feature remained visually unfinished (`⬜ pending` or `⏳ ready-for-retro`) after `/pr` completed.

## Decision

1. **Three-Stage Main Flow Lifecycle (Phases 1–7, Terminating at `/pr`)**:
   - Remove **Stage IV: Retrospective (Phase 8)** completely from `task-graph.md`, `DEFAULT_TASK_GRAPH_TEMPLATE`, `skills/to-tickets/resources/task-graph-template.md`, and the Main Flow pipeline across `skills/ask-matt/SKILL.md`, `skills/to-tickets/SKILL.md`, `skills/pr/SKILL.md`, and living specifications.
   - Reclassify `/retro` from `main-flow` to **`engineering`** (on-demand Engineering Operation alongside `/diagnosing-bugs` and `/improve-codebase-architecture`), leaving Main Flow with 5 skills (`grill-with-docs`, `to-spec`, `to-tickets`, `implement`, `code-review` plus `/pr` delivery) and Engineering Operations with 9 skills (total catalog remains 25 skills).
   - Update `scripts/agy_matt/renderer.py` so that when all Phase 4 tickets are resolved and Phase 7 (`/pr`) reaches `✅ completed` (`verdict: PASS`), the dashboard header renders:
     `> **Current Stage**: Stage III — Completed & Shipped (<resolved>/<total> resolved)`.
2. **Backward-Compatible `state.json` v2 & Strict Evaluation Phase Validation**:
   - Keep `schemaVersion: 2` without a breaking v3 bump, narrowing `PHASE_KEYS` in `scripts/agy_matt/state.py` to `("1", "2", "3", "4", "5", "6", "7")`.
   - Maintain silent tolerant deserialization in `load_state()` and `migrate_legacy_session()`: legacy `phases["8"]` entries and `phaseOverrides["8"]` / `"retro"` entries are silently stripped without raising `StateValidationError`, and legacy `activePhase: "retro"` / `"retrospective"` / `"8"` normalizes to `"pr"`.
   - Remove `"8"` / `"retro"` from evaluation phase aliases in `scripts/agy_matt/phase.py` and `scripts/agy_matt/cli.py`. Completing Phase 7 (`pr`) no longer mutates or unlocks a Phase 8 state; invoking `agy-matt report retro` or `start_phase(..., "retro")` fails fast with a clear diagnostic explaining that `/retro` is an on-demand Engineering Operation outside `task-graph.md`.
3. **Deterministic Authoring vs. Consumer Mode Detection & Universal Plugin Boundary Guard**:
   - Classify workspace mode deterministically at Step 1 of `/retro`:
     - **Authoring Mode**: `<workspace_root>/plugin.json` exists, parses with exact `"name": "agy-matt"`, and `<workspace_root>` is not located inside `.agents/plugins/` or `~/.gemini/config/plugins/`.
     - **Consumer Mode (Fail-Closed Default)**: Every other workspace (including consumer projects that author their own unrelated Antigravity plugins with a different `plugin.json` name).
   - Enforce the **Consumer Plugin Boundary Guard** universally across **both** modes: direct mutations to `.agents/plugins/agy-matt/**` and `~/.gemini/config/plugins/agy-matt/**` are strictly prohibited in both Consumer Mode and Authoring Mode (protecting dogfooding copies inside the authoring repo).
   - Valid remediation targets:
     - **Consumer Mode**: `AGENTS.md`, `GLOSSARY.md` (navigation pointers), `CODING_STANDARDS.md`, `.agents/rules/*.md` (reviewer rules / rules bloat), `.agents/hooks.json` (Antigravity lifecycle hooks), project `scripts/`, and project linter/typecheck/CI configs. Never `rules/AGENTS.md` or root `hooks.json` (unless authoring a non-`agy-matt` plugin).
     - **Authoring Mode**: Canonical source files at repository root (`rules/*.md`, `hooks.json`, `skills/**`, `scripts/**`, `CODING_STANDARDS.md`, `AGENTS.md`), synced to installed copies strictly via the GitHub-first `install.sh` protocol.
   - Enforce the guard via runbook contracts, clean templates (`retro-artifact-template.md`, `hook-proposal-template.json`), mechanical checks in `scripts/internal/verify_integrity.py`, and updated routing/negative assertions in `evals/cases/retro.json` (avoiding per-edit `PreToolUse` hook latency in consumer workspaces).
4. **Two-Bucket Chat Proposals & Opt-In Upstream Plugin Friction Report**:
   - Present `/retro` candidates directly in chat (no mandatory Brain UI Artifact mirroring) grouped into two explicit buckets:
     1. **Project Environment Fixes**: Actionable workspace-owned candidates with exact target files.
     2. **Upstream `agy-matt` Friction** *(read-only triage)*: Friction caused by defects or limitations in `agy-matt` itself.
   - Require explicit operator sign-off via `ask_question` before modifying any file.
   - Write a portable upstream issue brief to `.scratch/retro-upstream-agy-matt.md` **strictly opt-in** when the operator approves upstream friction items, keeping `.agents/plugins/agy-matt/**` untouched.

## Considered Options

- **Mechanical `PreToolUse` Hook Blocking `.agents/plugins/agy-matt/**` Edits (Rejected)**: Would spawn a hook process on every `write_file`/`edit_file` across all consumer sessions, adding unnecessary per-edit latency when runbook boundary guards, corrected templates, and `verify_integrity.py` regression checks address the root cause cleanly.
- **Keep Optional Stage IV Footer or Non-Blocking Phase 8 Row (Rejected)**: Perpetuates visual clutter on smooth sessions and contradicts `/retro`'s own guidance and `schemas/workflow-schema.json`.
- **Bump `state.json` to `schemaVersion: 3` or Keep `"8"` as Optional Key (Rejected)**: A v3 bump creates unnecessary churn for active features, while keeping `"8"` alive in `FeatureState` preserves dead schema surface. Silent stripping on load preserves 100% backward compatibility with zero dead fields.
- **Auto-Write `.scratch/retro-upstream-agy-matt.md` Without Confirmation (Rejected)**: Violates `/retro`'s human-in-the-loop invariant that no workspace files are written prior to explicit user approval.

## Consequences

### Positive
- Consumer projects using `agy-matt` no longer suffer accidental mutations to `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**` during `/retro`, and receive valid workspace-native hook proposals (`.agents/hooks.json`).
- Main Flow reaches clean 100% terminal closure at Phase 7 (`/pr`) with `Stage III — Completed & Shipped`, eliminating lingering `ready-for-retro` dashboard states.
- Existing `.scratch/<slug>/state.json` and legacy `session.json` files from in-flight features continue to load without validation errors.
- Upstream `agy-matt` friction discovered in consumer repos is cleanly separated into an opt-in portable report ready for triage back in the `agy-matt` repository.

### Negative
- Existing unit tests in `tests/test_agy_matt_{state,phase,renderer,cli}.py`, `tests/test_resolve_ticket.py`, and `tests/test_implement_spawn.py` that explicitly assert Stage IV / Phase 8 rendering must be updated to assert the Three-Stage Main Flow contract plus legacy Phase `"8"` tolerant stripping.
- Runbook-level enforcement relies on agent adherence and `verify_integrity.py` / `evals/cases/retro.json` regression checks rather than a runtime filesystem write-blocker hook.
