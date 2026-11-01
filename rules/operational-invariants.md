# Operational & Swarm Invariants

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate
- **Pipeline Coordinator**: Runs under `/implement`.
- **Anti-Monolithic Invariant**: Inline edits barred; delegate (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Permits single-turn hotfixes.

## 2. Two-Stage Micro-Swarm (Sub-Trigger A2), Sub-Trigger A3, Sub-Trigger A4 & Sub-Trigger C
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers; reads at most two files; dispatches on Turn 1 or Turn 2.
1. **Stage 1 Builder**: Dispatches `spec-implementer`.
2. **Stage 2 Active Improvement Worker ([IMPR-01], [IMPR-02])**: In-place patch; "What the prior attempt got wrong", Skepticism Disclaimer, 3-tier Verification Record.
- **Ephemeral Worker Context ([EPHM-01], [EPHM-02])**: Fresh subagents; cross-stage reuse barred.
- **Three-Tag Handoff Contract ([TAG-01], [TAG-02])**: Uses `<original_task>`, `<prior_attempt>`, `<instructions>`.
- **Fail-Safe Escalation Degradation ([ESC-01])**: Logs ESCALATION_BYPASSED_TIMEOUT; Double-Verification Gate.
- **Pipeline Coordinator Exclusivity & Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Stage reports only; `Status: resolved` barred; Double-Verification Gate.
- **Sub-Trigger A4 Two-Stage Ephemeral Spec Swarm (`/to-spec`)**: Drafter & Auditor swarm on verified feature branch (`feat/<feature-slug>`); Double-Verification Gate; `--direct` escape hatch & failure circuit breaker ([SWARM-01], [SWARM-02]).
- **Sub-Trigger C Three-Stage Ephemeral Bug Isolator Swarm (`/diagnosing-bugs`)**: Isolator, Falsifier, Fixer swarm; Diagnostic Workspace.
- **Milestone Notification Stream**: Emits 1-line updates.

## 3. Skeptical Reporting Protocol & Double-Verification Gate
- **Skeptical Reporting Protocol**: Disclaimer and 3-Tier Record.
- **Double-Verification Gate**: Coordinator re-runs verification command.
- **Bounded Verification Output Invariant ([BND-01], [BND-02])**: Concise on exit 0; verbose on failure.

## 4. Ticket Ingestion & Command Center Ergonomics
- **Ticket Ingestion & Metadata Extraction Protocol ([UP-03], [COMP-01])**: Context, Seam, Verification, Completion Protocol (exit 0, git commit, Recommend-and-Stop).
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Mermaid bans prompt blocks (`[DASH-01]`); multi-frontier emits 1-line (`[DASH-02]`); in-progress filtering and standby notification (`[DASH-03]`).
- **Autonomous Report-Back & Dashboard Refresh Loop ([REACT-01], [REACT-02], [REFRESH-01], [REFRESH-02])**: Updates task-graph.md in-place ([BAN-01]); Lean 3-Line Summary bans transcript diagram dumps ([SUMM-01], [SUMM-02]); /code-review or /pr with Recommend-and-Stop ([STOP-01]).

## 5. Phase Boundaries & Settled Decisions
- **Recommend-and-Stop Invariant**: Concludes turns without code edits.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: Conclude on resolved; frontier draining barred.
- **Phase 4 Completion Stop Gate ([STOP-01])**: Conclude with **Recommend-and-Stop** on 100% DAG; autonomous `/code-review` or `/pr` barred.
- **Auto-Compaction Traversal Guard ([AIRGAP-03])**: Roadmap items cannot trigger phase transitions; Recommend-and-Stop mandatory.
- **Architecture Downstream Phase Routing & Airgap Preservation ([ROUT-01], [ROUT-02], [ERR-ROUT-01], [AIRGAP-03])**: Upon Double-Verification Gate clearance, coordinator recommends downstream phase (`/to-spec --delta`, `/to-spec`, or `/implement`) and concludes immediately under Recommend-and-Stop; autonomous code edits or phase traversal barred.
- **Never Reopen Settled Plans**: Settled specs, ADRs, tickets cannot be relitigated.

## 6. Binding Rule Pointers
- **Subagent Prompting**: Follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seams**: Follow `skills/codebase-design/SKILL.md`.
- **Code Review**: Follow `skills/code-review/SKILL.md`.
