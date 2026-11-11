# ADR 0048: Explicit Evaluation Phase Readiness and Lifecycle States

## Status
Accepted — Amends and refines [ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md), [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md), [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md), and [ADR 0047](./0047-ultra-lean-command-center-handoff-and-sediment-elimination.md).

## Context
In [ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md) and [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md), we established the Modular Four-Stage Task Graph Cockpit persisted on-disk at `.scratch/<feature-slug>/task-graph.md`. Under the original implementation of scenario `[RES-01]` and `[REFRESH-02]`, when the final ticket in the DAG was marked resolved by `scripts/resolve-ticket.sh`, the lifecycle synchronization logic immediately transitioned:
- Phase 4 (Implementation Swarm): from `🟡 in-progress` to `✅ completed`
- Phase 5 (Two-Axis Code Review): from `⬜ pending` to `🟡 in-progress`

A similar automatic cascade occurred in `scripts/report-phase.sh` when Phase 5 yielded `PASS`, immediately mutating Phase 6 (Security Audit) to `🟡 in-progress`.

### The Problem: False In-Progress State
Real-world usage revealed a glaring operational semantic defect:
1. **Premature Execution Signal**: When the worker tab finishes the final ticket, the worker enforces Recommend-and-Stop per `[EDGE-EXCL-01]`, instructing the operator to return to the Command Center. If the operator inspects `task-graph.md` before returning to CC or before launching `/code-review`, Phase 5 already indicates `🟡 in-progress`.
2. **Operational Deception**: In reality, **zero review subagents or processes are running**. The phase is simply unblocked and awaiting operator dispatch. Labeling it `🟡 in-progress` creates a misleading impression that automated background work is underway.
3. **Missing Intermediate Lifecycle State**: The system previously recognized only three coarse lifecycle states (`⬜ pending`, `🟡 in-progress`, `✅ completed`), conflating *"unblocked and ready for execution"* with *"actively running in an open session"*.

---

## Decision

We formally establish the **Explicit Evaluation Phase Readiness Lifecycle Architecture** across `agy-matt`:

```mermaid
stateDiagram-v2
    [*] --> Phase4_InProgress: All tickets scheduled
    Phase4_InProgress --> Phase4_Completed: Final ticket resolved on HEAD

    state Stage_III_Evaluation {
        Phase4_Completed --> Phase5_Ready: resolve-ticket.sh (100% DAG resolved)
        Phase5_Ready: ⏳ ready-for-review
        Phase5_Ready --> Phase5_InProgress: report-phase.sh code-review --start
        Phase5_InProgress: 🟡 in-progress
        Phase5_InProgress --> Phase5_Completed: report-phase.sh code-review PASS

        Phase5_Completed --> Phase6_Ready: report-phase.sh code-review PASS
        Phase6_Ready: ⏳ ready-for-audit
        Phase6_Ready --> Phase6_InProgress: report-phase.sh security-audit --start
        Phase6_InProgress: 🟡 in-progress
        Phase6_InProgress --> Phase6_Completed: report-phase.sh security-audit PASS (or bypassed)

        Phase6_Completed --> Phase7_Ready: report-phase.sh security-audit PASS
        Phase7_Ready: ⏳ ready-for-pr
        Phase7_Ready --> Phase7_InProgress: /pr started
        Phase7_InProgress: 🟡 in-progress
        Phase7_InProgress --> Phase7_Completed: PR published on GitHub
    }
```

### 1. Explicit Evaluation Phase Readiness States
We introduce dedicated, unambiguous readiness markers in the Layer 1 Lifecycle table of `.scratch/<feature-slug>/task-graph.md`:
- **Phase 5 (Two-Axis Code Review)**: Marked as `⏳ ready-for-review` when Phase 4 reaches 100% ticket resolution (`all_resolved == True`).
- **Phase 6 (Semantic Security Audit)**: Marked as `⏳ ready-for-audit` when Phase 5 records `verdict: PASS`.
- **Phase 7 (Pull Request & Spec Sync)**: Marked as `⏳ ready-for-pr` when Phase 6 records `verdict: PASS` or `bypassed`.

### 2. Phase Start Claim Protocol (`--start`)
To transition a phase from readiness (`⏳ ready-for-<phase>`) to active execution (`🟡 in-progress`), the evaluation runner executes an explicit start claim:
```bash
[ -f "./scripts/report-phase.sh" ] && ./scripts/report-phase.sh <phase> --start || .agents/plugins/agy-matt/scripts/report-phase.sh <phase> --start
```
- **Step 1 Integration**: Embedded into Step 1 of `skills/code-review/SKILL.md` and `skills/security-audit/SKILL.md`.
- **Atomicity**: Updates `.scratch/<feature-slug>/task-graph.md` on disk, converting `⏳ ready-for-<phase>` to `🟡 in-progress` only when the session actually begins evaluation.

### 3. Separation of Session Anchor and Task Graph Semantics
- **`session.json` (`activePhase`)**: Retains canonical phase identifiers (`"code-review"`, `"security-audit"`, `"pr"`). This allows the Command Center to cleanly calculate downstream routing and emit ultra-lean starter commands (`/code-review --fix`).
- **`task-graph.md`**: Displays the operational execution state (`⏳ ready-for-<phase>` until `--start` is called, then `🟡 in-progress`, and finally `✅ completed`).

---

## Consequences

### Positive
- **Elimination of False In-Progress**: The task graph accurately portrays operational reality; phases are never displayed as `in-progress` when idle.
- **Self-Documenting Next Steps**: Anyone inspecting `task-graph.md` immediately understands the pending action (`ready-for-review`, `ready-for-audit`, `ready-for-pr`).
- **Uniform Stage III Lifecycle**: Standardized three-stage transition across all evaluation phases (`ready` $\to$ `in-progress` $\to$ `completed`).

### Trade-offs & Migration
- **CLI Helper Extension**: `scripts/report-phase.sh` and `scripts/internal/report_phase.py` must support the `--start` flag.
- **Dashboard Refresh & Scaffolding Updates**: `scripts/internal/resolve_ticket.py` and `scripts/internal/verify_integrity.py` must render and preserve `⏳ ready-for-<phase>` states.
- **Specification Delta**: Sceanarios `[RES-01]`, `[REFRESH-02]`, and `[REPT-01]` in `docs/specs/implement/spec.md` must be updated via `/to-spec --delta implement`.
- **Test Suite Alignment**: Test cases in `tests/test_resolve_ticket.py` and `tests/test_dual_layer_task_graph.py` asserting legacy immediate `🟡 in-progress` must be updated to verify `⏳ ready-for-review`.
