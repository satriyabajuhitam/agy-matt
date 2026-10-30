# ADR 0038: Three-Stage Ephemeral Bug Isolator, Falsification Engine & Seam Finding Protocol

## Status
Accepted

## Context
Diagnosing hard bugs, non-deterministic race conditions, and performance regressions under the `/diagnosing-bugs` skill is one of the most cognitively vulnerable activities in autonomous agent development. Root-cause analysis of agent debugging sessions revealed four compounding failure modes:

1. **Premise Anchoring & Amnesia**: Language models frequently anchor to their first intuitive theory (e.g., adding an isolated null check at a leaf call site) rather than discovering the root cause upstream. When a speculative patch fails, the model enters a looping repair cycle, retrying minor variations of the exact same flawed assumption without examining the underlying premise.
2. **Diagnostic Context Saturation**: Executing iterative test runs, injecting ad-hoc debug logs, capturing stack traces, and inspecting multiple files in a single conversation thread rapidly saturates the context window with tens of thousands of ephemeral tokens. This triggers premature platform auto-compaction, erasing the original symptom and prior falsification evidence.
3. **Probe Pollution**: Temporary debug log statements (`console.log`, `print`) inserted during hypothesis testing are frequently forgotten and leaked into candidate commits or pull requests, degrading codebase cleanliness.
4. **Shallow Seam Compromise & Internal Mocking**: When a bug cannot be reproduced at an existing public API or module seam, agents frequently resort to mocking internal private functions or unit testing isolated internals. This produces a passing test that provides false confidence while leaving the user-facing defect active in production.

To resolve these failure modes, we adapt the Three-Tier Ephemeral Swarm and Adversarial Improvement paradigms established in [ADR 0031](./0031-three-tier-swarm-and-ephemeral-context-hygiene.md), [ADR 0032](./0032-evaluation-phase-resilience-and-ephemeral-remediation.md), and [ADR 0034](./0034-adversarial-spec-auditor-and-seam-verification.md) directly into the bug diagnosis and regression lifecycle.

---

## Decision

We formally decide to establish the **Three-Stage Ephemeral Bug Isolator Swarm**, **Diagnostic Workspace Contract**, and **Architectural Seam Finding Protocol** within `/diagnosing-bugs`:

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Monolithic Debugging Invariant<br/>- Preserves Lean Context Window (< 15k tokens)"]

    Coord -->|Stage 1: invoke_subagent| Isolator["Stage 1: Ephemeral Isolator Worker (bug-diagnoser)<br/>- Fresh Context (0 Prior Tokens)<br/>- Workspace: inherit (Physical Disk)<br/>- Builds tight pass/fail loop (< 5s)<br/>- Minimizes to load-bearing elements<br/>- Writes .scratch/diagnostics/<bug-id>/repro.sh"]

    Isolator -->|repro.sh & Minimization Report| Coord

    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| Falsifier["Stage 2: Adversarial Hypothesis & Falsification Worker<br/>- Fresh Context (Three-Tag Contract)<br/>- Formulates 3-5 falsifiable predictions<br/>- Injects tagged probes [DEBUG-xxxx] & records in probes.json<br/>- Executes Attack the Premise Circuit Breaker<br/>- Writes .scratch/diagnostics/<bug-id>/diagnosis.md"]

    Falsifier -->|diagnosis.md & Purged Probes| Coord

    Coord -->|Stage 3: invoke_subagent (Opt-in Fix)| Fixer["Stage 3: Opt-in Regression & Fix Worker<br/>- Fresh Context (Three-Tag Contract)<br/>- Writes permanent regression test at verified public seam<br/>- Applies minimal code fix in-place<br/>- Verifies clean test suite exit code 0"]

    Fixer -->|remediation.patch & Test Commit| Coord

    Coord --> Gate["Double-Verification Gate<br/>- Runs repro.sh & full test suite on HEAD<br/>- Verifies git grep '[DEBUG-' is 0<br/>- Bounded Output (<= 15 lines in chat)"]

    Gate --> Done["Resolution / Handoff Summary"]
