# ADR 0036: Guarded Autonomous Swarm Pipeline & Anti-Tautology Invariants

## Status
Superseded by [ADR 0050-A](./0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md) (originally Accepted; built upon [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) and [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md))

## Context
Following the deprecation of cross-conversation ConnectRPC signaling in [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md), the system restored the Manual Operator-Controlled Main Flow. While manual flow achieved pristine stability, eliminated socket timeouts, and produced consistently high-quality architecture, real-world development of multi-ticket specifications (5–10 tickets) introduced significant human operator fatigue:
1. **The Repetitive Prompt Burden**: The operator must repeatedly copy, paste, and execute `/implement <NN>` commands after every single ticket, wait for verification, and repeat the process through `/code-review`, `/security-audit`, and `/pr`.
2. **The "Blind Auto-Pilot" Pitfall**: An unconstrained autonomous loop presents severe architectural hazards:
   - *Compounding Architectural Drift*: Deviations in early tickets become established gospel for downstream tickets, causing massive divergence from living specifications.
   - *The Illusion of Green (Tautological Tests)*: Agents hallucinating or misunderstanding specifications generate self-referential tests that pass against deviant code, misleading Double-Verification Gates.
   - *Late-Stage Review Shock*: Deferring review until 1,000+ lines of cumulative diff accumulate degrades LLM auditing precision.
   - *Worktree Index & Merge Collisions*: Parallel worktree branching across interdependent domain models causes git merge conflicts that are notoriously error-prone when resolved autonomously.

We require a system that eliminates repetitive operator friction without sacrificing the architectural fidelity, semantic verification, and deterministic safety of the manual flow.

---

## Decision

We formally decide to establish the **Guarded Autonomous Swarm Pipeline** (`/implement-spec`) governed by **Sequential Dependency Draining**, **Anti-Tautology Invariants**, and **Milestone Checkpoints**:

```mermaid
flowchart TD
    subgraph CommandCenter["Command Center Session (/implement-spec)"]
        START["Read Task Graph & Integration Branch<br/>.scratch/<feature-slug>/task-graph.md"] --> CLAIM["1. Claim Next Unblocked Ticket<br/>scripts/claim-ticket.sh"]
        
        subgraph PerTicketSwarm["2. Ephemeral Two-Stage Swarm (invoke_subagent)"]
            CLAIM --> B1["Stage 1: Builder (spec-implementer)<br/>• Fresh Context (0 tokens)<br/>• Enforces // Scenario: [TAG-xx]"]
            B1 --> B2["Stage 2: Active Worker (code-reviewer)<br/>• Fresh Context (0 tokens)<br/>• Break-and-Fix adversarial patch"]
        end
        
        B2 --> DVG["3. Double-Verification Gate<br/>• tsc --noEmit & tests exit 0<br/>• Anti-Tautology Scenario Tag check"]
        
        DVG -->|Fail > 2x| CB1["🚨 Circuit Breaker 1: HALT<br/>Escalate to Operator"]
        DVG -->|Pass exit 0| RES["4. Atomic Resolution & HEAD Commit<br/>scripts/resolve-ticket.sh"]
        RES --> EMIT["5. Lean 2-Line Progress Stream<br/>[N/Total] ✅ Ticket NN resolved (commit sha)"]
        
        EMIT --> REMAIN{"Remaining Unblocked Tickets?"}
        REMAIN -- Yes --> CLAIM
        REMAIN -- No (100% DAG Done) --> CP1{"Checkpoint 1: Post-Implementation Gate<br/>Default: Pause for User Sign-Off<br/>--auto: Advance to Review"}
        
        CP1 --> CR["6. Two-Axis Code Review (/code-review)"]
        CR -->|Blocking Findings| CB2["🚨 Circuit Breaker 2: HALT<br/>Review Findings & Escalate"]
        CR -->|Pass / Clean| SEC{"Trigger H: Attack Surface Changed?"}
        
        SEC -- Yes --> SA["7. Semantic Security Audit (/security-audit)"]
        SEC -- No --> RECON
        SA -->|Pass / Clean| RECON["8. Living Spec Reconciliation<br/>scripts/verify-spec.sh --reconcile"]
        
        RECON --> CP2{"Checkpoint 2: Pre-PR Release Gate<br/>Present Draft PR Proposal & Await Sign-Off"}
        CP2 --> PR["9. Pull Request Creation (/pr)"]
    end
```

