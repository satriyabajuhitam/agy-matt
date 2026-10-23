# Operational & Swarm Invariants

Core execution and lifecycle process invariants.

---

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate

- **Pipeline Coordinator Persona**: In `/implement` and `/implement-spec`, primary agent operates as a Pipeline Coordinator.
- **Anti-Monolithic Invariant**: Inline code edits in primary session are prohibited. Delegate edits to isolated workers (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Passing `--direct` (e.g. `/implement 01 --direct`) permits single-turn direct execution for hotfixes.

---

## 2. Two-Stage Micro-Swarm Loop (Sub-Trigger A2) & Sub-Trigger A3 Delegation

Single-ticket execution invokes Sub-Trigger A2 adaptively and Sub-Trigger A3 (Level-2 leaf delegation):
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers before dispatch ([PRE-01]). Reads at most two files; calls `invoke_subagent` on Turn 1 or Turn 2 ([PRE-02]).
1. **Stage 1 Builder**: Dispatches `spec-implementer` at ticket seams.
2. **Stage 2 Active Improvement Worker**: Dispatches `code-reviewer` to break, patch in-place, and re-verify.
- **Milestone Notification Stream**: Emits 1-line progress updates post-dispatch without polling or preamble.

---

## 3. Skeptical Reporting Protocol & Double-Verification Gate

- **Skeptical Reporting Protocol**: Subagents conclude reports with a Skepticism Disclaimer and 3-Tier Verification Record (Tier 1 Deep, Tier 2 Shallow, Tier 3 Unverified).
- **Double-Verification Gate**: Pipeline Coordinator independently re-runs verification (`./scripts/verify-build.sh` or test suite) upon receiving reports (Anti-False-Green Invariant).

---

## 4. Ticket Ingestion & Command Center Ergonomics

- **Ticket Ingestion & Metadata Extraction Protocol**: On shorthand `/implement <NN>` (e.g. `/implement 01`), extracts binding metadata fields (`Context`, `Seam`, `Verification`, `Guardrails`) without prompting operator.
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Task graphs present Mermaid DAGs and tables banning raw starter prompt code blocks (`[DASH-01]`). Multi-Frontier Handoffs emit simultaneously as 1-line commands (`/implement 01`) in chat (`[DASH-02]`). Dynamic On-Disk Frontier Filtering (`[DASH-03]`): Displays active tickets with `🟡 in-progress` in progress table, strictly excludes `in-progress` and `resolved` tickets from chat recommendations, and emits a standby notification awaiting worker completion when all active frontier tickets are in-progress.

---

## 5. Phase Boundaries & Settled Decisions

- **Recommend-and-Stop Invariant**: Exploration turns conclude immediately after delivering recommendations without code edits.
- **Never Reopen Settled Plans**: Settled specs, ADRs, and completed tickets cannot be relitigated without explicit operator direction.

---

## 6. Binding Rule Pointers

- **Subagent Prompting Invariant**: When constructing subagent prompts or task briefs, the agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: When placing module boundaries or evaluating deep modules, the agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: When evaluating staged diffs or reviewing pull requests, the agent MUST inspect and follow `skills/code-review/SKILL.md`.
