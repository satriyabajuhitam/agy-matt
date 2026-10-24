# ADR 0025: Dual-Mode Improvement Worker & Fail-Safe Escalation Degradation

## Status
Accepted

## Context
In [ADR 0023](0023-single-hop-builder-and-adaptive-review-gate.md), we established the Single-Hop Builder & Adaptive Review Gate pattern for single-ticket execution under `/implement`. Under this pattern, Stage 2 Active Review (`code-reviewer`) is autonomously dispatched whenever a builder touches security attack surfaces, flags unverified verification gaps, or experiences high fragility ($\ge 3$ retry cycles).

A rigorous review of the 8-subagent suite revealed two operational concerns in this pipeline:

1. **Role Duality vs. Toolset Immutability**:
   - In [`skills/code-review`](../../skills/code-review/SKILL.md), `code-reviewer` functions as an impartial, passive auditor evaluating staged diffs against Total TypeScript standards and specification conformance. To preserve audit integrity and prevent accidental code tampering during reviews, [`agents/code-reviewer.md`](../../agents/code-reviewer.md) is intentionally declared with read-only tools: `[view_file, run_command, send_message]`.
   - In [`skills/implement`](../../skills/implement/SKILL.md) (Sub-Trigger A2 Stage 2), the reviewer is repurposed as an **Active Improvement Worker** whose mandate is explicitly to *"break the prior attempt, patch defects and Fowler smells in-place on the active workspace, and re-verify tests"*.
   - If dispatched as `TypeName: "code-reviewer"`, the subagent lacks first-class file mutation tools (`write_to_file`, `replace_file_content`), forcing awkward bash file editing workarounds. Conversely, permanently adding write tools to `agents/code-reviewer.md` weakens the read-only audit guarantee of the code-review skill.

2. **Resource Exhaustion & Quota Resilience**:
   - Stage 2 review requires deep reasoning (`model: pro`) to uncover subtle edge cases and architectural smells. In high-velocity development sessions or multi-account environments, developer accounts may encounter temporary Pro token quota exhaustion or subagent initialization timeouts.
   - An unhandled subagent failure at Stage 2 could stall the implementation pipeline or trigger unbounded retry loops.

## Decision

We establish two authoritative architectural patterns:

### 1. Dual-Mode Reviewer Invariant (TypeName: "self" Dispatch)
- **Immutable Read-Only Auditor**: [`agents/code-reviewer.md`](../../agents/code-reviewer.md) remains strictly read-only (`[view_file, run_command, send_message]`). It is used exclusively for passive diff audits under `/code-review` and pre-PR inspections.
- **Dynamic Active Worker Inheritance**: When the Pipeline Coordinator escalates to Stage 2 in `/implement`, it MUST dispatch the worker using Antigravity's native `TypeName: "self"` (inheriting parent workspace write tools) combined with the explicit contract `Role: "Active Improvement Worker (<ticket-id>)"`.
- **Zero Manifest Inflation**: We explicitly reject creating a 9th standalone agent file (e.g. `agents/active-improver.md`). Reusing runtime persona inheritance via `TypeName: "self"` avoids plugin manifest bloat, eliminates routing collision risks, and preserves the clean 8-subagent canonical suite.

### 2. Fail-Safe Escalation Degradation
- If Stage 2 dispatch fails due to token quota exhaustion, rate limits, or subagent IPC timeout, the Pipeline Coordinator does NOT loop retries or downgrade to low-reasoning models (`flash`) that hallucinate false greens.
- The coordinator marks the escalation state as `ESCALATION_BYPASSED_TIMEOUT`, logs an explicit risk advisory in the ticket completion summary, and immediately advances to the Stage 3 Double-Verification Gate in the primary terminal (`./scripts/verify-build.sh` or targeted test suite).
- Terminal ground truth remains the final authority before ticket resolution.

## Consequences

### Positive
- **Auditor Immutability**: Passive code reviews (`/code-review`) remain provably safe and cannot mutate repository files.
- **In-Place Patching**: Stage 2 Active Improvement Workers possess full write capabilities via inherited tools when escalated.
- **Non-Blocking Resilience**: Temporary quota exhaustion on Pro models does not deadlock implementation tickets.
- **Zero Collision Risk**: No additional subagent declarations in `plugin.json` or routing evals.

### Negative / Trade-offs
- Orchestrators and skills must adhere strictly to the dispatch convention (`TypeName: "self"` for Stage 2 active improvement vs `TypeName: "code-reviewer"` for passive reviews).
