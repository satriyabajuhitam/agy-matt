# ADR 0023: Single-Hop Subagent Builder & Adaptive Review Gate

## Status
Accepted

## Context
In [ADR 0014](0014-single-ticket-micro-swarm-orchestration.md) and [ADR 0018](0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md), we established the Two-Stage Micro-Swarm and Hybrid Adaptive Pipeline for single-ticket implementation under `/implement`. While this architecture successfully prevented Antigravity's rolling context auto-compaction in the primary session, in practice it introduced significant operational friction:

1. **Severe Latency & Multi-Worker Cold-Start Overhead**:
   Decomposing single tickets into Stage 1A (Red Worker), Stage 1B (Green Worker), and Stage 2 (Active Improvement Worker) introduced up to three sequential subagents per ticket. Each subagent incurred cold-start booting, redundant ticket/spec file re-reading, and IPC round-trip latency (`send_message`), stretching single-ticket turnaround to 10–15+ minutes.
2. **Redundant Review Overhead on Low-Risk Leaf Tickets**:
   Every ticket—even minor, localized, isolated leaf tickets—automatically spawned `code-reviewer` to break and patch in-place, wasting token budgets and execution time on already-verified changes.
3. **Heavy Double-Verification Passes**:
   Running the full project test suite (`./scripts/verify-build.sh`) during the Double-Verification Gate of small, isolated tickets created compounding bottlenecks on large codebases.
4. **Context Shielding Invariant**:
   Direct monolithic execution without subagents (as in Matt Pocock's original Claude Code skill) is not viable in Antigravity because test traces and file edit history quickly trigger auto-compaction, erasing critical inception context and driving amnesia. Therefore, subagent delegation remains mandatory for context shielding, but the pipeline must be lean, autonomous, and fast.

## Decision

We establish the **Single-Hop Subagent Builder & Adaptive Review Gate** pattern as the authoritative standard for single-ticket execution under `/implement`:

### 1. Single-Hop Subagent Builder (Fast-and-Shielded Pipeline)
- Single-ticket execution delegates implementation to a **single `spec-implementer` subagent** (`Workspace: "inherit"`).
- The subagent executes the complete vertical slice TDD loop (Red $\rightarrow$ Green $\rightarrow$ Refactor) and compiler check (`tsc --noEmit`) within its isolated context window.
- Terminal noise, stack traces, and trial-and-error diffs remain encapsulated inside the subagent, ensuring the primary session remains 100% immune to Antigravity auto-compaction.
- The 1A/1B subagent split is retired for single-ticket execution.

### 2. Autonomous Adaptive Review Gate (Zero-Flag Review Routing)
Upon receiving the subagent builder's completion report, the primary Pipeline Coordinator autonomously evaluates three empirical risk signals to determine whether Stage 2 (`code-reviewer`) is required without operator prompting:
- **Fast Path (Default ~80% of tickets)**:
  - If the ticket touches an isolated leaf seam (no public attack surfaces),
  - The builder reports 100% Deep Verification (zero `Unverified` warnings),
  - And verification passed within $\le 2$ internal cycles;
  $\rightarrow$ The Pipeline Coordinator **skips Stage 2** and proceeds directly to Double-Verification and commit (~2-3 minute turnaround).
- **Escalation Path (~20% of tickets)**:
  - The Pipeline Coordinator **automatically dispatches Stage 2 (`code-reviewer`)** if:
    1. *Attack Surface Alert*: The diff touches security boundaries (`/api/**`, `/routes/**`, `'use server'`, `auth.ts`, schema mutations).
    2. *Skeptical Warning*: The builder's 3-tier report flags unverified edge cases or fragile mocks.
    3. *High Fragility*: The builder required $\ge 3$ retry cycles to achieve green status.

### 3. Targeted Seam Verification at Double-Verification Gate
- In the primary session, the Double-Verification Gate executes **Targeted Seam Verification**:
  ```bash
  tsc --noEmit && npm test -- <targeted-test-file>
  ```
- Full repository-wide test suites are reserved for PR creation (`/pr`) and multi-ticket spec finalization (`/implement-spec`).

## Consequences

### Positive
- **Drastic Latency Reduction**: Single-ticket execution drops from 10–15+ minutes down to 2–3 minutes for standard tickets (60–75% speedup).
- **Zero Mental Overhead**: The operator simply runs `/implement <ticket-ref>` without manual flags; the agent autonomously escalates review only when risk is detected.
- **Permanent Context Shielding**: All terminal dumps and code modifications remain inside the subagent, preventing Antigravity auto-compaction.
- **Resource Efficiency**: Eliminates redundant cold-starts and repeated full test suite runs.

### Negative
- Single subagents on exceptionally large tickets ($\ge 5$ scenarios) must manage their own context budget; mitigated by `/to-tickets` Tracer-Bullet Slicing Ceiling ($<3$ scenarios per ticket).
