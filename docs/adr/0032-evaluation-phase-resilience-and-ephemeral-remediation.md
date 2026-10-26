# ADR 0032: Evaluation Phase Resilience, Ephemeral Handoff Alignment & Opt-In Remediation

## Status
Accepted

## Context
Following the completion of Tracks 28–31, the `/implement` execution engine achieved high resilience through ephemeral subagent contexts, resilient CLI cascades, bounded verification outputs, and atomic coordinator commit authority. However, an empirical architectural audit of the post-implementation evaluation phases ([`skills/code-review/`](../../skills/code-review/SKILL.md) and [`skills/security-audit/`](../../skills/security-audit/SKILL.md)) revealed four structural gaps:

1. **Consumer Workspace Execution Failures (Exit 127)**:
   In [`skills/security-audit/SKILL.md`](../../skills/security-audit/SKILL.md), phase completion relies on a hardcoded script invocation (`./scripts/report-phase.sh`). When `agy-matt` operates as a workspace-scoped plugin within consumer repositories (under `.agents/plugins/agy-matt/`), this command fails with `Exit 127: No such file or directory`. Furthermore, [`skills/code-review/SKILL.md`](../../skills/code-review/SKILL.md) Step 6 completely omits the `report-phase.sh` invocation, leaving `activePhase` in `.scratch/<feature-slug>/session.json` unsynchronized.
2. **Reviewer Context Saturation**:
   Subagent dispatches in `/code-review` and `/security-audit` utilize free-form inline prompt strings lacking structured enclosures (`Three-Tag Contract`). When reviewing broad diffs, subagents emit massive Markdown transcripts directly to the primary chat orchestrator, violating the Bounded Verification Output Invariant (`[BND-01]`, `[BND-02]`) and accelerating context truncation.
3. **Manual Remediation Burden vs. Airgap Integrity**:
   Under the Strict PR Airgap Invariant (`[AIRGAP-01]`), evaluation phases are strictly evaluative and barred from unapproved code mutations. However, when blocking defects are detected (Critical/High vulnerabilities or hard Standards/Spec failures), operators are forced to perform manual line-by-line code edits and cherry-pick git patches before re-running audits.
4. **Domain Bias in Automated Security Audits**:
   [`skills/security-audit/SKILL.md`](../../skills/security-audit/SKILL.md) Step 1 remains biased toward web patterns (`**/api/**`, `'use server'`), skipping security analysis in repositories centered on developer tooling, plugins, or CLI automation (Domain B attack surfaces codified in [ADR 0028](./0028-dual-domain-attack-surface-matrix-and-routing-transparency.md)).

---

## Decision

We formally decide to harden and optimize `/code-review` and `/security-audit` across four architectural pillars:

```mermaid
flowchart TD
    EVAL["Evaluation Phase Ingestion (/code-review or /security-audit)"] --> SCOPE["1. Dual-Domain Threat & Seam Scoping<br/>(Domain A Web + Domain B Tooling/CLI)"]
    SCOPE --> DISPATCH["2. Three-Tag Ephemeral Subagent Dispatch<br/>(<original_task>, <context_pointers>, <instructions>)"]
    DISPATCH --> BOUNDED["3. Bounded Verification Output Invariant<br/>(Summary Table in Chat + Authoritative Markdown on Disk)"]
    
    BOUNDED --> CHECK{"Any Blocking Violations?"}
    CHECK -->|No / Clean| PASS["4. Resilient Phase Reporting Cascade<br/>([ -f './scripts/report-phase.sh' ] && ... || .agents/plugins/...)<br/>PASS -> Recommend-and-Stop"]
    CHECK -->|Yes & No --fix| FAIL["Report Findings + Remediation Diffs<br/>FAIL -> Recommend-and-Stop"]
    CHECK -->|Yes & --fix Flag| FIX["5. Ephemeral Remediation Worker<br/>(Apply in-place patch + regression tests)"]
    
    FIX --> VEF["Coordinator Double-Verification Gate (tsc & tests exit 0)"]
    VEF --> COMMIT["Atomic Coordinator Fix Commit<br/>fix(review): ... or fix(security): ..."]
    COMMIT --> REPORT_FIX["Resilient Phase Reporting (remediated: true)<br/>Recommend-and-Stop"]
```

