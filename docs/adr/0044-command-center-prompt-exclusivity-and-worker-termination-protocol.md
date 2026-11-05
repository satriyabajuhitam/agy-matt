# ADR 0044: Command Center Prompt Exclusivity and Worker Termination Protocol

## Status
Accepted — Amends and refines [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md) and [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md).

## Context
In [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md), we established the Operator Command Center (CC) architecture to eliminate monolithic context degradation and prevent worker session drift. However, in practice, fresh worker sessions (`/implement`, `/code-review`, `/security-audit`, and `/pr`) persistently drafted instructions or starter prompts for downstream phases (e.g., `/code-review` instructing the operator to run `/security-audit` or `/pr`, or `/implement` printing the next frontier ticket).

A root-cause diagnostic investigation revealed that this persistent behavioral failure was driven by four conflicting imperatives across code, rules, and scripts:

1. **Direct Runbook Commands in Skill Definitions**:
   - `skills/code-review/SKILL.md` (Step 6.4) explicitly instructed the agent: *"Automatically output minimal, 1-line execution handoff commands directly in chat: 1. Advancing to `/security-audit` ... 2. Advancing to `/pr`"*.
   - `skills/security-audit/SKILL.md` (Step 4 & Example Summary) hardcoded `🎯 **Next Phase**: /pr` into its recommended chat summary.
   - `skills/implement/resources/completion-artifact-template.md` contained `## 4. Next Frontier Actions: Newly Unblocked Tickets...`, and `skills/implement/SKILL.md` mandated emitting the "Lean 3-Line Summary" which contained `🎯 Active Frontier: /implement ...`.
   - `skills/pr/SKILL.md` lacked a formal termination handoff directing the operator back to the Command Center, leading models to introspect the 8-phase SDLC and recommend Phase 8 (`/retro`).
2. **Contradictory Master Behavior Guardrail**:
   `rules/gemini-behavior-guardrails.md` (Line 44) explicitly stated: *"When an evaluation phase completes (`PASS`), the coordinator MUST conclude its turn with **Recommend-and-Stop** and instruct the operator to execute `/pr` in a dedicated clean session"*. This top-level rule directly compelled evaluation agents to recommend downstream phases rather than returning to CC.
3. **CLI Script Stdout Pollution in Worker Terminals**:
   When a worker ran `./scripts/resolve-ticket.sh <id> <sha>`, `resolve_ticket_atomic` invoked `format_operator_handoff`, which printed `/implement <next-ticket>` or the complete starter brief for `/code-review` directly to stdout. Guided by the *"Terminal Output as Ground Truth"* invariant, LLMs echoed this terminal output into the chat response.
4. **Legacy Semantic Ambiguity of "Recommend-and-Stop"**:
   "Recommend-and-Stop" was historically defined as *"recommend the next phase command and stop"*. In a decoupled multi-session architecture, this definition causes worker sessions to overstep their boundaries and usurp the orchestrator role of the Command Center.

---

## Decision

We establish the **Command Center Prompt Exclusivity and Worker Termination Architecture**:

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Bang Ben (Operator)
    participant CC as 🧭 Command Center (Primary Session)
    participant Worker as 🛠️ Fresh Worker / Evaluation Tab
    participant Disk as 💾 Filesystem & Git HEAD

    Note over CC: Phase 1: /grill-with-docs<br/>Phase 2: /to-spec<br/>Phase 3: /to-tickets
    CC->>User: Emits Starter Brief for Ticket / Evaluation Phase
    User->>Worker: Pastes Brief into Fresh Tab
    Worker->>Disk: Executes Ticket / Review / Audit / PR
    
    alt In-Session Remediation (FAIL findings in review/audit)
        Worker->>User: Reports FAIL & recommends in-session /code-review --fix or /security-audit --fix
        User->>Worker: Runs --fix until PASS
    end

    Note over Worker: Upon Clean PASS / Resolution:
    Worker->>User: Concise Confirmation & Direction to Report Back to CC (STOPS)
    Note over Worker: STRICT BAN: Never emit next phase prompt or downstream commands!
    
    User->>CC: "tiket 1 selesai" / "code review selesai (PASS)" / "PR dibuat"
    CC->>Disk: Verifies Git / On-Disk State & Refreshes Task Graph
    CC->>User: Emits Contextual Starter Brief for Next Unblocked Phase
