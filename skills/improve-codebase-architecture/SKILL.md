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

### Scoping Before Scanning (YAGNI)
Deepening a module pays dividends by making future changes easier. Therefore, focus first on parts of the codebase that are actively changing:
1. **Developer Directed**: If the user specified a module, subsystem, or pain point, focus there directly.
2. **Empirical Churn Analysis**: Walk back recent commit history to identify hotspots:
   ```bash
   git log --format=format: --name-only -n 50 | sort | uniq -c | sort -nr | head -n 15
   ```
3. **Domain Reading**: Read `GLOSSARY.md` and relevant ADRs in `docs/adr/`.

### Organic Friction Audit
Spawn a background research agent or inspect the hotspot files directly. Note where friction occurs:
- **Scattered Understanding**: Where does understanding a single concept require opening 4+ small files?
- **Shallow Surface**: Where is a module's interface almost as wide as its implementation (e.g. 5 methods for 5 one-line database calls)?
- **Lost Locality**: Where were pure functions extracted purely for unit tests, while actual bugs hide in the glue code connecting them?
- **Leaking Seams**: Where do tightly-coupled modules reach across their boundaries to touch internal state?
- **Unreachable Seams**: Which critical paths are untested because their current interface makes testing too painful?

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
5. **Batch Migration via `/codemod`**:
   - When deepening a module interface alters method signatures or call sites across multiple caller files, recommend authoring a targeted AST transformer script using [`/codemod`](../codemod/SKILL.md) (`ts-morph` or TypeScript compiler API) under automated rollback safety rather than manual multi-file edits.

---

## Three-Stage Ephemeral Architecture Swarm Pipeline

When deepening a module boundary—either selected from Phase 3 candidate selection or directly targeted via `/improve-codebase-architecture <module-path>`—the coordinator executes the **Three-Stage Ephemeral Architecture Swarm Pipeline** to ensure rigorous exploration under John Ousterhout's *Design It Twice* principle without context window bloating.

### Step 1: Transition to Pipeline Coordinator Persona ([SWARM-01])
1. The primary conversation session transitions strictly to the **Pipeline Coordinator** persona.
2. **Zero Monolithic Architecture Invariant**: Monolithic interface drafting, speculative code sketches, ad-hoc caller patching, and inline execution of AST transformations directly in the primary conversation are strictly prohibited. The coordinator is strictly barred from drafting concrete TypeScript interface signatures or module implementations directly in the primary session.
3. The primary chat session context window remains lean (< 15,000 tokens), preventing Antigravity auto-compaction amnesia during complex architectural deliberations.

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

### Step 3: Stage 2 — Adversarial Cross-Examination & Ephemeral Context Isolation ([SWARM-01], [SWARM-02], [EPHM-02])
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
3. **Adversarial Cross-Critique Dispatch**:
   - The coordinator cross-dispatches rival proposals to fresh subagents using the standardized Subagent Critique Brief.
   - Each worker audits rival designs against three vulnerability axes:
     1. *Edge-Case Vulnerabilities & Unhandled Failure Modes*: Boundary conditions where the rival interface breaks or requires clumsy caller workarounds.
     2. *Hidden Cognitive Load & Friction at Call Sites*: Excessive boilerplate, awkward parameter shapes, or missing autocomplete guidance.
     3. *Leaky Abstractions & Seam Fragility*: Internal implementation details leaking across the boundary.
   - Each worker evaluates rival designs against the Deletion Test and Two-Adapter Law.
   - Workers persist structured critique markdown files directly to `.scratch/architecture/<module-slug>/critiques/`.

### Step 4: Stage 3 — Synthesis & Codemod Migration Assessment ([SWARM-02])
1. The coordinator dispatches a fresh Stage 3 subagent instance with clean context window (0 prior tokens):
   - **TypeName**: `"design-explorer"`
   - **Role**: `"Architecture Synthesis & Migration Assessor"`
   - **Workspace**: `"inherit"`
   - **Model**: `"pro"`
2. **Debate Matrix Compilation**:
   - Compiles the Cross-Examination Debate Matrix contrasting all variants across interface surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses into `.scratch/architecture/<module-slug>/debate-matrix.md`.
3. **Optimal Hybrid Design Synthesis**:
   - Synthesizes an opinionated optimal hybrid design capturing the strengths of multiple archetypes (e.g. Variant C convenience entry point layered over Variant A deep engine).
4. **Caller Blast Radius & Batch Migration Assessment**:
   - Audits repository-wide call sites to calculate the Caller Blast Radius.
   - If $\ge 3$ caller files are impacted, authors an automated batch migration recipe utilizing [`/codemod`](../codemod/SKILL.md) (`ts-morph` or TypeScript compiler API) in `.scratch/architecture/<module-slug>/migration-assessment.md`.
5. **Visual HTML Report Generation**:
   - Renders the visual Before/After HTML report (`report.html`) into `.scratch/architecture/<module-slug>/report.html` utilizing `templates/report-template.html` and `templates/report-tokens.css` for preview via `scripts/serve-report.sh`.

### Step 5: Double-Verification Gate & Cockpit Presentation
1. The coordinator independently verifies all workspace artifacts on disk via `scripts/internal/verify_architecture_workspace.py`.
2. Validates Total TypeScript standards (zero `any`, boundary schemas).
3. Chat output in the primary session is strictly bounded to a **Lean Summary $\le 15$ lines** with clickable `file://` links and the local preview URL, concluding with **Recommend-and-Stop**.

---

## Supporting References & Resources

- [Architecture Vocabulary Guide](references/VOCABULARY.md): Authoritative definitions for module, interface, depth, seam, adapter, leverage, locality, and deletion test.
- [HTML Report Specification](references/HTML-REPORT.md): Visual layout patterns, diagram templates, and tone requirements.
- [Visual Architecture Report Preset Template](../../templates/report-template.html): Production-ready HTML report scaffold with Tailwind CSS, Mermaid.js, Ousterhout depth criteria, and Before/After side-by-side components.
- [Design Token Specification](../../templates/report-tokens.css): Authoritative CSS custom properties for light/dark themes and architectural seams.
- [Architecture Report Template Resource](resources/architecture-report-template.html): Local standalone fallback template.
- [Macro-Refactoring Codemod Engine (`/codemod`)](../codemod/SKILL.md): Fast, rollback-safe TypeScript AST transformations for caller migrations.
