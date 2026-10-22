# ADR 0018: Hierarchical Subagent Orchestration & Worker Context Hygiene

## Status
Accepted

## Context
In [ADR 0014](0014-single-ticket-micro-swarm-orchestration.md), we established the Two-Stage Micro-Swarm pattern for single-ticket implementation (`/implement`). Under this pattern, the primary conversation session acts as a **Pipeline Coordinator**, delegating implementation to [`agents/spec-implementer.md`](../../agents/spec-implementer.md) (Stage 1 Builder) and [`agents/code-reviewer.md`](../../agents/code-reviewer.md) (Stage 2 Improvement Worker). This successfully shielded the primary session from rolling context truncation.

However, in practice with complex single tickets (tickets with multiple Given/When/Then scenarios, multi-module edits, or subtle runtime edge cases), **the worker subagent itself (`spec-implementer`) experienced severe context window degradation**. The subagent accumulated hundreds of tool calls, verbose test runner traces, and multi-turn trial-and-error edits until Antigravity emitted its context boundary warning (*"The conversation history is getting too large..."*). This triggered rolling truncation inside the worker, leading to instruction drift and amnesia of original ticket acceptance criteria.

Investigation into Google Antigravity's native [`/boost`](https://antigravity.google/docs/boost/) command revealed that Antigravity addresses high-complexity tasks through a **Hierarchical Multi-Agent Tree**:
1. Lead Orchestrators delegate to specialist subagents (Level 1).
2. Level 1 subagents are equipped with subagent orchestration tools (`invoke_subagent` / `EnableSubagentTools`) and recursively delegate bounded, computationally heavy tasks (e.g. bug isolation, deep codebase searches, or targeted spikes) to leaf subagents (Level 2).
3. The leaf subagents absorb the verbose tool execution outputs and return only distilled summaries or patches via `send_message`, shielding the Level 1 worker's context window.

Furthermore, in our prior design, `spec-implementer.md` was physically restricted from spawning subagents because its tool manifest omitted `invoke_subagent`, forcing it to perform all exploratory and diagnostic tasks sequentially in its single context.

## Decision

We establish the **Hybrid Adaptive Pipeline** and **Hierarchical Subagent Orchestration** model as the authoritative standard for single-ticket execution under `/implement`:

### 1. Hybrid Adaptive Pipeline Architecture

Single-ticket execution under `/implement` routes adaptively based on ticket complexity:

```mermaid
flowchart TD
    subgraph Ingestion["Step 1: Ticket Ingestion & Complexity Assessment"]
        Ticket["Ticket Ingestion ([ING-01], [ING-02])"] --> CompCheck{"Complexity Threshold?<br/>(≥3 Given/When/Then scenarios, OR<br/>>2 architectural modules, OR<br/>--split flag present)"}
    end

    subgraph StandardPipeline["Standard 2-Stage Pipeline (Tickets < 3 Scenarios)"]
        CompCheck -- "No (Lightweight)" --> S1["Stage 1: Builder Subagent<br/>(spec-implementer with Subagent Tools)"]
        S1 --> S2["Stage 2: Active Improvement Worker<br/>(code-reviewer, Break-and-Fix)"]
    end

    subgraph DecomposedPipeline["Decomposed Red-Green Pipeline (Tickets ≥ 3 Scenarios)"]
        CompCheck -- "Yes (Complex)" --> S1A["Stage 1A: Test Builder (Red Phase)<br/>(Writes failing public seam test & exits)"]
        S1A -->|Red Report: Test path + failure trace| S1B["Stage 1B: Code Builder (Green Phase)<br/>(Fresh context: Implements code to pass test)"]
        S1B --> S2_D["Stage 2: Active Improvement Worker<br/>(code-reviewer, Break-and-Fix)"]
    end

    subgraph DoubleVerify["Double-Verification Gate"]
        S2 --> DV["Primary Session Physical Double-Verification<br/>(./scripts/verify-build.sh)"]
        S2_D --> DV
        DV --> Commit["Step 5: Completion Artifact & Branch Commit"]
    end
```

