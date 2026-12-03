# ADR 0063: Native Antigravity Progress Telemetry and Milestone Blockquote Retirement

## Status
Accepted — Supersedes the manual Turn-2 milestone blockquote requirement of [ADR 0017](./0017-swarm-ux-and-single-notification-stream.md) and extends [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md).

## Context
[ADR 0017](./0017-swarm-ux-and-single-notification-stream.md) introduced the **Single-Notification Stream Invariant** during Antigravity 1.x to prevent duplicate pre-call/post-call narration by mandating one manual markdown blockquote per subagent dispatch or verification step (for example, `> 🚀 **Stage 1 (Builder)**: ...`, `> 🔍 **Stage 2 (Improvement)**: ...`, `> 🛡️ **Stage 3 (Verification Gate)**: ...`, `> 📝 **Stage 1 (Spec Drafter)**: ...`, and `> 🔍 **Code Review**: ...`).

Antigravity 2.x now renders rich, native progress telemetry directly in the conversation UI:
- **Subagent lifecycle cards**: `Started <Role>` (with animated spinner / checkmark) and `Message from <Role>`.
- **Live checklist cards**: `update_steps` with plain, imperative step titles.
- **Live status footer**: `update_focus` summarizing the active phase.

Continuing to emit manual `> 🚀 **Stage 1 ...**` / `> 📝 **Stage 1 ...**` / `> 🔍 **Stage 2 ...**` markdown blockquotes on top of Antigravity's native UI creates redundant chat clutter, visual noise, and unnecessary narration turns, directly contradicting [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) (*Native-First Platform Alignment*).

---

## Decision

We adopt **Native Progress Telemetry** across all orchestrator and swarm skills in `agy-matt`:

### 1. Retire Manual Cosmetic Progress Blockquotes
- Remove all manual progress/standby blockquotes from skill runbooks and references:
  - `skills/implement/SKILL.md` (`> 🚀 **Stage 1 (Builder)**: ...`, `> 🔍 **Stage 2 (Improvement)**: ...`, `> 🛡️ **Stage 3 (Verification Gate)**: ...`) and `skills/implement/references/rationalizations-and-red-flags.md`
  - `skills/to-spec/SKILL.md` (`> 📝 **Stage 1 (Spec Drafter)**: ...`, `> 🔍 **Stage 2 (Adversarial Auditor)**: ...`)
  - `skills/code-review/SKILL.md` (`> 🔍 **Code Review**: Subagents active in background. Standing by for audit...`)
  - `skills/ask-matt/SKILL.md` (update `/implement` summary to reference Native Progress Telemetry instead of legacy Single-Notification Stream)
- Orchestrators MUST NOT emit manual progress blockquotes or `"Standing by..."` chat bubbles when dispatching background subagents or transitioning to verification commands.

### 2. Delegate Progress Exclusively to Antigravity Native Primitives
- **Subagent Dispatch**: Call `invoke_subagent` silently alongside `update_steps` / `update_focus`, relying on Antigravity's native `Started <Role>` card and ending the turn cleanly without redundant chat narration while waiting for reactive wakeup.
- **Checklist Hygiene**: `update_steps` titles MUST remain short, plain, imperative phrases (2–6 words) without internal plan prefixes (`"Stage 1"`, `"Stage 2"`, `"Step 2:"`).
- **Verification Continuation (`[CONT-01]`, `[CONT-02]`)**: Transition from worker completion directly into tool execution (`execution-state.json` update + `update_steps` / `update_focus` + `run_command` or `invoke_subagent`) in the same turn without standalone narration-only turns.

### 3. Preserve Functional Audit Trails and Disk State Contracts
- **Retained Functional Signals**: Functional decision records and warnings remain untouched — specifically Command Center's single-line Security Gate audit trail (`> 🛡️ Security Gate: Bypassed ...` / `> 🛡️ Security Gate: Trigger H Activated ...` per `[ROUTE-03]`) and timeout/escalation advisories (`> ⚠️ **Risk Advisory**: ...` per `[ESC-01]`).
- **Retained Internal Mechanics**: On-disk orchestration files (`execution-state.json` stage keys, `.scratch/<feature-slug>/stage1-<ticket-id>.md` zero-copy handoff buffer, and multi-stage subagent isolation semantics) remain strictly unchanged.

---

## Consequences

### Positive
- Eliminates redundant manual progress bubbles from chat transcripts across `/implement`, `/to-spec`, and `/code-review`.
- Aligns swarm UX 100% with Antigravity 2.x native UI (`Started <Role>`, `update_steps`, `update_focus`) per [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md).
- Preserves lean token budgets by removing narration-only post-dispatch turns.

### Trade-offs & Migration
- Updates `[EDGE-PROG-DISC-01]` in `docs/specs/agy-matt/spec.md` (via Delta Spec) and corresponding assertions in `tests/test_verify_integrity.py` (replacing legacy Milestone 1–3 blockquote assertions with Native Progress Telemetry assertions while keeping the 5-step sequential runbook and `--direct` escape hatch intact).
