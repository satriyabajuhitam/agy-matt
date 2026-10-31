---
name: improve-codebase-architecture
description: >-
  Scan a codebase for deepening opportunities, present candidates as a visual HTML report,
  and grill through selected refactors. Turns shallow modules into deep modules for testability
  and AI-navigability.
  Use when scanning a codebase for deepening opportunities, refactoring shallow modules, or generating visual architecture reports.
---

# Improve Codebase Architecture (Antigravity Edition)

Surface architectural friction and propose **deepening opportunities**: structural refactorings that consolidate shallow, fragmented layers into deep, high-leverage modules.

The primary objectives are **testability** (testing observable behavior at stable public interfaces) and **AI-navigability** (ensuring coding agents can reason about and modify features without jumping across a dozen shallow wrappers).

---

## Core Invariants

### 1. Strict Design Vocabulary Enforcement
All proposals, report cards, and discussions MUST adhere strictly to the design terminology defined in [VOCABULARY.md](references/VOCABULARY.md):
- Use **`module`**, **`interface`**, **`depth`**, **`seam`**, **`adapter`**, **`leverage`**, and **`locality`**.
- **Never substitute**: "component" or "service" for *module*; "API" or "signature" for *interface*; "boundary" for *seam*; or "clean code / maintainability" for *leverage / locality*.
- Match domain terms exactly to `GLOSSARY.md`.

### 2. Respect Existing ADRs
Inspect `docs/adr/` before proposing any architectural shift.
- Never re-litigate settled decisions unless recent commit churn proves the existing ADR is actively causing friction.
- If a candidate contradicts an ADR, explicitly flag it: *"Contradicts ADR-0004, but worth reopening because..."*.

### 3. Deletion Test as the Quality Filter
Apply the **deletion test** to every candidate module:
> *"If we delete this wrapper or intermediate layer, does complexity concentrate into a cohesive, testable module, or does it merely disperse into chaos?"*
If deleting it concentrates complexity cleanly behind a simple interface, it is a shallow module that should be deepened.

