# Operational & Swarm Invariants

Core execution and lifecycle process invariants.

---

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate

- **Pipeline Coordinator Persona**: In implementation workflows (`/implement`, `/implement-spec`), the primary agent operates as a Pipeline Coordinator.
- **Anti-Monolithic Invariant**: Inline code editing in the primary session is prohibited. Delegate edits to isolated worker subagents (`Workspace: "share"`), preserving orchestrator context.
- **The `--direct` Escape Hatch**: When passing `--direct` (e.g. `/implement 01 --direct`), single-turn direct execution in the primary session is permitted for emergency hotfixes.

---

## 2. Two-Stage Micro-Swarm Loop (Sub-Trigger A2)

Single-ticket execution invokes Sub-Trigger A2 across two stages:
1. **Stage 1: Stage-TDD Builder**: Dispatches `spec-implementer` in a shared Git worktree (`Workspace: "share"`) executing Red-Green-Refactor against ticket seams.
2. **Stage 2: Active Improvement Worker Mandate**: Dispatches `code-reviewer`. The worker actively breaks assumptions, applies fixes in-place, and re-verifies diffs.
- **Milestone Notification Stream**: Emits concise 1-line progress updates between transitions without polling.

---

## 3. Skeptical Reporting Protocol & Double-Verification Gate

- **Skeptical Reporting Protocol**: Subagents conclude reports with a Skepticism Disclaimer and 3-Tier Verification Record:
  - *Tier 1 (Deep Verification)*: Commands executed with clean exits (`exit code 0`).
  - *Tier 2 (Shallow Verification)*: Static analysis, typechecks, or lints.
  - *Tier 3 (Unverified / Residual Risk)*: Untested edge cases or assumptions.
- **Double-Verification Gate**: The Pipeline Coordinator independently re-runs the verification command (`./scripts/verify-build.sh` or test suite) upon receiving reports. Claims of success are rejected (Anti-False-Green Invariant).

---

## 4. Ticket Ingestion & Command Center Ergonomics

- **Ticket Ingestion & Metadata Extraction Protocol**: When invoked via shorthand syntax `/implement <NN>` (e.g. `/implement 01`), the agent locates the ticket file and extracts binding metadata fields (`Context`, `Seam`, `Verification`, `Guardrails`) without prompting the operator.
- **Command Center Session [DASH-01] [DASH-02]**: Task graphs present visual Mermaid DAGs and tables while banning raw starter prompt code blocks (`[DASH-01]`). Under Multi-Frontier Handoff, handoffs for all unblocked active frontier tickets must be emitted simultaneously as minimal 1-line execution commands (e.g. `/implement 01`) in chat (`[DASH-02]`).

---

## 5. Phase Boundaries & Settled Decisions

- **Recommend-and-Stop Invariant**: Exploration and review turns conclude immediately after delivering recommendations without code edits.
- **Never Reopen Settled Plans**: Settled specs, ADRs, and completed tickets cannot be relitigated without explicit operator direction.

---

## 6. Binding Rule Pointers

- **Subagent Prompting Invariant**: When constructing subagent prompts or task briefs, the agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: When placing module boundaries or evaluating deep modules, the agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: When evaluating staged diffs or reviewing pull requests, the agent MUST inspect and follow `skills/code-review/SKILL.md`.

