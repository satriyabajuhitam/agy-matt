# Operational & Swarm Invariants

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate
- **Pipeline Coordinator**: Operates under `/implement`.
- **Anti-Monolithic Invariant**: Inline edits barred; delegate (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Permits single-turn hotfixes.

## 2. Two-Stage Micro-Swarm (Sub-Trigger A2), Sub-Trigger A3, Sub-Trigger A4 Spec Swarm & Sub-Trigger C Bug Isolator Swarm
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers before dispatch; reads at most two files; dispatches on Turn 1 or Turn 2.
1. **Stage 1 Builder**: Dispatches `spec-implementer`.
2. **Stage 2 Active Improvement Worker ([IMPR-01], [IMPR-02])**: `code-reviewer` patches in-place ([IMPR-01]); reports "What the prior attempt got wrong", Skepticism Disclaimer, and 3-tier Verification Record ([IMPR-02]).
- **Ephemeral Worker Context ([EPHM-01], [EPHM-02])**: Distinct `invoke_subagent` workers; cross-stage reuse barred.
- **Three-Tag Handoff Contract ([TAG-01], [TAG-02])**: State in `<original_task>`, `<prior_attempt>`, `<instructions>`.
- **Fail-Safe Escalation Degradation ([ESC-01])**: Logs `ESCALATION_BYPASSED_TIMEOUT`, skips to Double-Verification Gate.
- **Pipeline Coordinator Exclusivity & Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Subagents report stage completion; `Status: resolved` barred; Coordinator runs Double-Verification and `resolve-ticket.sh`.
- **Sub-Trigger A4 Two-Stage Ephemeral Spec Swarm (`/to-spec`)**: Drafter & Auditor swarm; seam checks, Double-Verification Gate, bounded output.
- **Sub-Trigger C Three-Stage Ephemeral Bug Isolator Swarm (`/diagnosing-bugs`)**: Isolator, Falsifier, and Fixer swarm; Diagnostic Workspace, Three-Tag handoff contract, Attack the Premise 2-failure circuit breaker, probe cleanup gate, and Double-Verification Gate.
- **Milestone Notification Stream**: Emits 1-line updates.

## 3. Skeptical Reporting Protocol & Double-Verification Gate
- **Skeptical Reporting Protocol**: Disclaimer and 3-Tier Record.
- **Double-Verification Gate**: Coordinator re-runs verification command.
- **Bounded Verification Output Invariant ([BND-01], [BND-02])**: Concise on clean exit 0; verbose on failure.

## 4. Ticket Ingestion & Command Center Ergonomics
- **Ticket Ingestion & Metadata Extraction Protocol ([UP-03], [COMP-01])**: Extract `Context`, `Seam`, `Verification`, and `Completion Protocol` (exit 0 tests, typing checks, git commit, resolved status, Recommend-and-Stop).
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Mermaid DAGs ban prompt blocks (`[DASH-01]`); multi-frontier emits 1-line (`[DASH-02]`); in-progress filtering & standby notification (`[DASH-03]`).
- **Autonomous Report-Back & Dashboard Refresh Loop ([REACT-01], [REACT-02], [REFRESH-01], [REFRESH-02])**: Updates task-graph.md in-place ([BAN-01]), emits Lean 3-Line Summary banning transcript diagram dumps (`[SUMM-01]`, `[SUMM-02]`), recommends next phase (`/code-review` or `/pr`) with Recommend-and-Stop (`[STOP-01]`).

## 5. Phase Boundaries & Settled Decisions
- **Recommend-and-Stop Invariant**: Concludes turns without code edits.
- **Phase 4 Completion Stop Gate ([STOP-01])**: On 100% DAG resolution, coordinator concludes with **Recommend-and-Stop**; autonomous `/code-review` or `/pr` barred.
- **Never Reopen Settled Plans**: Settled specs, ADRs, tickets cannot be relitigated.

## 6. Binding Rule Pointers
- **Subagent Prompting Invariant**: Agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: Agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: Agent MUST inspect and follow `skills/code-review/SKILL.md`.