### 1. Single-Session In-Band Swarm Architecture
- The entire pipeline executes within a single Command Center conversation session.
- Subagents are dispatched exclusively via Antigravity's native `invoke_subagent` primitive.
- Completely bars cross-conversation ConnectRPC, socket IPC, background network daemons, and multi-tab browser dispatch.

### 2. Sequential Dependency Draining Invariant
- To eliminate Git merge conflicts and worktree index contention, tickets on the active DAG frontier are processed **sequentially directly against the integration branch HEAD**.
- Ticket $N+1$ begins implementation strictly after Ticket $N$ has verified clean exit code 0, executed Double-Verification, and committed its changes to HEAD.
- Guarantees zero stale interface drift and zero manual merge conflict resolution.

### 3. Anti-Tautology Invariant (Spec Scenario Tagging)
- All test files generated or updated during ticket execution **MUST** explicitly include formal Living Specification scenario tags in comment headers or test descriptions:
  ```typescript
  // Scenario: [AUTH-01] Valid credential token generation
  it('generates a valid session token on verified credentials', async () => { ... });
  ```
- The Double-Verification Gate and Stage 2 Active Reviewer reject any ticket where test cases lack traceability to declared Living Spec scenarios, eliminating self-validating test hallucinations.

### 4. Dual-Mode Operation & Milestone Checkpoints
The pipeline provides two distinct execution modes:
- **Cruise Control with Checkpoints (Default `/implement-spec`)**:
  - Drains all DAG tickets (01..N) autonomously.
  - Pauses at **Checkpoint 1 (Post-Implementation Gate)** upon 100% DAG completion, presenting summary diff statistics and awaiting user confirmation before advancing to evaluation phases.
  - Pauses at **Checkpoint 2 (Pre-PR Release Gate)** after code review, security audit, and living spec reconciliation, presenting the PR proposal before executing `gh pr create`.
- **Full Autonomous Mode (`/implement-spec --auto`)**:
  - Executes the full lifecycle from Ticket 01 through code review, security audit, living spec reconciliation, and stops at the final Draft PR creation boundary.
- **Single-Step Escape Hatch (`/implement-spec --step`)**:
  - Preserves manual single-ticket execution for precision debugging.

### 5. Multi-Tier Circuit Breaker Protocol
The pipeline halts execution immediately and surrenders control to the operator under three strict conditions:
1. **Verification Failure Threshold**: Any ticket failing the Double-Verification Gate after 2 consecutive cycles (Stage 1 Builder + Stage 2 Active Worker).
2. **Merge Collision / Dirty Working Tree**: Any unexpected git state collision or untracked conflict.
3. **Blocking Evaluation Findings**: Any `FAIL` verdict in `/code-review` or `/security-audit` containing un-remediated `CRITICAL` or `HIGH` severity findings.

### 6. Lean Progress Stream Invariant
- Conforming to [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md), the primary coordinator is strictly barred from dumping raw compiler traces, Markdown task tables, or Mermaid diagrams into chat transcripts.
- Progress updates are emitted as concise 2-line status notifications with clickable `file://` links.

---

## Consequences

### Positive
- **Zero Human Courier Fatigue**: Operators no longer manually copy and paste 10–15 commands across tabs.
- **Architectural Integrity Preserved**: Anti-Tautology tagging and sequential draining prevent compounding drift and hallucinated green tests.
- **Zero Network IPC Fragility**: 100% resilient within the Antigravity session runtime.
- **High Operator Trust**: Checkpoints ensure the developer retains ultimate authority over code review and branch publication.

### Negative & Trade-offs
- **Sequential Latency**: Processing tickets sequentially takes slightly longer wall-clock time than speculative parallel execution.
  - *Mitigation*: For typical 3–8 ticket DAGs, the time lost in concurrency is completely offset by the elimination of git merge conflict resolution and rebase failures.