```

### 1. Three-Stage Ephemeral Bug Isolator Swarm Topology
- **Pipeline Coordinator Exclusivity**: The primary conversation thread acts strictly as the Pipeline Coordinator. Monolithic debugging, speculative code patching, and inline execution of diagnostic probes in the primary session are prohibited.
- **Stage 1 (Ephemeral Isolator Worker - `bug-diagnoser`)**:
  - Dispatched via `invoke_subagent` (`TypeName: "self"` / `bug-diagnoser`, `Role: "Bug Isolator"`, `Workspace: "inherit"`).
  - Operates in a pristine context window. Focuses exclusively on building a deterministic, fast (< 5s), red-capable pass/fail signal without theorizing about code causes.
  - Minimizes the reproduction to load-bearing elements only.
  - Persists the standalone executable harness to `.scratch/diagnostics/<bug-id>/repro.sh`.
- **Stage 2 (Adversarial Hypothesis & Falsification Worker)**:
  - Dispatched via `invoke_subagent` (`TypeName: "self"`, `Role: "Hypothesis & Falsification Worker"`, `Workspace: "inherit"`) with a **fresh context ID** (0 prior tokens).
  - Ingests state via the standardized **Three-Tag Contract** (`<original_symptom>`, `<repro_command>`, `<instructions>`).
  - Drafts 3 to 5 ranked, falsifiable predictions with explicit observable outcomes before instrumenting code.
  - Inserts uniquely tagged debug probes (`[DEBUG-xxxx]`), records them in `probes.json`, runs `repro.sh`, and validates observed runtime evidence against predictions.
  - Purges all injected probes before concluding stage execution.
- **Stage 3 (Opt-in Regression & Fix Worker)**:
  - Dispatched via `invoke_subagent` (`TypeName: "self"`, `Role: "Regression & Fix Worker"`, `Workspace: "inherit"`).
  - Converts the minimized reproduction into a permanent regression test at the verified public architectural seam.
  - Applies the minimal production code fix in-place, verifying clean compiler (`tsc --noEmit`) and test suite exit code 0.

### 2. Execution Scopes & Direct Bypass
- **Default (Full Lifecycle)**: Dispatches Stage 1 $\rightarrow$ Stage 2 $\rightarrow$ Stage 3 sequentially, locking in the regression guard and resolving the bug end-to-end.
- **`--diagnose-only`**: Concludes after Stage 2 completion. Delivers the verified `repro.sh`, `diagnosis.md`, and proven root cause, empowering the developer to review findings or author the fix manually.
- **`--direct`**: Escape hatch for deterministic, single-turn hotfixes. Executes in the primary session under strict 2-failure circuit breaker rules without spawning background subagents.

### 3. Diagnostic Workspace Contract (`.scratch/diagnostics/<bug-id>/`)
All diagnostic artifacts are isolated on disk under `.scratch/diagnostics/<bug-id>/`:
- `repro.sh`: Executable standalone bash script reproducing the exact failure (exit code 1 on bug, exit code 0 when resolved).
- `diagnosis.md`: Complete diagnostic record containing ranked hypotheses, empirical probe traces, confirmed root cause, and circuit breaker logs.
- `probes.json`: Machine-readable registry tracking every injected `[DEBUG-xxxx]` probe tag, source file path, and line location to ensure 100% mechanical removal.
- `remediation.patch`: Staged or proposed unified diff if patch verification is conducted.

### 4. Attack the Premise Circuit Breaker (2-Failure Invariant)
- If **two consecutive hypothesis predictions or patch attempts fail** against the deterministic regression test command (`exit code != 0`), the circuit breaker trips immediately.
- A third speculative attempt is **STRICTLY PROHIBITED**. The worker must:
  1. Halt code modifications.
  2. Document the unexamined assumption in `<shared_premise>`.
  3. Execute a targeted `<falsification_test>` to empirically test whether the premise holds.
  4. If the premise deadlocks or all hypotheses are exhausted, yield to the Primary Coordinator, which triggers an interactive modal (`ask_question`) requesting operator domain clarification rather than entering an infinite guessing loop.

### 5. Architectural Seam Finding Protocol
- Testing seams must exercise bugs at legitimate public module boundaries.
- If an agent discovers that a bug cannot be reproduced or guarded without mocking internal private functions or breaking encapsulation, the agent **MUST NOT** author a shallow internal test.
- Instead, the worker records an **Architectural Seam Finding** in `.scratch/diagnostics/<bug-id>/seam-finding.md`, and the coordinator recommends handoff to `/improve-codebase-architecture` with **Recommend-and-Stop**.

### 6. Double-Verification Gate & Bounded Output
- Upon worker completion, the Primary Coordinator re-executes `repro.sh` and the full regression test suite on HEAD in the primary terminal (exit code 0).
- The coordinator verifies zero probe remnants via `git grep '[DEBUG-'`.
- Chat output in the primary session is bounded to a **Lean Summary $\le 15$ lines**, keeping the primary conversation context clean and durable across multiple diagnostic runs.

---

## Consequences

### Positive
- **Elimination of Context Bloat**: Primary conversation stays lean (< 15,000 tokens) because iterative probe logs and stack traces are contained in ephemeral subagent contexts and disk logs.
- **Premise Loop Prevention**: The 2-failure circuit breaker mechanically prevents agents from spinning in circles on false assumptions.
- **Zero Probe Pollution**: Dedicated `probes.json` tracking and double-verification regex gates guarantee debug logs never leak into git history.
- **Architectural Seam Integrity**: Hard boundary against shallow mocking ensures architectural debt is surfaced to `/improve-codebase-architecture` rather than swept under the rug.
- **Durable Reproducibility**: The standalone `repro.sh` provides an offline artifact executable by any engineer or CI system.

### Trade-offs & Mitigations
- **Subagent Dispatch Overhead**: Spawning up to 3 ephemeral workers incurs subagent invocation latency.
  - *Mitigation*: The `--direct` flag allows instantaneous hotfixes for trivial bugs, and `--diagnose-only` allows pausing before code edits.
- **Worker Cold Start**: Subsequent stages must inspect `.scratch/diagnostics/<bug-id>/` files.
  - *Mitigation*: The Three-Tag Contract provides exact pointers to `repro.sh` and `diagnosis.md`, enabling immediate targeted reads.
