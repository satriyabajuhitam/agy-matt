# ADR 0022: Full-Cycle Phase Orchestrator & Intelligent Post-Implementation Routing

## Status
Superseded by [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) (originally Accepted)

## Context
In ADR 0021, the Autonomous Report-Back Loop established cross-conversation signaling from worker sessions back to the Command Center upon ticket resolution. When all tickets in a DAG are marked `resolved`, the Command Center previously responded with a simple recommendation: *"Run `/code-review`"*.

This created three ergonomic failure modes:
1. **Context Loss at Phase Boundaries**: The operator switching to a fresh code-review or security-audit session had no ready-made, context-rich prompt. They were required to recall and compose spec references, commit SHAs, seam pointers, and report-back instructions manually — a copy-paste burden that grows with project complexity.
2. **Manual Verdict Routing**: When a code-review or security-audit session finished, the operator had to read the narrative verdict, interpret findings, decide the next phase, compose a new prompt, and open another tab. This is the same courier anti-pattern as pre-ADR 0021 ticket reporting.
3. **Unbounded Fix Loops**: When fixes were needed, there was no structured mechanism to route findings as acceptance criteria into a new worker session, nor to automatically re-trigger the same review phase after fixes were applied.

---

## Decision

We establish the **Full-Cycle Phase Orchestrator** — an extension of the Command Center's role that orchestrates the complete post-implementation pipeline via deterministic Phase Routing State Machine transitions and Structured Session Briefs.

```mermaid
flowchart TD
    ALL_RESOLVED["All Tickets Resolved\n(Disk Re-scan: 100%)"]
    CC_GEN_REVIEW["CC generates\nStructured Session Brief\nfor /code-review"]
    REVIEW_SESSION["Sesi /code-review\n(new tab)"]
    REVIEW_SIGNAL["ConnectRPC Signal:\nStructured Verdict Payload\n(CODE_REVIEW_RESULT)"]
    
    CC_ROUTE{{"CC Phase Router\nverdict?"}}
    
    TRIGGER_H{{"Trigger H:\nAttack surface\nfiles changed?"}}
    
    CC_GEN_AUDIT["CC generates\nStructured Session Brief\nfor /security-audit"]
    AUDIT_SESSION["Sesi /security-audit\n(new tab)"]
    AUDIT_SIGNAL["ConnectRPC Signal:\nStructured Verdict Payload\n(SECURITY_AUDIT_RESULT)"]
    CC_ROUTE_AUDIT{{"CC Phase Router\naudit verdict?"}}

    CC_GEN_FIX["CC generates\nFix Brief → /implement fix\n(new worker tab)"]
    FIX_RESOLVED["Fix committed &\nreported back to CC"]

    CC_GEN_PR["CC generates\nStructured Session Brief\nfor /pr"]
    PR_SESSION["Sesi /pr\n(new tab)"]

    CIRCUIT["🛑 Circuit Breaker\n(>2 fix loops)\nEscalate to operator"]

    ALL_RESOLVED --> CC_GEN_REVIEW
    CC_GEN_REVIEW --> REVIEW_SESSION
    REVIEW_SESSION --> REVIEW_SIGNAL
    REVIEW_SIGNAL --> CC_ROUTE

    CC_ROUTE -- "PASS" --> TRIGGER_H
    CC_ROUTE -- "FAIL" --> CC_GEN_FIX
    CC_GEN_FIX --> FIX_RESOLVED
    FIX_RESOLVED -- "loop count <= 2" --> CC_GEN_REVIEW
    FIX_RESOLVED -- "loop count > 2" --> CIRCUIT

    TRIGGER_H -- "Yes (API/routes/auth changed)" --> CC_GEN_AUDIT
    TRIGGER_H -- "No (internal only)" --> CC_GEN_PR

    CC_GEN_AUDIT --> AUDIT_SESSION
    AUDIT_SESSION --> AUDIT_SIGNAL
    AUDIT_SIGNAL --> CC_ROUTE_AUDIT

    CC_ROUTE_AUDIT -- "PASS" --> CC_GEN_PR
    CC_ROUTE_AUDIT -- "FAIL" --> CC_GEN_FIX
    CC_GEN_PR --> PR_SESSION
```

