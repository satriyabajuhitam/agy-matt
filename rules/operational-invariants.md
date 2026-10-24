# Operational & Swarm Invariants

Core execution and lifecycle process invariants.

---

## 1. Anti-Monolithic Invariant & Pipeline Coordinator Mandate

- **Pipeline Coordinator Persona**: In `/implement` and `/implement-spec`, operates as a Pipeline Coordinator.
- **Anti-Monolithic Invariant**: Inline edits in primary session are prohibited; delegate to isolated workers (`Workspace: "share"`).
- **The `--direct` Escape Hatch**: Passing `--direct` permits single-turn direct execution for hotfixes.

---

## 2. Two-Stage Micro-Swarm Loop (Sub-Trigger A2) & Sub-Trigger A3 Delegation

Single-ticket execution invokes Sub-Trigger A2 adaptively and Sub-Trigger A3:
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**: Orchestrator is strictly barred from calling test runners or compilers before dispatch ([PRE-01]). Reads at most two files; calls `invoke_subagent` on Turn 1 or Turn 2 ([PRE-02]).
1. **Stage 1 Builder**: Dispatches `spec-implementer` at ticket seams.
2. **Stage 2 Active Improvement Worker**: Dispatches `code-reviewer` to break, patch in-place, and re-verify.
- **Fail-Safe Escalation Degradation ([ESC-01])**: On Stage 2 timeout or quota exhaustion, records `ESCALATION_BYPASSED_TIMEOUT`, logs risk advisory, and advances to Stage 3 Double-Verification Gate without looping retries or model downgrading.
- **Pipeline Coordinator Exclusivity & Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Subagents report stage completion without ticket-level resolution status, and are barred from mutating ticket files or setting `Status: resolved`. Coordinator is strictly barred from concluding turn on `send_message` and independently executes Stage 3 Double-Verification and Step 5 `resolve-ticket.sh`.
- **Milestone Notification Stream**: Emits 1-line progress updates post-dispatch without polling.

---

## 3. Skeptical Reporting Protocol & Double-Verification Gate

- **Skeptical Reporting Protocol**: Conclude reports with a Skepticism Disclaimer and 3-Tier Verification Record.
- **Double-Verification Gate**: Pipeline Coordinator re-runs verification (`./scripts/verify-build.sh` or test suite) upon receiving reports.

---

## 4. Ticket Ingestion & Command Center Ergonomics

- **Ticket Ingestion & Metadata Extraction Protocol**: On shorthand `/implement <NN>`, extracts binding metadata (`Context`, `Seam`, `Verification`, `Guardrails`) without prompting operator.
- **Command Center Session [DASH-01] [DASH-02] [DASH-03]**: Mermaid DAGs/tables ban prompt blocks (`[DASH-01]`). Multi-frontier handoffs emit simultaneously as 1-line commands (`[DASH-02]`). Dynamic frontier filtering (`[DASH-03]`): displays active tickets with `🟡 in-progress` in table, excludes `in-progress` and `resolved` tickets from chat, and emits standby notification when all active frontier tickets are in-progress.
- **Autonomous Report-Back & Dashboard Refresh Loop ([REACT-01], [REACT-02])**: Re-scans disk on worker completion, updates `task-graph.md` in place (`✅ resolved`), recalculates frontier, emits 1-line `/implement <NN>` commands ([DASH-02]), and routes to `/code-review or /pr` on 100% complete.

---

## 5. Phase Boundaries & Settled Decisions

- **Recommend-and-Stop Invariant**: Exploration turns conclude after recommendations without code edits.
- **Never Reopen Settled Plans**: Settled specs, ADRs, and completed tickets cannot be relitigated without operator direction.

---

## 6. Binding Rule Pointers

- **Subagent Prompting Invariant**: When constructing subagent prompts, the agent MUST inspect and follow `skills/writing-for-agents/SKILL.md`.
- **Architectural Seam Invariant**: When designing deep modules, the agent MUST inspect and follow `skills/codebase-design/SKILL.md`.
- **Code Review Invariant**: When evaluating staged diffs, the agent MUST inspect and follow `skills/code-review/SKILL.md`.
