# ADR 0019: Pre-Flight Ticket Rejection Gate & Zero Pre-Execution Invariant

## Status
Accepted

## Context
In [ADR 0014](0014-single-ticket-micro-swarm-orchestration.md) and [ADR 0018](0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md), we established the Two-Stage Micro-Swarm and Hybrid Adaptive Pipeline patterns for single-ticket implementation (`/implement`). Under this architecture, the primary conversation session acts strictly as a **Pipeline Coordinator**, delegating all implementation, test execution, and code modifications to isolated worker subagents ([`agents/spec-implementer.md`](../../agents/spec-implementer.md)).

However, real-world sessions revealed an operational friction: **the primary orchestrator frequently engaged in extensive reasoning loops, executed broad test suites, and inspected dozens of codebase files prior to spawning the worker subagent**. This premature execution behavior consumed tens of thousands of tokens, repeatedly triggering Antigravity's rolling compaction (`/compact`) inside the primary session *before the subagent was even dispatched*.

Compaction in the primary orchestrator causes catastrophic loss of context:
1. Acceptance scenarios (*Given/When/Then*) are lossily summarized or dropped.
2. Engineering guardrails (zero `any` tolerance, prohibition of internal mocking, boundary schema validation) are forgotten (*instruction drift*).
3. The Structured Brief dispatched to the subagent becomes vague and ungrounded.

### Root Cause Analysis (Upstream vs. Downstream)
A comprehensive audit revealed that this issue stems from two simultaneous shortcomings:
1. **Upstream (Generator — `/to-tickets`)**:
   Tickets were sometimes generated with insufficiently strict execution contracts:
   - `Seam:` referenced only a broad directory (e.g. `src/auth/`) rather than a concrete module export or handler symbol anchor.
   - `Verification:` included broad test commands (such as `npm test` or `./scripts/verify-build.sh`) rather than targeted test commands.
   - Tickets contained too many acceptance scenarios ($\ge 3$ scenarios), causing the model to hesitate and overthink rather than immediately dispatching.
2. **Downstream (Executor — `/implement`)**:
   - `skills/implement/SKILL.md` contained an ambiguous clause (*"Empirical Gate Pre-Flight: resolve empirical ambiguities autonomously through spike tests, /prototype, or direct code inspection"*), which models erroneously interpreted as authorization to run test suites and inspect code directly in the primary session.
   - Lack of an automated ticket validation mechanism (*Ticket Linter/Gate*). When presented with an underspecified ticket, models attempted to compensate by conducting exploratory codebase reads and trial-and-error executions in the primary session.

---

## Decision

We establish a dual-gate defense architecture (**Dual-Gate Architecture: Upstream & Downstream**) to guarantee context hygiene and rapid dispatch in `/implement`:

```mermaid
flowchart TD
    subgraph Upstream["1. Upstream: /to-tickets Quality Hardening"]
        T_GEN["Generate Tickets"] --> T_CHECK{"Targeted Seam, Targeted Test,<br/>& <=2 Scenarios per Ticket?"}
        T_CHECK -- No --> T_REF["Decompose into Tracer-Bullet Slices"]
        T_CHECK -- Yes --> T_EMIT["Emit Ticket with Concrete Metadata"]
    end

    subgraph Downstream["2. Downstream: /implement Pre-Flight Gate"]
        T_EMIT --> I_INGEST["/implement <NN> Ingestion"]
        I_INGEST --> REJ_GATE{"Pre-Flight Ticket Rejection Gate<br/>- Context line anchors present?<br/>- Concrete file/symbol Seam?<br/>- Targeted Verification command?<br/>- Given/When/Then scenarios present?"}
        REJ_GATE -- "Fail (Ambiguous/Incomplete)" --> HALT["🛑 HALT & REJECT<br/>Instruct user to run /to-tickets"]
        REJ_GATE -- "Pass (Concrete Contract)" --> ZERO_INV["Zero Primary Session Pre-Execution Invariant<br/>(Bans run_command & file reads >2)"]
        ZERO_INV --> DISPATCH["⚡ Turn 1/2: Silent Dispatch via invoke_subagent"]
        DISPATCH --> STANDBY["Standby (Context < 5k tokens)"]
    end
```

### 1. Upstream: Strict Standardization of Ticket Generator (`/to-tickets`)
The ticket generator in [`skills/to-tickets/SKILL.md`](../../skills/to-tickets/SKILL.md) MUST enforce 3 invariants:
1. **Concrete Seam Anchor**: The `Seam:` key MUST specify a concrete file path and target export or function symbol (e.g. `src/auth/token-validator.ts#validateToken`), strictly prohibiting broad directories.
2. **Targeted Verification Command**: The `Verification:` key MUST declare a targeted test execution command isolating the specific scenario or file (e.g. `npm test -- tests/auth.test.ts -t "valid token" --bail 1`), prohibiting unbounded global test suites.
3. **Tracer-Bullet Slicing Ceiling**: Each ticket is strictly bounded to at most **1–2 Given/When/Then scenarios**. If a feature requires $\ge 3$ scenarios, `to-tickets` MUST decompose it into separate sequential tickets.

### 2. Downstream: Pre-Flight Ticket Rejection Gate in `/implement`
Before commencing any execution, `/implement` deterministically validates ticket contracts:
- If a ticket lacks any of the 4 execution metadata contracts (`Context` with `#Lxx` line anchors, concrete `Seam`, targeted `Verification`, `Guardrails`), or lacks `Given/When/Then` scenarios:
  - **HALT & REJECT**: `/implement` is strictly prohibited from heuristic guessing or conducting exploratory codebase reads.
  - The primary session immediately halts with a structured rejection diagnostic, directing the operator to regenerate the ticket via `/to-tickets`.

### 3. Downstream: Zero Primary Session Pre-Execution Invariant
Enforced unconditionally on the `/implement` orchestrator session:
1. **Prohibition of Terminal Test Runners**: The primary session is strictly barred from calling `run_command` to execute test runners, compilers, linters, or build scripts prior to spawning the subagent.
2. **Bounded File Reading**: The primary session is restricted to reading at most **two files**: the assigned ticket Markdown file and the anchored specification line range (`read_file` with `StartLine`/`EndLine`). Reading codebase implementation files in the primary session is strictly forbidden.
3. **Turn Dispatch Mandate**: The `invoke_subagent` tool MUST be called on Turn 1 or Turn 2 after ticket ingestion, followed by silent standby.

---

## Consequences

### Positive
- **Total Elimination of Primary Session Auto-Compaction**: Pre-dispatch sessions are guaranteed to consume $<5,000$ tokens with minimal reasoning overhead.
- **Preserved Scenario Integrity**: Given/When/Then scenarios and engineering guardrails reach the subagent intact without lossy compression.
- **Fail-Fast Ergonomics**: Poorly specified tickets fail within 1 second at the gate, eliminating token waste and blind exploration loops.

### Negative
- **Zero Tolerance for Ad-Hoc Tickets**: Hand-crafted tickets failing to adhere to the required execution contracts will be immediately rejected by `/implement`, requiring developers to run the formal `/to-tickets` flow.