### 1. Structured Session Brief (Phase Handoff Format)
When the Full-Cycle Phase Orchestrator transitions between phases, it generates a complete, context-rich prompt block in chat — not a 1-line slash command. The brief is ready to copy-paste or open directly in a new tab:

```
/code-review
Spec:       docs/specs/implement/spec.md
Delta:      .scratch/<feature-slug>/spec.md
Commits:    <sha1> <sha2> (branch: <branch-name>)
Seam:       <path/to/seam.md#Section>
Report-Back: agentapi_client.py send <COMMAND_CENTER_CONVERSATION_ID> with payload format below
```

The brief always includes explicit `Report-Back` instructions targeting the Command Center conversation ID sourced from `.scratch/<feature-slug>/session.json`.

### 2. Structured Verdict Payload (Machine-Readable Signal)
Review and audit sessions conclude by dispatching a machine-readable verdict payload to the Command Center via `agentapi_client.py send`:

**Code-Review Verdict:**
```
CODE_REVIEW_RESULT
verdict: PASS | FAIL
axis_standards: PASS | FAIL
axis_spec: PASS | FAIL
findings: <bulleted summary or "none">
commits_reviewed: <sha1> <sha2>
```

**Security Audit Verdict:**
```
SECURITY_AUDIT_RESULT
verdict: PASS | FAIL
critical_findings: <count>
high_findings: <count>
findings: <bulleted summary or "none">
commits_reviewed: <sha1> <sha2>
```

### 3. Phase Routing State Machine (Deterministic Transitions)
The Command Center parses the `verdict:` field of incoming payloads and routes deterministically:

| Received Signal | Verdict | Next Action |
| :--- | :---: | :--- |
| `CODE_REVIEW_RESULT` | `PASS` | Run Trigger H check → emit security-audit or /pr brief |
| `CODE_REVIEW_RESULT` | `FAIL` | Emit Fix Brief → new fix worker session |
| `SECURITY_AUDIT_RESULT` | `PASS` | Emit /pr Structured Session Brief |
| `SECURITY_AUDIT_RESULT` | `FAIL` | Emit Fix Brief → new fix worker session |
| Fix worker reports `resolved` | — | Loop back to the failed review/audit phase (same brief format) |

### 4. Trigger H: Deterministic Security Audit Gate
Security audit is triggered if and only if the committed diff touches known attack surface file patterns:
- `**/api/**`, `**/routes/**`, `**/server/**`
- Files containing `'use server'` or `use client` with auth calls
- Files matching `**/auth/**`, `**/middleware/**`

If no attack surface files are changed (e.g., pure skill/doc/rule changes), the security-audit phase is skipped and CC routes directly to `/pr`.

### 5. Fix Brief (Auto-Generated on FAIL)
When `verdict: FAIL` is received, CC auto-generates a Fix Brief containing:
- The specific `findings` from the verdict payload as Given/When/Then acceptance criteria
- The commit SHAs that failed review as `Context` anchors
- The architectural seam that requires remediation
- The same `Report-Back` ConnectRPC instruction

### 6. Fix Loop Circuit Breaker
The CC tracks a `fix_loop_count` per phase (reset to 0 on phase PASS). If `fix_loop_count > 2` for the same phase:
- CC halts the automated loop
- Emits a human-escalation notification in chat with full diagnostic context
- Awaits explicit operator direction before proceeding

---

## Consequences

### Positive
- **Zero Context Loss at Phase Boundaries**: Every phase session starts with a fully-formed, context-rich brief sourced directly from the Command Center's architectural memory.
- **Zero Manual Verdict Routing**: The operator never needs to interpret review reports and compose next-step prompts.
- **Closed-Loop Quality Assurance**: Fix → review → fix loops run autonomously until quality gates pass.
- **Deterministic Security Gate**: Trigger H eliminates both over-auditing (pure doc changes) and under-auditing (API changes).

### Negative
- **Fix Loop Complexity**: The circuit breaker ceiling (>2 loops) requires careful calibration; too low blocks legitimate iterative fixes, too high risks infinite loops.
- **Verdict Payload Discipline**: All review/audit sessions must strictly adhere to the Structured Verdict Payload format; free-form reports break the parser.
