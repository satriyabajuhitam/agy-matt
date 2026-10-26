# Operational & Swarm Invariants

Core execution and lifecycle process invariants.

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate
- **Pipeline Coordinator**: Operates as Pipeline Coordinator under `/implement`.
- **Anti-Monolithic Invariant**: Inline edits prohibited; delegate (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Passing `--direct` permits single-turn hotfixes.

## 2. Two-Stage Micro-Swarm Loop (Sub-Trigger A2) & Sub-Trigger A3 Delegation
Sub-Trigger A2 and Sub-Trigger A3:
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers before dispatch. Reads at most two files; dispatches via `invoke_subagent` on Turn 1 or Turn 2 ([PRE-02]).
1. **Stage 1 Builder**: Dispatches `spec-implementer`.
2. **Stage 2 Active Improvement Worker**: Dispatches `code-reviewer` to break and patch in-place.
- **Mandatory Ephemeral Worker Context & Clean Conversation Isolation ([EPHM-01], [EPHM-02])**: Stages run via distinct subagents (`invoke_subagent`) with clean IDs (0 prior tokens). Cross-stage `send_message` reuse prohibited; transitions spawn fresh workers.
- **Fail-Safe Escalation Degradation ([ESC-01])**: On timeout or quota error, records `ESCALATION_BYPASSED_TIMEOUT`, logs risk advisory, advances to Double-Verification Gate without retries.
- **Pipeline Coordinator Exclusivity & Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Subagents report stage completion without ticket resolution status; barred from mutating ticket files or setting `Status: resolved`. Coordinator executes Stage 3 Double-Verification and Step 5 `resolve-ticket.sh`.
- **Milestone Notification Stream**: Emits 1-line updates.

## 3. Skeptical Reporting Protocol & Double-Verification Gate
- **Skeptical Reporting Protocol**: Conclude with Skepticism Disclaimer and 3-Tier Verification Record.
- **Double-Verification Gate**: Coordinator re-runs verification (`./scripts/verify-build.sh` or test suite).

## 4. Ticket Ingestion & Command Center Ergonomics
- **Ticket Ingestion & Metadata Extraction Protocol**: Shorthand `/implement <NN>` extracts `Context`, `Seam`, `Verification`, `Guardrails`.
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Mermaid DAGs ban prompt blocks (`[DASH-01]`). Multi-frontier handoffs emit 1-line commands (`[DASH-02]`). Dynamic frontier filtering (`[DASH-03]`): shows in-progress in table, excludes `in-progress` and `resolved` from chat; standby notification when active tickets are in-progress.
- **Autonomous Report-Back & Dashboard Refresh Loop ([REACT-01], [REACT-02])**: Rescans disk, updates `task-graph.md` (`✅ resolved`), emits 1-line `/implement <NN>` commands ([DASH-02]), routes to `/code-review or /pr` on 100% complete.

## 5. Phase Boundaries & Settled Decisions
- **Recommend-and-Stop Invariant**: Exploration turns conclude without code edits.
- **Never Reopen Settled Plans**: Settled specs, ADRs, and tickets cannot be relitigated without operator direction.

## 6. Binding Rule Pointers
- **Subagent Prompting Invariant**: When constructing subagent prompts, the agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: When designing deep modules, the agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: When evaluating staged diffs, the agent MUST inspect and follow `skills/code-review/SKILL.md`.