### 4. Separate Presentation from Interface Design
**Do not propose concrete code interfaces in the initial report.**
The report surfaces architectural pain points and candidates. Specific interface design occurs only after the developer selects a candidate and enters the [Grilling Loop](#phase-3-grilling-loop).

---

## The 3-Phase Execution Workflow

```mermaid
flowchart TD
    P1["Phase 1: Explore & Scoping<br/>(Git churn hotspots, GLOSSARY.md, ADRs, Deletion Test)"] --> P2["Phase 2: Visual HTML Report<br/>(Generate Before/After cards, badges, Mermaid diagrams)"]
    P2 --> P3["Candidate Selection<br/>(Interactive selection via ask_question)"]
    P3 --> P4["Phase 3: Grilling Loop<br/>(Call /grilling, update GLOSSARY.md, offer ADRs)"]
    P4 --> S1["Stage 1: Parallel Exploration<br/>(Dispatch 2-3 ephemeral design-explorer subagents [SWARM-01])"]
    S1 --> S2["Stage 2: Adversarial Cross-Examination<br/>(Cross-examine rival variants in fresh context [SWARM-02])"]
    S2 --> S3["Stage 3: Synthesis & Codemod Assessment<br/>(Debate matrix, optimal hybrid, /codemod recipe)"]
```

---

## Phase 1: Explore & Scoping

The `/improve-codebase-architecture` skill supports three distinct operational execution scopes depending on invocation parameters:

### Scope 1: Survey-First Discovery (`/improve-codebase-architecture`) ([SCOPE-01])
When invoked without path arguments, the engine performs whole-repository discovery:
1. **Empirical Churn Analysis ([SCOPE-01])**:
   - Walks back recent commit history to identify churn hotspots across the last 50 commits:
     ```bash
     git log --format=format: --name-only -n 50 | sort | uniq -c | sort -nr | head -n 15
     ```
2. **Sparse Commit Fallback Mode ([EDGE-SCOPE-02])**:
   - When executed in a newly initialized repository or shallow git clone (`--depth 1`) containing fewer than 5 commits, the churn analyzer detects insufficient commit history (< 5 commits) without crashing.
   - The engine automatically falls back from churn-based hotspot ranking to structural AST complexity scanning across public exported interfaces.
   - The coordinator informs the operator of the fallback mode in the survey summary report.
3. **Organic Friction Audit**:
   - Audits hotspot files for scattered understanding (4+ small files), shallow surfaces, lost locality, and leaking or unreachable seams.
   - Reads `GLOSSARY.md` and checks existing ADRs in `docs/adr/`.
4. **Visual Candidate Cards & Preview Server**:
   - Generates visual candidate cards in `.scratch/reports/<timestamp>.html` and launches `scripts/serve-report.sh`.
5. **Interactive Candidate Selection**:
   - Prompts the operator for candidate module selection via `ask_question`.
   - Upon operator selection, the engine automatically transitions the chosen module into the 3-Stage Design It Twice swarm under `.scratch/architecture/<selected-module-slug>/`.
6. **Survey Candidate Rejection & ADR Recording Offer ([EDGE-SCOPE-01])**:
   - When the operator rejects the deepening candidates with a load-bearing architectural reason (e.g. external regulatory constraint or upcoming upstream deprecation), the coordinator records the rejection rationale.
   - The coordinator offers to capture the decision as an ADR in `docs/adr/` via `ask_question` to prevent future reviews from re-suggesting the rejected pattern.

### Scope 2: Targeted Module Deepening (`/improve-codebase-architecture <module-path>`) ([SCOPE-02])
When invoked with an explicit module path (e.g. `/improve-codebase-architecture src/auth/token-service.ts`):
1. **Module Path Validation ([ERR-SCOPE-01])**:
   - If `<module-path>` does not exist on disk or resolves to an invalid target, the path validator intercepts the command with exit code 1.
   - The coordinator emits an actionable error message indicating the file was not found, and halts immediately; no subagents or architecture scratch directories are spawned.
2. **Survey Bypass ([SCOPE-02])**:
   - The engine completely bypasses repository-wide git churn analysis and initial survey report generation.
3. **Workspace Initialization & Direct Swarm Launch ([SCOPE-02])**:
   - The engine immediately initializes `.scratch/architecture/<module-slug>/` with `proposals/` and `critiques/` subdirectories.
   - The coordinator directly launches the 3-Stage Design It Twice swarm targeting the specified module seam.

### Scope 3: Single-Turn Direct Escape Hatch (`/improve-codebase-architecture --direct <module-path>`) ([SCOPE-03])
For minor internal helper or low-risk utility refactoring:
1. **Single-Turn Primary Session Sketch ([SCOPE-03])**:
   - When invoked with `--direct <module-path>`, the coordinator is permitted to sketch an improved deep interface directly in the primary session in a single turn without spawning background subagents.
2. **Standard & Deletion Test Verification**:
   - The coordinator verifies the proposal against Total TypeScript standards (zero `any`, boundary schemas) and the Deletion Test.
   - Presents the interface sketch and concludes turn with **Recommend-and-Stop**.
3. **Argument Validation & Conflicting Flag Handling ([ERR-SCOPE-02])**:
   - If `--direct` is passed without specifying a target `<module-path>` or combined with conflicting arguments (e.g. multiple paths or survey mode), the argument validator rejects the command with exit code 1.
   - The coordinator emits precise syntax usage showing that `--direct requires a concrete file path` (e.g. `/improve-codebase-architecture --direct <module-path>`), and halts prior to initiating churn analysis or directory creation.

---

## Phase 2: Present Candidates as a Visual HTML Report

Generate a standalone HTML report combining **Tailwind CSS**, **Mermaid.js**, and authoritative design tokens (see [HTML-REPORT.md](references/HTML-REPORT.md), [report-template.html](../../templates/report-template.html), and [report-tokens.css](../../templates/report-tokens.css)):

1. **Scaffold the Report**:
   - Use [`templates/report-template.html`](../../templates/report-template.html) as the base markup structure.
   - Embed semantic design tokens from [`templates/report-tokens.css`](../../templates/report-tokens.css) (supporting automatic light/dark theme adaptation).
2. **Save Location**:
   - Save the rendered report to `.scratch/reports/<timestamp>-<slug>.html` (e.g., `.scratch/reports/20261017-auth-deepening.html`).
3. **Launch Preview Server & Present Link**:
   - Launch the report using the zero-dependency preview server:
     ```bash
     ./scripts/serve-report.sh .scratch/reports/<timestamp>-<slug>.html
     ```
   - Present the live, clickable terminal URL to the user (e.g. `http://localhost:4173/<timestamp>-<slug>.html` or LAN IP on WSL2).
   - Alternatively, render an interactive inline Antigravity Markdown / HTML Artifact for quick in-editor inspection.

### Candidate Card Requirements
Every candidate card must include:
1. **Title**: Action-oriented headline naming the deepening (e.g., *"Consolidate the Order Intake Pipeline"*).
2. **Badges**:
   - Recommendation strength: `Strong` (emerald), `Worth exploring` (amber), or `Speculative` (slate).
   - Architectural category: `in-process`, `local-substitutable`, `ports & adapters`, or `mock`.
3. **Files**: Explicit list of files involved (`font-mono text-xs`).
4. **Before / After Diagram**: Side-by-side visual comparison (Mermaid graph, call-graph collapse, or cross-section).
5. **Problem**: Exactly one clear sentence describing the current friction.
6. **Solution**: Exactly one clear sentence describing what structural consolidation occurs.
7. **Wins**: Concise bullet points ($\le 6$ words each) phrased in design vocabulary (*"locality: bugs concentrate in one module"*, *"tests hit one stable interface"*, *"deletes 4 shallow wrappers"*).
8. **ADR Callout** (if applicable): Warning note explaining why an existing ADR is worth revisiting.

End the report with a **Top Recommendation** card naming the highest-leverage candidate.

Present the candidates and ask the user:
> *"Which of these architecture candidates would you like to explore?"*

---

## Phase 3: Grilling Loop

Once the developer selects a candidate:
1. **Invoke `/grilling`**:
   - Explore constraints, dependencies, state lifetimes, and failure modes.
   - Clarify what sits behind the deepened seam and which tests will survive.
2. **Inline Domain Updates**:
   - If the deepened module introduces or refines a domain concept, update `GLOSSARY.md` immediately.
3. **Offer ADR on Rejection**:
   - If the user rejects the candidate with a load-bearing reason (e.g. *"Our compliance model requires separate deployment units"*), offer to record it:
     > *"Want me to record this as an ADR so future architecture reviews don't re-suggest it?"*
4. **Design the Interface Twice via Ephemeral Swarm ([SWARM-01])**:
   - Instead of monolithic interface drafting in the primary session, launch the [Three-Stage Ephemeral Architecture Swarm Pipeline](#three-stage-ephemeral-architecture-swarm-pipeline) using parallel `design-explorer` subagents to explore contrasting archetypes and adversarial cross-critiques.
5. **Caller Blast Radius Scoring & Prescriptive Codemod Recipe Engine ([MOD-01], [MOD-02])**:
   - In Stage 3, audit existing caller references across the codebase via AST query or symbol search identifying all import statements and call sites invoking the prior module interface ([MOD-01]).
   - Enumerate affected file paths, line numbers, and invocation signatures, and calculate the Caller Blast Radius Score defined by the count of distinct caller files and total invocation sites ([MOD-01]).
   - Persist findings in `.scratch/architecture/<module-slug>/migration-assessment.md`.
   - If the Caller Blast Radius Score indicates 3 or more caller files ($\ge 3$) are impacted, author a deterministic AST transformation script (using `ts-morph` or the TypeScript compiler API) conforming to the [`/codemod`](../codemod/SKILL.md) skill specification ([MOD-02]).
   - The codemod script includes a 3-step auto-rollback safety gate: clean git status check prior to transform (`git status --porcelain`), AST migration execution, and automatic rollback (`git checkout -- .`) if compiler checks fail (`tsc --noEmit`) ([MOD-02]).
   - Stage 3 embeds the runnable codemod recipe into `.scratch/architecture/<module-slug>/migration-assessment.md`.

---

## Three-Stage Ephemeral Architecture Swarm Pipeline

When deepening a module boundary—either selected from Phase 3 candidate selection or directly targeted via `/improve-codebase-architecture <module-path>`—the coordinator executes the **Three-Stage Ephemeral Architecture Swarm Pipeline** to ensure rigorous exploration under John Ousterhout's *Design It Twice* principle without context window bloating.

### Step 1: Transition to Pipeline Coordinator Persona ([SWARM-01])
1. The primary conversation session transitions strictly to the **Pipeline Coordinator** persona.
2. **Zero Monolithic Architecture Invariant**: Monolithic interface drafting, speculative code sketches, ad-hoc caller patching, and inline execution of AST transformations directly in the primary conversation are strictly prohibited. The coordinator is strictly barred from drafting concrete TypeScript interface signatures or module implementations directly in the primary session.
3. The primary chat session context window remains lean (< 15,000 tokens), preventing Antigravity auto-compaction amnesia during complex architectural deliberations.

### Workspace Lifecycle Safety & Concurrency Protections ([ERR-DISK-01], [ERR-DISK-03])
Prior to Stage 1 dispatch, the workspace lifecycle guarantees deterministic isolation and collision prevention on disk:
1. **Clean Stale Cache Eviction ([ERR-DISK-01])**:
   - When a new architecture swarm initializes for `<module-slug>`, `init_architecture_workspace` evicts all prior aborted or completed run artifacts from `.scratch/architecture/<module-slug>/` (stale proposals, critiques, debate matrices, and HTML reports) before Stage 1 workers are spawned.
   - Ensures no residual proposal files leak into current cross-examination critiques.
   - Initialization logs clean eviction of prior artifacts transparently.
2. **Concurrency Lock & Collision Prevention ([ERR-DISK-03])**:
   - The engine enforces mutual exclusion via `.scratch/architecture/<module-slug>/.lock` holding the active process PID, timestamp, and TTL.
   - `validate_workspace_concurrency` verifies whether an active PID or unexpired lock timestamp currently holds the module slug.
   - Concurrent swarm invocations targeting the identical module slug are rejected immediately with exit code 1 and a concurrency conflict notice, safeguarding active swarm files from corruption or overwrite.
   - Stale locks (defunct PID and expired timestamp) are safely reclaimed.

### Step 2: Stage 1 — Ephemeral Multi-Archetype Generation ([SWARM-01])
1. The coordinator dispatches 2 to 3 ephemeral `design-explorer` subagents concurrently via `invoke_subagent`:
   - **TypeName**: `"design-explorer"`
   - **Role**: `"Architectural Design Explorer"`
   - **Workspace**: `"inherit"`
   - **Model**: `"pro"`
2. **Contrasting Archetypal Design Briefs**: Each worker receives an explicit, contrasting Archetypal Design Brief:
   - **Variant A (Minimalist Deep Module)**: 1–2 entry points, maximum encapsulation, hides internal state machines, coordination, and private complexity behind a simple seam.
   - **Variant B (Extensible Builder / Composable Pipeline)**: Fluent builders, composable stages, pluggable middleware, and ports & adapters open for caller extension while maintaining cohesive depth.
   - **Variant C (Common-Path Zero-Config)**: Single-function convenience entry point with sensible opinionated defaults for 90% of callers, layered cleanly over an underlying deep engine.
3. **Independent Exploration**: Each worker operates in a pristine context window (0 prior tokens) and independently explores the problem space without seeing rival briefs.
4. **Disk-Only Proposal Persistence**: Each worker writes its complete self-contained 5-section proposal directly to disk at `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`.

### Step 3: Stage 2 — Adversarial Cross-Examination & Ephemeral Context Isolation ([SWARM-01], [SWARM-02], [SWARM-03], [EPHM-02])
1. Upon Stage 1 completion, the coordinator advances to Stage 2 by dispatching fresh `design-explorer` subagents:
   - **TypeName**: `"design-explorer"`
   - **Role**: `"Architectural Design Explorer"`
   - **Workspace**: `"inherit"`
   - **Model**: `"pro"`
   - Operates with clean context windows (0 prior tokens).
2. **Prohibition of Cross-Stage Subagent Conversation Reuse ([ERR-SWARM-03], [EPHM-02])**:
   - Subagent conversation IDs from Stage 1 are strictly prohibited from being reused via `send_message` in subsequent stages.
   - The coordinator MUST spawn fresh subagent instances via `invoke_subagent` with clean conversation IDs.
   - Attempting to reuse conversation IDs across stages violates `[EPHM-02]` and is intercepted by the workspace validator.
3. **Adversarial Cross-Critique Dispatch ([SWARM-03])**:
   - The coordinator cross-dispatches rival proposals to fresh subagents using the standardized Subagent Critique Brief.
   - Each worker audits rival designs against three vulnerability axes:
     1. *Edge-Case Failure Modes (Edge-Case Vulnerabilities & Unhandled Failure Modes)*: Boundary conditions, concurrency, or state conflicts where the rival interface breaks or requires clumsy caller workarounds.
     2. *Call-Site Cognitive Friction (Hidden Cognitive Load & Friction at Call Sites)*: Excessive boilerplate, awkward parameter shapes, steep mental models, or missing autocomplete guidance.
     3. *Leaky Abstractions & Seam Fragility*: Internal implementation details or state machines leaking across the boundary.
   - Each worker evaluates rival designs against the Deletion Test and Two-Adapter Law.
   - Workers persist structured critique markdown files directly to `.scratch/architecture/<module-slug>/critiques/`.

### Step 4: Stage 3 — Synthesis & Codemod Migration Assessment ([SWARM-02], [SWARM-04], [MOD-01], [MOD-02])
1. The coordinator dispatches a fresh Stage 3 subagent instance with clean context window (0 prior tokens):
   - **TypeName**: `"design-explorer"`
   - **Role**: `"Architecture Synthesis & Migration Assessor"`
   - **Workspace**: `"inherit"`
   - **Model**: `"pro"`
2. **Debate Matrix Compilation ([SWARM-04])**:
   - Compiles the Cross-Examination Debate Matrix contrasting all variants across interface surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses into `.scratch/architecture/<module-slug>/debate-matrix.md`.
3. **Optimal Hybrid Design Synthesis ([SWARM-04])**:
   - Synthesizes an opinionated optimal hybrid design capturing the strengths of multiple archetypes (such as a Common-Path convenience entry point layered over a Minimalist deep core).
4. **Caller Blast Radius Scoring & Call-Site Enumeration ([MOD-01])**:
   - Audits existing caller references across the codebase via AST query or symbol search identifying all import statements and call sites invoking the prior module interface.
   - Enumerate affected file paths, line numbers, and invocation signatures.
   - Calculate the Caller Blast Radius Score defined by the count of distinct caller files and total invocation sites.
   - Records the findings in `.scratch/architecture/<module-slug>/migration-assessment.md`.
5. **Prescriptive Codemod Recipe Generation with Auto-Rollback Safety Gate ([MOD-02])**:
   - If the Caller Blast Radius Score indicates 3 or more caller files ($\ge 3$) are impacted by the redesigned seam, generates a deterministic AST transformation script (using `ts-morph` or the TypeScript compiler API) conforming to the [`/codemod`](../codemod/SKILL.md) skill specification.
   - The codemod script includes a 3-step auto-rollback safety gate:
     1. Clean git status check prior to transform (`git status --porcelain`).
     2. AST migration execution (`ts-morph` or TypeScript compiler API).
     3. Automatic rollback (`git checkout -- .`) if compiler checks fail (`tsc --noEmit`).
   - Stage 3 embeds the runnable codemod recipe into `.scratch/architecture/<module-slug>/migration-assessment.md`.
6. **Visual HTML Report Generation ([SWARM-04])**:
   - Renders the visual Before/After HTML report (`report.html`) into `.scratch/architecture/<module-slug>/report.html` utilizing `templates/report-template.html` and `templates/report-tokens.css` for preview via `scripts/serve-report.sh`.

### Step 5: Double-Verification Gate & Cockpit Presentation ([GATE-01], [GATE-02], [ERR-GATE-01], [ERR-GATE-02], [ERR-GATE-03], [EDGE-GATE-01])

Prior to presenting findings or recommendations to the operator, the Pipeline Coordinator executes the deterministic **4-Tier Double-Verification Gate** via `scripts/internal/verify_architecture_workspace.py --verify-gate`:

1. **Tier 1: Physical Workspace Artifacts ([GATE-01], [ERR-GATE-02], [EDGE-GATE-01])**:
   - Mechanically asserts existence and non-zero size of all required workspace files on disk:
     - `proposals/variant-[a|b|c].md` (`proposals/variant-a.md`, `proposals/variant-b.md`, `proposals/variant-c.md`)
     - `critiques/` directory containing structured critique markdown files
     - `debate-matrix.md`
     - `migration-assessment.md`
     - `report.html`
   - If any required file is missing or 0 bytes, the gate halts with exit code 1 (`[ERR-GATE-02]`).
   - If `report.html` is 0 bytes or truncated before closing `</html>` root tag, the verification gate halts with exit code 1 and returns a prescriptive error to re-render `report.html` from templates (`[EDGE-GATE-01]`).

2. **Tier 2: TypeScript Interface Integrity & Total TypeScript Standards ([GATE-01], [ERR-GATE-01])**:
   - Validates that all proposed TypeScript interfaces contain valid syntax, zero unannotated `any`, explicit boundary schemas, and discriminated error unions.
   - Rejects blind type assertions (`as unknown as T` or unvalidated casts).
   - If syntactic or typing violations are detected, halts with exit code 1, emitting specific syntactic or architectural violation details (`[ERR-GATE-01]`).

3. **Tier 3: Ousterhout Depth Ratio & Deletion Test Metrics ([GATE-01], [ERR-GATE-01])**:
   - Verifies that proposals explicitly document the Ousterhout depth ratio, quantifying interface simplicity vs internal depth.
   - Verifies that proposals pass the Deletion Test justification, proving complexity concentrates behind the interface rather than dispersing across callers with zero cascading caller breakage.
   - If Deletion Test justification or Ousterhout depth ratio is missing, halts with exit code 1 (`[ERR-GATE-01]`).

4. **Tier 4: Preview Server Daemon Launch & URL Confirmation ([GATE-01], [GATE-02], [ERR-GATE-03], [EDGE-GATE-01])**:
   - Launches the report preview daemon via `scripts/serve-report.sh .scratch/architecture/<module-slug>/report.html` (binding sequentially from port 4173).
   - Verifies HTTP 200 response on the assigned preview port.
   - Port collision fallback: If default preview server port 4173 is already bound, automatically attempts binding to incremental fallback ports (4174 through 4180) (`[ERR-GATE-03]`).
   - If all fallback ports are exhausted or socket binding is prohibited, halts with exit code 1 and reports preview daemon bind failure while outputting the absolute file path for offline browser inspection (`[ERR-GATE-03]`).
   - Captures the exact reachable localhost or LAN preview URL (`[GATE-02]`).

5. **Gate Clearance & Lean Summary ([GATE-01], [GATE-02])**:
   - Upon all 4 tiers passing cleanly with exit code 0, the coordinator declares verification clearance.
   - Emits a strictly bounded **Lean Chat Summary $\le 15$ lines** in the primary conversation with clickable `file://` links to workspace artifacts and the confirmed preview URL, concluding with **Recommend-and-Stop**.

### Step 6: Downstream Phase Boundary Routing & Recommend-and-Stop ([ROUT-01], [ROUT-02], [ERR-ROUT-01], [EDGE-ROUT-01], [ERR-ROUT-02], [AIRGAP-03])

Following gate clearance, the Pipeline Coordinator formulates the authoritative downstream handoff recommendation based on target module classification and halts execution:

1. **Downstream Phase Routing Classification ([ROUT-01])**:
   - **Brownfield living specification modification**: If the deepened module modifies an existing living specification domain (`docs/specs/<domain>/`), the coordinator recommends:
     ```bash
     /to-spec --delta <domain>
     ```
     Providing a ready-to-run starter prompt referencing the architecture workspace context: `/to-spec --delta <domain> --context .scratch/architecture/<module-slug>/`.
   - **Greenfield new capability / domain**: If the capability is greenfield or lacks an existing living specification in `docs/specs/`, the coordinator recommends:
     ```bash
     /to-spec
     ```
     Followed by `/to-tickets`, providing a ready-to-run starter prompt: `/to-spec --context .scratch/architecture/<module-slug>/ && /to-tickets`.
   - **Standalone, self-contained ticket or bug refactor**: If the outcome represents an isolated, single-ticket refactoring or bug fix, the coordinator recommends:
     ```bash
     /implement <ticket-path>
     ```
     Providing a ready-to-run starter prompt: `/implement <ticket-path>`.

2. **Unclassified Module & Domain Glossary Fallback ([EDGE-ROUT-01])**:
   - If a deepened module spans multiple domain boundaries or lacks a designated directory in `docs/specs/<domain>/`, the coordinator recommends greenfield `/to-spec` with an explicit prompt to define the new domain slug.
   - The coordinator queries `GLOSSARY.md` to suggest the closest matching domain vocabulary terms.
   - The coordinator presents the recommendation and halts immediately under Recommend-and-Stop.

3. **Gate Clearance Pre-Condition Enforcement ([ERR-ROUT-02])**:
   - The phase transition guard intercepts any attempt by the operator or agent to transition into `/to-spec` or `/implement` before the 4-Tier Double-Verification Gate has passed with exit code 0.
   - Halts execution with exit code 1, enumerates the failed verification tiers in chat, and strictly refuses downstream transition until all 4 verification tiers pass cleanly.

4. **Recommend-and-Stop & PR / Phase Airgap Enforcement ([ROUT-02], [ERR-ROUT-01], [AIRGAP-03])**:
   - Upon gate clearance and emission of the lean summary, the coordinator halts execution immediately under **Recommend-and-Stop**.
   - The coordinator is strictly prohibited from autonomously crossing into `/to-spec`, `/to-tickets`, or `/implement` without an explicit operator command ([AIRGAP-03]).
   - The coordinator halts execution immediately without making code edits, modifying production source files, or executing tickets, and awaits explicit operator instruction before any downstream phase begins.

---

## Supporting References & Resources

- [Architecture Vocabulary Guide](references/VOCABULARY.md): Authoritative definitions for module, interface, depth, seam, adapter, leverage, locality, and deletion test.
- [HTML Report Specification](references/HTML-REPORT.md): Visual layout patterns, diagram templates, and tone requirements.
- [Visual Architecture Report Preset Template](../../templates/report-template.html): Production-ready HTML report scaffold with Tailwind CSS, Mermaid.js, Ousterhout depth criteria, and Before/After side-by-side components.
- [Design Token Specification](../../templates/report-tokens.css): Authoritative CSS custom properties for light/dark themes and architectural seams.
- [Architecture Report Template Resource](resources/architecture-report-template.html): Local standalone fallback template.
- [Macro-Refactoring Codemod Engine (`/codemod`)](../codemod/SKILL.md): Fast, rollback-safe TypeScript AST transformations for caller migrations.
