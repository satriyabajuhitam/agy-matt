# Operational & Swarm Invariants

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate
- **Pipeline Coordinator**: Operates as Pipeline Coordinator under `/implement`.
- **Anti-Monolithic Invariant**: Inline edits barred; delegate (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Passing `--direct` permits single-turn hotfixes.

## 2. Two-Stage Micro-Swarm (Sub-Trigger A2), Sub-Trigger A3 & Sub-Trigger A4 Spec Swarm
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers before dispatch; reads at most two files; dispatches via `invoke_subagent` on Turn 1 or Turn 2.
1. **Stage 1 Builder**: Dispatches `spec-implementer`.
2. **Stage 2 Active Improvement Worker ([IMPR-01], [IMPR-02])**: Dispatches `code-reviewer` to patch in-place ([IMPR-01]); reports "What the prior attempt got wrong", Skepticism Disclaimer, and 3-tier Verification Record ([IMPR-02]).
- **Ephemeral Worker Context ([EPHM-01], [EPHM-02])**: Distinct `invoke_subagent` workers; cross-stage reuse barred.
- **Three-Tag Handoff Contract ([TAG-01], [TAG-02])**: Encloses state in `<original_task>`, `<prior_attempt>`, `<instructions>`.
- **Fail-Safe Escalation Degradation ([ESC-01])**: On timeout, logs `ESCALATION_BYPASSED_TIMEOUT`, skips to Double-Verification Gate.
- **Pipeline Coordinator Exclusivity & Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Subagents report stage completion; `Status: resolved` barred; Coordinator runs Double-Verification and Step 5 `resolve-ticket.sh`.
- **Sub-Trigger A4 Two-Stage Ephemeral Spec Swarm (`/to-spec`)**: Stage 1 Drafter & Stage 2 Auditor swarm; physical seam checks, quota, diffs, Double-Verification Gate, bounded output.
- **Milestone Notification Stream**: Emits 1-line updates.

## 3. Skeptical Reporting Protocol & Double-Verification Gate
- **Skeptical Reporting Protocol**: Disclaimer and 3-Tier Record.
- **Double-Verification Gate**: Coordinator re-runs verification command.
- **Bounded Verification Output Invariant ([BND-01], [BND-02])**: Concise summaries on clean exit 0 ([BND-01]); verbose logs only on non-zero exit failures ([BND-02]).

## 4. Ticket Ingestion & Command Center Ergonomics
- **Ticket Ingestion & Metadata Extraction Protocol**: Explicit path or `/implement <NN>` extracts `Context`, `Seam`, `Verification`, `Guardrails`.
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Mermaid DAGs ban prompt blocks (`[DASH-01]`); multi-frontier emits 1-line (`[DASH-02]`); in-progress filtering & standby notification (`[DASH-03]`).
- **Autonomous Report-Back & Dashboard Refresh Loop ([REACT-01], [REACT-02], [REFRESH-01], [REFRESH-02])**: Rescans disk, updates `.scratch/<feature-slug>/task-graph.md` in-place with zero Brain UI Artifact mirroring ([BAN-01]), emits Lean 3-Line Summary with prohibition of transcript diagram dumps ([SUMM-01], [SUMM-02]), recommends next phase (`/code-review` or `/pr`) and stops immediately with Recommend-and-Stop ([STOP-01]).

## 5. Phase Boundaries & Settled Decisions
- **Recommend-and-Stop Invariant**: Concludes turns without code edits.
- **Phase 4 Completion Stop Gate ([STOP-01])**: Upon 100% resolution of all tickets in the task graph (`.scratch/<feature-slug>/task-graph.md`), the Pipeline Coordinator MUST NOT autonomously dispatch `/code-review`, `/pr`, or spawn review subagents. The coordinator MUST conclude the turn immediately with **Recommend-and-Stop**, presenting the completed task graph status and awaiting an explicit user prompt to proceed.
- **Never Reopen Settled Plans**: Settled specs, ADRs, tickets cannot be relitigated.

## 6. Binding Rule Pointers
- **Subagent Prompting Invariant**: Agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: Agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: Agent MUST inspect and follow `skills/code-review/SKILL.md`.
