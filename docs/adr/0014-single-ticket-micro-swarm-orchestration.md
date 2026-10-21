# ADR 0014: Single-Ticket Micro-Swarm Orchestration & Two-Stage Delegation

## Status
Accepted

## Context
When developers execute implementation tickets using `/implement`, the primary session previously functioned as a monolithic single-agent worker: reading ticket specifications, executing TDD Red-Green-Refactor loops, running test suites, and performing self-reviews within the single conversation thread.

In practice, this monolithic single-session pattern introduces three critical failure modes:
1. **Context Window Degradation & Rolling Truncation**:
   - Heavy test runner outputs (e.g., hundreds or thousands of lines from full test suites) and iterative code editing rapidly exhaust LLM context limits. Antigravity triggers rolling window truncation (*"This conversation grew too large, so the history before this point may be missing or incomplete"*), causing amnesia of initial ticket acceptance criteria, instruction drift, and accidental plan reopening.
2. **Subjective Self-Review Bias**:
   - When the same agent that wrote the implementation performs code review, it suffers from anchoring bias and fails to evaluate its diff against Fowler code smells and Total TypeScript standards objectively.
3. **Trigger A Inaction**:
   - Existing subagent delegation rules (Trigger A in `rules/subagent-orchestration.md`) strictly focused on multi-ticket DAG swarms (`/implement-spec`), causing the agent to default to single-agent execution whenever given a single ticket.

## Decision

We establish the **Two-Stage Micro-Swarm** pattern as the standard operational model for single-ticket execution under `/implement`:

### 1. Two-Stage Micro-Swarm Architecture (Boost-Imitation Pipeline)
In single-ticket execution, the primary session transitions from a monolithic worker into a **Single-Ticket Orchestrator**, directly imitating Antigravity's high-leverage `/boost` pipeline:
- **Stage 1 (Builder Phase - Layer 0 Worker)**: Dispatches [`agents/spec-implementer.md`](../../agents/spec-implementer.md) via `invoke_subagent` formatted with the 6-field Structured Subagent Brief. The builder subagent executes the vertical slice TDD loop (Red $\rightarrow$ Green $\rightarrow$ Refactor) in the background. It must report completion via `send_message` adhering strictly to the **Skeptical Reporting Protocol** (`> [!WARNING] **Skepticism Disclaimer**` and a 3-tier Verification Record: Deep vs Shallow vs Unverified).
- **Stage 2 (Adversarial Improvement Phase - Active Improvement Worker)**: Rather than a passive read-only review, the orchestrator dispatches an active improvement subagent ([`agents/code-reviewer.md`](../../agents/code-reviewer.md)) supplied with the original ticket and `<prior_attempt>`. The improvement worker is instructed to *understand independently, break the prior attempt, patch defects/smells in-place (`Workspace: "inherit"`), and re-verify the test suite*.
- **Developer Visibility (Milestone Notifications)**: To maintain developer awareness without token bloat, the orchestrator outputs a single-line progress milestone upon each phase transition (e.g., *"Stage 1: Builder executing TDD in background..."* $\rightarrow$ *"Stage 2: Improvement worker auditing & stress-testing..."* $\rightarrow$ *"Stage 3: Running physical double-verification..."*).

### 2. Fast Workspace Mode (`Workspace: "inherit"`)
Unlike multi-ticket parallel swarms in `/implement-spec` which require isolated Git worktrees (`Workspace: "share"`), single-ticket micro-swarms execute serially within a single ticket session. Therefore, subagents operate with:
- **`Workspace: "inherit"`**: Executes directly against the active repository workspace without the disk and setup overhead of `.worktrees/`, branch cloning, or dependency symlinking.
- **Host Sandbox Execution**: Adheres to the host execution protocol, running commands with `BypassSandbox: true` where wildcard globs are restricted.

### 3. The Double-Verification Gate (Anti-False-Green Invariant)
To eliminate the risk of subagent hallucination or false greens:
- After the builder subagent reports completion, the primary orchestrator **must independently execute** the project verification command (`./scripts/verify-build.sh` or `tsc --noEmit && npm test`) in the primary session.
- Only when this physical command exits with status code 0 and the code review passes may the orchestrator declare the ticket resolved and present the completion artifact to the developer.

### 4. Circuit Breaker & Escalation Protocol
- If the builder subagent encounters 2 consecutive test failures or an insurmountable architectural contradiction, it must halt execution immediately (Attack the Premise) and return the failure diagnostic to the primary orchestrator.
- The orchestrator surfaces the issue clearly to the developer rather than looping endlessly.

### 5. Single-Turn Escape Hatch (`--direct`)
For trivial, 1-line edits or minor docstring corrections where subagent dispatch introduces unnecessary overhead, developers may supply the `--direct` flag (`/implement <ticket> --direct`) to execute inline within the primary session.

## Consequences

### Positive
- **Complete Context Protection**: Heavy test runner output and iterative trial-error diffs remain encapsulated inside the subagent, keeping the primary chat window lean, responsive, and immune to rolling truncation.
- **Objective, Unbiased Code Review**: The staged diff is audited by an independent subagent with fresh context, catching type flaws, `any` leaks, and missed acceptance criteria.
- **Mechanical Correctness**: Double-verification guarantees that code committed to the branch is empirically verified with exit code 0.

### Negative
- **IPC Latency Overhead**: Introduces a minor communication delay (~10-20 seconds) for spawning subagents and exchanging completion payloads via `send_message`.