```

### 1. Command Center Prompt Exclusivity
The **Command Center Session** (`/grill-with-docs`, `/to-spec`, `/to-tickets`) holds sole authority to:
1. Parse DAG dependencies and calculate active unblocked frontiers.
2. Evaluate Git diff attack surfaces against Domain A/B threat matrices.
3. Emit copy-pasteable execution starter briefs for downstream phases (`/implement`, `/code-review`, `/security-audit`, `/pr`, `/retro`).

Fresh worker sessions (`/implement`) and evaluation sessions (`/code-review`, `/security-audit`, `/pr`) are **strictly prohibited** from generating downstream phase commands, starter prompts, or calculating subsequent frontiers.

### 2. Standardized Worker Termination Protocol
Upon achieving clean verification, commit, or evaluation `PASS`, worker and evaluation sessions must conclude with a standardized ultra-lean completion summary:
1. **Status Confirmation**: 2–3 lines displaying task identity, commit SHA or verdict, and report path.
2. **Command Center Direction**: An explicit instruction directing the operator to return to the Command Center session to report the outcome.
3. **Immediate Turn Conclusion**: Conclude immediately under **Recommend-and-Stop**.

### 3. Evaluation In-Session Remediation Window
For `/code-review` and `/security-audit`:
- **When findings are present (`verdict: FAIL`)**: The agent is authorized to advise the operator to execute in-session remediation (`/code-review --fix` or `/security-audit --fix`) within the same session tab.
- **When clean or remediated (`verdict: PASS`)**: The remediation window immediately seals. The agent is strictly barred from evaluating subsequent attack surfaces or advancing to `/security-audit`, `/pr`, or `/retro`. The agent MUST instruct the operator to report the `PASS` verdict back to the Command Center.

### 4. Bifurcated Recommend-and-Stop Invariant
The definition of **Recommend-and-Stop** is formally bifurcated by session type in `rules/gemini-behavior-guardrails.md` and `rules/AGENTS.md`:
- **In Command Center Session**: Present the unblocked starter prompt(s) or downstream evaluation brief, then stop.
- **In Worker / Evaluation Sessions**: Confirm local execution/verdict, instruct the operator to return to the Command Center, and stop. Never output subsequent phase prompts.
Line 44 of `rules/gemini-behavior-guardrails.md` is repealed and replaced with this invariant.

### 5. CLI Script Output Sanitization
- `resolve-ticket.sh` / `resolve_ticket_atomic`: When executed in single-ticket resolution mode, suppresses printing downstream `/implement <next>` commands or `/code-review` starter briefs to stdout. Emits only the resolution confirmation banner and report-back directive to Command Center.
- `report-phase.sh` / `format_stop_turn_banner`: The `🛑 STOP TURN` banner explicitly states:
  ```
  🛑 STOP TURN: Phase evaluation complete.
  Verdict: <PASS/FAIL>
  Return to the Command Center (CC) session to report this result.
  Do NOT generate prompts or commands for the next phase in this tab.
  Conclude your turn immediately with Recommend-and-Stop.
  ```

---

## Consequences

### Positive
- **Zero Prompt Bleed**: Fresh worker tabs no longer attempt to orchestrate the SDLC or guess downstream states.
- **Centralized DAG Authority**: All phase routing decisions (including Trigger H attack surface detection) remain anchored in the Command Center holding global context.
- **Elimination of Conflicting Guardrails**: Removes contradictory instructions in `rules/gemini-behavior-guardrails.md` and runbook `SKILL.md` files.

### Negative
- **Manual Round-Trip**: Requires the operator to switch back to the Command Center tab to report review/audit/PR completion. (This is an intentional design trade-off to ensure clean context hygiene across tabs).
