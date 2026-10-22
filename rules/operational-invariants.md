# Operational & Swarm Invariants

Core execution and lifecycle process invariants.

---

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate

- **Pipeline Coordinator Persona**: In implementation workflows (`/implement`, `/implement-spec`), the primary agent operates as a Pipeline Coordinator.
- **Anti-Monolithic Invariant**: Inline code editing in the primary session is prohibited. Delegate edits to isolated worker subagents (`Workspace: "share"`), preserving orchestrator context.
- **The `--direct` Escape Hatch**: When passing `--direct` (e.g. `/implement 01 --direct`), single-turn direct execution in the primary session is permitted for emergency hotfixes.

---

## 2. Two-Stage Micro-Swarm Loop (Sub-Trigger A2) & Sub-Trigger A3 Delegation

Single-ticket execution invokes Sub-Trigger A2 adaptively (decomposing to Red-Green on complex tickets) and Sub-Trigger A3 (Level-2 leaf delegation):
1. **Stage 1: Stage-TDD Builder**: Dispatches `spec-implementer` (`Workspace: "inherit"`) executing Red-Green-Refactor at ticket seams.
2. **Stage 2: Active Improvement Worker Mandate**: Dispatches `code-reviewer` to break assumptions, patch in-place, and re-verify diffs.
- **Milestone Notification Stream & Single-Notification Stream Invariant**: Emits concise 1-line progress updates without polling. Enforces silent pre-call dispatch (zero pre-call chatter) and bans conversational preambles, emitting strictly one single-line blockquote notification post-dispatch once confirmed.

---

## 3. Skeptical Reporting Protocol & Double-Verification Gate

- **Skeptical Reporting Protocol**: Subagents conclude reports with a Skepticism Disclaimer and 3-Tier Verification Record (Tier 1 Deep, Tier 2 Shallow, Tier 3 Unverified).
- **Double-Verification Gate**: The Pipeline Coordinator independently re-runs the verification command (`./scripts/verify-build.sh` or test suite) upon receiving reports. Claims of success are rejected (Anti-False-Green Invariant).

---

## 4. Ticket Ingestion & Command Center Ergonomics

- **Ticket Ingestion & Metadata Extraction Protocol**: When invoked via shorthand syntax `/implement <NN>` (e.g. `/implement 01`), the agent extracts binding metadata fields (`Context`, `Seam`, `Verification`, `Guardrails`) without prompting the operator.
- **Command Center Session [DASH-01] [DASH-02]**: Task graphs present visual Mermaid DAGs and tables while banning raw starter prompt code blocks (`[DASH-01]`). Under Multi-Frontier Handoff, active frontier handoffs emit simultaneously as minimal 1-line execution commands (e.g. `/implement 01`) in chat (`[DASH-02]`).

---

## 5. Phase Boundaries & Settled Decisions

- **Recommend-and-Stop Invariant**: Exploration turns conclude immediately after delivering recommendations without code edits.
- **Never Reopen Settled Plans**: Settled specs, ADRs, and completed tickets cannot be relitigated without explicit operator direction.

---

## 6. Binding Rule Pointers

- **Subagent Prompting Invariant**: When constructing subagent prompts or task briefs, the agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: When placing module boundaries or evaluating deep modules, the agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: When evaluating staged diffs or reviewing pull requests, the agent MUST inspect and follow `skills/code-review/SKILL.md`.
