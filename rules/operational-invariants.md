# Operational & Swarm Invariants

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate
- **Pipeline Coordinator**: Operates as Pipeline Coordinator under `/implement`.
- **Anti-Monolithic Invariant**: Inline edits prohibited; delegate (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Passing `--direct` permits single-turn hotfixes.

## 2. Two-Stage Micro-Swarm Loop (Sub-Trigger A2), Sub-Trigger A3 Delegation & Sub-Trigger A4 Spec Swarm
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers before dispatch; reads at most two files; dispatches via `invoke_subagent` on Turn 1 or Turn 2.
1. **Stage 1 Builder**: Dispatches `spec-implementer`.
2. **Stage 2 Active Improvement Worker ([IMPR-01], [IMPR-02])**: Dispatches `code-reviewer` to break and patch in-place ([IMPR-01]); reports "What the prior attempt got wrong" failure lineage, Skepticism Disclaimer, and 3-tier Verification Record ([IMPR-02]).
- **Mandatory Ephemeral Worker Context & Clean Conversation Isolation ([EPHM-01], [EPHM-02])**: Distinct subagents via `invoke_subagent`; cross-stage `send_message` reuse prohibited.
- **Standardized Three-Tag Worker Handoff Contract ([TAG-01], [TAG-02])**: Encloses state in `<original_task>`, `<prior_attempt>`, `<instructions>`.
- **Fail-Safe Escalation Degradation ([ESC-01])**: On timeout, records `ESCALATION_BYPASSED_TIMEOUT`, advances to Double-Verification Gate without retries.
- **Pipeline Coordinator Exclusivity & Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Subagents report stage completion; setting `Status: resolved` / IPC barred. Coordinator executes Double-Verification and Step 5 `resolve-ticket.sh`.
- **Sub-Trigger A4 Two-Stage Ephemeral Spec Swarm (`/to-spec`) ([SWARM-01], [SWARM-02])**: Enforces lean primary context window (< 15,000 tokens) via ephemeral Stage 1 Spec Drafter and Stage 2 Adversarial Spec Auditor, with physical testing seam inspection ([SEAM-01], [SEAM-02]), adversarial scenario quota enforcement ([QUOTA-01], [QUOTA-02]), mechanical baseline diff checks ([DIFF-01], [DIFF-02]), Double-Verification Gate ([GATE-01]), and bounded output (<= 15 lines) ([GATE-02]).
- **Milestone Notification Stream**: Emits 1-line updates.

## 3. Skeptical Reporting Protocol & Double-Verification Gate
- **Skeptical Reporting Protocol**: Disclaimer and 3-Tier Record.
- **Double-Verification Gate**: Coordinator re-runs verification command.
- **Bounded Verification Output Invariant ([BND-01], [BND-02])**: Concise summaries on clean exit code 0 ([BND-01]); verbose logs only on non-zero exit failures ([BND-02]).

## 4. Ticket Ingestion & Command Center Ergonomics
- **Ticket Ingestion & Metadata Extraction Protocol**: Explicit path or `/implement <NN>` shorthand extracts `Context`, `Seam`, `Verification`, `Guardrails`.
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Mermaid DAGs ban prompt blocks (`[DASH-01]`); multi-frontier handoff emits 1-line commands (`[DASH-02]`); in-progress filtering and standby notification (`[DASH-03]`).
- **Autonomous Report-Back & Dashboard Refresh Loop ([REACT-01], [REACT-02], [REFRESH-01], [REFRESH-02])**: Rescans disk, updates UI artifact in-place, updates `task-graph.md` (`✅ resolved`), routes to `/code-review or /pr`.

## 5. Phase Boundaries & Settled Decisions
- **Recommend-and-Stop Invariant**: Concludes turns without code edits.
- **Never Reopen Settled Plans**: Settled specs, ADRs, tickets cannot be relitigated.

## 6. Binding Rule Pointers
- **Subagent Prompting Invariant**: When constructing subagent prompts, the agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: When designing deep modules, the agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: When evaluating staged diffs, the agent MUST inspect and follow `skills/code-review/SKILL.md`.