1. **Lightweight Tickets (<3 Scenarios, Default)**:
   - Preserves the fast Two-Stage loop: Stage 1 Builder (`spec-implementer`) $\to$ Stage 2 Improvement Worker (`code-reviewer`).
2. **Complex Tickets ($\ge 3$ Scenarios, $>2$ Modules, or `--split`)**:
   - The Pipeline Coordinator automatically decomposes Stage 1 into two decoupled micro-workers with fresh context:
     - **Stage 1A: Test Builder (Red Worker)**: Reads ticket acceptance criteria, writes the failing behavior test at the architectural seam, confirms failure via terminal exit code != 0, and reports back. Its lifetime is $<10\text{k}$ tokens.
     - **Stage 1B: Code Builder (Green Worker)**: Dispatched with a fresh context window containing only the failing test file path and target module seam. It writes the minimal implementation code until the test passes, completely unburdened by test-writing trajectory memory.

### 2. Hierarchical Subagent Delegation & Strict Level-2 Depth Limit

To prevent recursive loops while enabling deep bug isolation:
1. **Tool Whitelisting**: [`agents/spec-implementer.md`](../../agents/spec-implementer.md) is granted `invoke_subagent` in its `tools:` list.
2. **Authorized Sub-Delegation Targets**:
   - `spec-implementer` is authorized to spawn ONLY two specialized subagents:
     - [`agents/bug-diagnoser.md`](../../agents/bug-diagnoser.md): When a test fails for $>1$ cycle or exhibits unexpected runtime panics/flakiness, the worker must dispatch `bug-diagnoser` to isolate the root cause in a clean context rather than thrashing in its own session.
     - [`agents/primary-researcher.md`](../../agents/primary-researcher.md): When external API contracts, library specifications, or broad symbol definitions require verification.
3. **Strict Level-2 Depth Limit**:
   - The delegation tree is strictly bounded to Level 2: `Lead Orchestrator (Level 0) -> Worker Subagent (Level 1) -> Leaf Specialist (Level 2)`.
   - `spec-implementer` is **strictly prohibited** from spawning another `spec-implementer`. Leaf subagents are strictly prohibited from spawning further subagents.

### 3. Terminal Output Hygiene Protocol

Subagents must observe rigorous context budgeting when running build and test tools:
1. **Targeted Test Execution**:
   - Subagents must never run broad project test suites during iterative development.
   - Tests must be executed targeting only the specific scenario or file:
     ```bash
     npm test -- <test-file> -t "<scenario-tag>" --bail 1
     ```
2. **Bounded Log Ingestion**:
   - Long build traces or compilation outputs must be piped or limited to relevant error lines (e.g. `head -n 40` or `grep -E "Error|FAIL"`).
3. **Bounded File Inspection**:
   - Workers must use line-bounded reads (`read_file` with `StartLine`/`EndLine`) when inspecting large files rather than dumping entire files into context.

### 4. Preservation of Core Verification Gates

- **Skeptical Reporting Protocol**: All workers (Stage 1, Stage 1B, and Stage 2) must conclude reports with the Skepticism Disclaimer and 3-Tier Verification Record.
- **Double-Verification Gate**: The primary session must physically execute the full verification suite (`./scripts/verify-build.sh`) before committing or declaring success.

## Consequences

### Positive
- **Total Context Immunity**: Eliminates context window exhaustion and rolling truncation inside worker subagents, even for multi-scenario tickets.
- **Effective Bug Isolation**: Tricky test failures and race conditions are diagnosed by dedicated subagents with clean context, exactly imitating Antigravity's `/boost` architecture.
- **Deterministic Token Conservation**: Terminal output hygiene cuts token consumption per verification cycle by 50–70%.

### Negative
- **Minor Dispatch Overhead**: Complex tickets using the decomposed Red-Green split introduce an additional subagent dispatch turn (~15-20s latency), justified by the prevention of catastrophic failure loops.
