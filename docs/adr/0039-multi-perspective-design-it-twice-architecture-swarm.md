# ADR 0039: Multi-Perspective 'Design It Twice' Architecture Swarm, On-Disk Contract & Codemod Migration Assessment

## Status
Accepted

## Context
Architectural module design and refactoring under the `/improve-codebase-architecture` skill represent high-leverage activities in autonomous software engineering. John Ousterhout's foundational principle in *A Philosophy of Software Design* emphasizes **"Design It Twice"**: never settle on the first design that comes to mind, as the initial thought is almost always shallow, biased toward familiar patterns, or blind to critical edge cases.

In autonomous agent environments, monolithic architecture reviews suffer from four recurring failure modes:
1. **Premature Convergence & First-Idea Anchoring**: An agent tasked with designing an interface or refactoring a shallow wrapper invariably anchors to the most obvious pattern (typically a thin facade or simple pass-through function), declaring premature victory without exploring competing paradigms.
2. **Context Window Flooding from Exploratory Scans**: Running repository-wide AST scans, inspecting call sites across dozens of files, and generating multiple interface variations inside a single conversation thread consumes 30,000+ tokens rapidly, inducing premature auto-compaction and losing original architectural constraints.
3. **Absence of Adversarial Stress-Testing**: Monolithic proposals lack critical cross-examination. Edge-case failure modes, leaky implementation details, and clumsy call-site ergonomics are only discovered during implementation or code review when rework is costly.
4. **Caller Blast Radius Neglect**: Redesigning a public module boundary frequently alters signatures across many call sites. Without explicit migration planning, downstream implementation workers either stall or resort to fragmented, error-prone manual edits across the codebase.

To eliminate these failure modes, we adapt the Three-Tier Ephemeral Swarm, Adversarial Improvement, and Universal Lean On-Disk Lifecycle paradigms established in [ADR 0031](./0031-three-tier-swarm-and-ephemeral-context-hygiene.md), [ADR 0032](./0032-evaluation-phase-resilience-and-ephemeral-remediation.md), [ADR 0034](./0034-adversarial-spec-auditor-and-seam-verification.md), [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md), and [ADR 0038](./0038-three-stage-ephemeral-bug-isolator-and-falsification-engine.md) into the architecture design and module deepening lifecycle.

---

## Decision

We formally establish the **Multi-Perspective 'Design It Twice' Architecture Swarm**, the **Architecture Workspace Contract (`.scratch/architecture/<module-slug>/`)**, and the **Codemod Migration Assessment Protocol** within `/improve-codebase-architecture`:

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Monolithic Architecture Invariant<br/>- Preserves Lean Context Window (< 15k tokens)"]

    Coord -->|Stage 1: invoke_subagent (Parallel)| D1["Stage 1 Worker A: design-explorer (Variant A)<br/>- Minimalist Deep Module Archetype<br/>- Maximum encapsulation, 1-2 entry points"]
    Coord -->|Stage 1: invoke_subagent (Parallel)| D2["Stage 1 Worker B: design-explorer (Variant B)<br/>- Extensible / Builder Archetype<br/>- Composable pipelines, ports & adapters"]
    Coord -->|Stage 1: invoke_subagent (Parallel)| D3["Stage 1 Worker C: design-explorer (Variant C)<br/>- Common-Path Zero-Config Archetype<br/>- Single-function convenience for 90% callers"]

    D1 & D2 & D3 -->|Proposals to Disk| DiskProposals[".scratch/architecture/<module-slug>/proposals/"]

    Coord -->|Stage 2: Cross-Examination (Fresh Context)| C1["Stage 2 Worker: Adversarial Cross-Critique<br/>- Evaluates Variant A vs Variant B vs Variant C<br/>- Probes edge-case failures, call-site friction, seam leaks"]

    C1 -->|Critiques to Disk| DiskCritiques[".scratch/architecture/<module-slug>/critiques/"]

    Coord -->|Stage 3: Synthesis & Codemod Assessment| S1["Stage 3 Worker: Synthesis & Migration Assessor<br/>- Compiles Cross-Examination Debate Matrix<br/>- Audits caller blast radius via AST queries<br/>- Authors /codemod batch migration plan<br/>- Renders report.html for serve-report.sh"]

    S1 -->|Debate Matrix & Report| DiskSynthesis[".scratch/architecture/<module-slug>/debate-matrix.md<br/>.scratch/architecture/<module-slug>/migration-assessment.md<br/>.scratch/architecture/<module-slug>/report.html"]

    DiskSynthesis --> Gate["Double-Verification Gate<br/>- Validates disk artifacts & TypeScript syntax<br/>- Verifies Ousterhout depth ratio & Deletion Test<br/>- Confirms report preview URL<br/>- Bounded Chat Output (<= 15 lines)"]

    Gate --> Handoff["Operator Decision / Phase Handoff (Recommend-and-Stop)"]
