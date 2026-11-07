# ADR 0047: Ultra-Lean Command Center Handoff and Prompt Sediment Elimination

## Status
Accepted — Amends and refines [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md) and [ADR 0044](./0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md).

## Context
In [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md) and [ADR 0044](./0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md), we established the Operator Command Center (CC) architecture and Command Center Prompt Exclusivity, concentrating active frontier calculation and downstream handoff generation exclusively in the primary session.

However, the legacy starter prompt generators in `scripts/internal/resolve_ticket.py` (`format_worker_starter_prompt` and `format_evaluation_brief`) generated verbose, 20-line narrative markdown prompt blocks containing hardcoded Indonesian conversational text (*"Saya ingin menyelesaikan tiket berikut..."*, *"Instruksi Pengerjaan:"*, *"Jika ditemukan kerentanan (FAIL)..."*).

Real-world evaluation identified three critical architectural liabilities with this design:
1. **Public Plugin Incompatibility & Language Parochialism**:
   `agy-matt` is engineered as a standalone, public Antigravity plugin for international distribution. Hardcoding language-specific conversational narratives inside core generator scripts makes the plugin parochial and confusing for non-Indonesian developer communities.
2. **Metadata Sediment & Clipboard Fatigue**:
   Echoing multi-line boilerplate across chat transcripts (Target Spec, Delta Spec, Git Diff Range, Attack Surfaces, Task Graph path, and step-by-step rules) produces substantial *metadata sediment*. When switching tabs, human operators experience clipboard friction copying 20-line prompt blocks.
3. **Redundancy Against Autonomous Context Resolution**:
   Downstream skills (`/implement`, `/code-review`, `/security-audit`, `/pr`) are already engineered with autonomous resolution under the *"If on Disk or in Git, Never Ask"* invariant (`[AUTO-01]`, `[AUTO-03]`):
   - The active Git branch automatically resolves the merge-base (`git merge-base main HEAD`).
   - The `.scratch/<feature-slug>/` directory automatically resolves `spec.md`, `task-graph.md`, and issue files.
   - Attack surfaces are automatically discovered from `git diff --name-only`.
   - Re-stating this information in a chat prompt is completely redundant.

---

## Decision

We formally establish the **Ultra-Lean Command Center Handoff Architecture** across the `agy-matt` operating system:

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Operator (Developer)
    participant CC as 🧭 Command Center (Primary Tab)
    participant Disk as 💾 Filesystem (.scratch/ & Git HEAD)
    participant Worker as 🛠️ Fresh Worker / Evaluation Tab

    Note over CC: Implementation Swarm / Milestone Clearance
    CC->>Disk: Ingest task-graph.md & inspect Git HEAD
    CC->>User: Emit Ultra-Lean 1-Line Execution Command (4-Backtick bash)
    
    User->>Worker: Open Fresh Tab on Active Branch & Run 1-Line Command
    Note over Worker: Autonomous Resolution (AUTO-01, AUTO-03):<br/>• Resolves merge-base & diff via git<br/>• Ingests .scratch/<slug>/spec.md & issues<br/>• Executes runbook with --fix auto-remediation
    Worker->>Disk: Commit code & write reports (code-review.md / security-audit.md)
    Worker->>User: Emit 2-Line Confirmation & Return Directive (Recommend-and-Stop)
    
    User->>CC: Report milestone completion ("tiket 1 selesai" / "code review selesai")
    CC->>Disk: Reconcile status & advance lifecycle in task-graph.md
    CC->>User: Emit Next Phase 1-Line Command (/security-audit --fix or /pr)
```

### 1. Hard Prune of Narrative Multi-Line Prompt Sediment
We hard-prune and decommission all multi-line narrative prompt templates in `scripts/internal/resolve_ticket.py`:
- Delete conversational text templates (*"Saya ingin..."*, *"Instruksi Pengerjaan:"*).
- Eliminate dual-maintenance fallback boilerplate.
- The generator functions (`format_worker_starter_prompt` and `format_evaluation_brief`) exclusively return standardized, single-line execution commands.

### 2. Canonical Ultra-Lean 1-Line Command Specifications
The Command Center exclusively emits minimal, copy-pasteable slash commands enclosed in 4-backtick bash code blocks (satisfying Rule 9 *Nested Code Block Fencing Invariant* and enabling 1-click IDE copying):

1. **Active Frontier Implementation Ticket**:
   ````bash
   /implement .scratch/<feature-slug>/issues/01-<slug>.md
   ````
   *(Full explicit path is enforced per `[DASH-02]` to prevent directory collisions).*
2. **Phase 5: Two-Axis Code Review**:
   ````bash
   /code-review --fix
   ````
3. **Phase 6: Semantic Security Audit**:
   ````bash
   /security-audit --fix
   ````
4. **Phase 7: Pull Request & Spec Reconciliation**:
   ````bash
   /pr
   ````

### 3. Pure Autonomous Context Discovery
All fresh worker and evaluation sessions rely strictly on on-disk and Git anchors:
- Git branch name and `git merge-base main HEAD` identify the diff range.
- `.scratch/<feature-slug>/spec.md` identifies target living specification and delta scenarios.
- Filesystem inspection identifies changed attack surface seams.
- Issue tracker files (`issues/*.md`) contain self-contained seams and verification commands under `## Completion Protocol`.

---

## Consequences

### Positive
- **100% Language-Agnostic & Globally Viable**: The plugin handoff mechanism contains zero language-specific conversational text, conforming to universal developer tooling standards.
- **Zero Clipboard Fatigue**: Operators copy exactly 1 line or type it directly in 2 seconds without scrolling or markdown parsing errors.
- **Token Efficiency & Context Hygiene**: Eliminates up to 500 tokens of redundant prompt sediment per phase transition.
- **Zero Instruction Drift**: Eliminates the risk of models hallucinating or misinterpreting conversational chat prompt instructions over official `SKILL.md` runbooks.

### Trade-offs & Migration
- **Test Suite Modernization**: Unit tests in `tests/test_resolve_ticket.py` asserting legacy 20-line narrative strings (`TestFormatEvaluationBrief`) must be migrated to assert the ultra-lean command format.
- **Specification Delta**: A delta specification (`docs/specs/implement/spec.md`) is required to formally document this contract transition under `[BRIEF-01]`, `[BRIEF-02]`, and `[LEAN-EVAL-01]`.