### 1. Mandatory Resilient Phase Reporting Cascade
Both `/code-review` (Step 6) and `/security-audit` (Step 5) must conclude by executing the resilient phase reporting cascade:
```bash
[ -f "./scripts/report-phase.sh" ] && ./scripts/report-phase.sh <phase> <verdict> --summary "<summary>" || .agents/plugins/agy-matt/scripts/report-phase.sh <phase> <verdict> --summary "<summary>"
```
This guarantees deterministic execution across root checkouts, standalone consumer plugins, and symlinked developer workspaces while ensuring `.scratch/<feature-slug>/session.json` (`activePhase`) is atomically updated.

### 2. Standardized Three-Tag Subagent Dispatch & Bounded Verification Output
- Reviewer subagents (`code-reviewer` and `security-auditor`) must be dispatched using the Three-Tag Contract:
  - `<original_task>`: Target diff boundaries, commit ranges, or originating spec scenarios.
  - `<context_pointers>`: Relevant file paths, `rules/AGENTS.md` standards, or threat vector definitions.
  - `<instructions>`: Verification instructions and word limits.
- **Bounded Verification Output Invariant (`[BND-01]`, `[BND-02]`)**: Subagents and coordinators must persist exhaustive diff evidence and threat matrices to disk (`<artifact-dir>/code-review-<id>.md` or `.scratch/security/audit-<sha>.md`). Chat transcript output is strictly bounded to a concise verdict summary table ($\le$ 15 lines).

### 3. Opt-In Active Remediation Mode (`--fix`)
To reconcile developer efficiency with the Strict PR Airgap Invariant:
- By default, `/code-review` and `/security-audit` operate in **pure read-only mode** with Recommend-and-Stop.
- When invoked with the explicit `--fix` flag (e.g. `/code-review --fix` or `/security-audit --fix`), the coordinator is authorized to dispatch an **Ephemeral Remediation Worker** (`Workspace: "inherit"`):
  1. The worker applies code patches in-place and creates reproduction/regression tests verifying the remediation.
  2. The primary coordinator executes the Double-Verification Gate (`tsc --noEmit` and relevant test suites exit 0).
  3. The coordinator creates an atomic git commit (`fix(review): ...` or `fix(security): ...`).
  4. The phase is reported via `report-phase.sh` with `remediated: true` and the remediation commit SHA recorded in `session.json`.
  5. The turn concludes immediately under Recommend-and-Stop without drafting PR bodies or creating PRs.

### 4. Dual-Domain Threat Scoping for `/security-audit`
In Step 1 of `/security-audit`, automated attack surface detection is extended to evaluate:
- **Domain A**: Web routes, API endpoints, server actions, client-server component boundaries.
- **Domain B**: CLI automation scripts (`*.sh`, `*.py`), subprocess callers, shell interpolation, temporary file creation, and SQLite query parameterization.

---

## Consequences

### Positive
- **Zero Exit 127 in Consumer Repositories**: Complete resilience when invoked across external workspaces.
- **Context Preservation**: Eliminates chat transcript pollution by strictly enforcing bounded outputs and disk persistence for evaluation reports.
- **High-Velocity Remediation with Airgap Safety**: Developers can opt into automated in-place fixes without sacrificing atomic commit hygiene or violating PR airgaps.
- **Tooling & CLI Security Parity**: Repositories lacking web endpoints receive rigorous semantic security auditing for script and subprocess execution.

### Trade-offs & Mitigations
- **Code Modification in Evaluation Phases**: Introducing `--fix` permits code edits outside `/implement`.
  - *Mitigation*: Remediation requires explicit operator intent via the `--fix` flag. Remediation commits are atomic and isolated, and pull request creation remains strictly barred under `[AIRGAP-01]`.