```

### 1. Three-Stage Ephemeral Architecture Swarm Topology
- **Pipeline Coordinator Exclusivity**: The primary conversation session acts strictly as the Pipeline Coordinator. Monolithic interface drafting, ad-hoc caller patching, and inline execution of AST transformations in the primary session are prohibited.
- **Stage 1: Parallel Exploration (Pass 1 - `design-explorer`)**:
  - The coordinator dispatches 2 to 3 ephemeral `design-explorer` subagents concurrently (`Workspace: "inherit"`, `Model: "pro"`).
  - Each worker receives an explicit, contrasting **Archetypal Design Brief**:
    1. *Archetype A (Minimalist Deep Module)*: 1–2 entry points, maximum encapsulation, hides internal state machines and complexity.
    2. *Archetype B (Extensible / Composable Builder)*: Fluent interfaces, composable pipelines, ports and adapters, open for caller extension.
    3. *Archetype C (Common-Path Zero-Config)*: High-level convenience functions with opinionated defaults for 90% of callers, layered over a flexible engine.
  - Workers persist detailed interface proposals to `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`.
- **Stage 2: Adversarial Cross-Examination (Pass 2 - `design-explorer`)**:
  - Ephemeral workers cross-examine rival proposals in clean context windows using the standardized **Subagent Critique Brief**.
  - Probes 3 vulnerability axes:
    1. *Edge-Case Vulnerabilities & Unhandled Failure Modes*.
    2. *Hidden Cognitive Load & Friction at Call Sites*.
    3. *Leaky Abstractions & Seam Fragility*.
  - Workers persist structured critiques to `.scratch/architecture/<module-slug>/critiques/`.
- **Stage 3: Synthesis & Codemod Migration Assessment**:
  - Compiles the **Cross-Examination Debate Matrix** into `.scratch/architecture/<module-slug>/debate-matrix.md`.
  - Audits repository-wide call sites to calculate the **Caller Blast Radius Score**.
  - If $\ge 3$ caller files are impacted, produces an automated AST transformation recipe utilizing [`/codemod`](../../skills/codemod/SKILL.md) (`ts-morph` or TypeScript compiler API) in `migration-assessment.md`.
  - Generates the visual Before/After HTML report (`report.html`) utilizing [`templates/report-template.html`](../../templates/report-template.html) and [`templates/report-tokens.css`](../../templates/report-tokens.css) *(originally served via `scripts/serve-report.sh`, later retired under [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) in favor of native `generative_ui` / HTML Artifacts)*.

### 2. Architecture Workspace Contract (`.scratch/architecture/<module-slug>/`)
In compliance with ADR 0035, all architectural exploration artifacts are persisted exclusively on disk:
- `proposals/`: Standalone markdown files for each variant proposal (`variant-a.md`, `variant-b.md`, `variant-c.md`) containing full TypeScript signatures, call-site examples, hidden complexity descriptions, and Deletion Test evaluations.
- `critiques/`: Rival cross-critiques documenting concrete vulnerabilities and counter-defenses.
- `debate-matrix.md`: Unified multi-dimensional comparison table contrasting all variants across interface surface width, hidden depth, cognitive friction, edge-case resilience, and deletion test leverage.
- `migration-assessment.md`: Enumeration of caller call sites, blast radius calculation, and batch AST codemod migration script.
- `report.html`: Visual Before/After report rendered with Tailwind CSS and Mermaid diagrams.

### 3. Dual Architecture Execution Scopes
- **Scope 1: Survey-First Discovery (`/improve-codebase-architecture`)**:
  - Executes git churn analysis and structural friction audit across the repository.
  - Renders candidate cards in `.scratch/reports/<timestamp>.html` and launches `scripts/serve-report.sh`.
  - Uses `ask_question` to prompt the operator for candidate module selection.
  - Automatically transitions the selected module into the 3-Stage Design It Twice swarm.
- **Scope 2: Targeted Module Deepening (`/improve-codebase-architecture <module-path>`)**:
  - Bypasses repository-wide scanning and immediately executes the 3-Stage Design It Twice swarm on the specified module.
- **Scope 3: `--direct` Escape Hatch**:
  - Single-turn architectural sketch in the primary session for rapid hotfixes or minor internal helper refactoring without spawning background subagents.

### 4. Double-Verification Gate & Bounded Output
- Upon swarm completion, the coordinator executes the Double-Verification Gate:
  1. *Physical Disk Artifact Integrity*: Validates existence of all expected files in `.scratch/architecture/<module-slug>/`.
  2. *TypeScript Interface Validation*: Verifies that proposed interface signatures are syntactically valid TypeScript and strictly adhere to Total TypeScript (zero `any`, boundary schemas).
  3. *Ousterhout Depth Metric & Deletion Test Check*: Verifies that proposals explicitly satisfy the Deletion Test and document depth ratios.
  4. *Preview Server Readiness*: Confirms `report.html` is generated and accessible via `scripts/serve-report.sh`.
- Chat output in the primary session is bounded to a **Lean Summary $\le 15$ lines** with clickable `file://` links and the local preview URL, strictly enforcing **Recommend-and-Stop**.

---

## Consequences

### Positive
- **Guaranteed Design Rigor**: Prevents premature convergence on shallow wrappers by forcing at least two contrasting, adversarially cross-examined interface archetypes before code is written.
- **Preserved Context Hygiene**: Primary session remains clean (< 15,000 tokens) because extensive AST inspections, proposal iterations, and cross-critiques occur in ephemeral subagents and on disk.
- **Automated Caller Migration**: Prescriptive `/codemod` migration planning prevents downstream refactoring breakage and technical debt.
- **Universal Lean On-Disk Compliance**: Conforms strictly to ADR 0035, eliminating UI artifact synchronization drift.

### Trade-offs & Mitigations
- **Subagent Concurrency Overhead**: Dispatching 2-3 parallel design explorers and cross-critique workers consumes subagent executions.
  - *Mitigation*: The `--direct` escape hatch allows instant single-turn sketching for low-risk, internal utility modules.
- **Caller Codemod Generation Complexity**: Generating AST transformation recipes requires TypeScript compiler understanding.
  - *Mitigation*: The `/codemod` skill templates (`templates/codemod/`) provide battle-tested `ts-morph` and native TS boilerplate.
