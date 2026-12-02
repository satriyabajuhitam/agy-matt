---
name: improve-codebase-architecture
description: >-
  Scan a codebase for deepening opportunities, present candidates as a visual HTML report,
  and grill through selected refactors. Turns shallow modules into deep modules for testability
  and AI-navigability.
  Use when scanning a codebase for deepening opportunities, refactoring shallow modules, or generating visual architecture reports.
---

# Improve Codebase Architecture (Antigravity Edition)

Surface architectural friction and propose **deepening opportunities**: structural refactorings that consolidate shallow, fragmented layers into deep, high-leverage modules for **testability** and **AI-navigability**.

---

## Core Invariants

1. **Strict Design Vocabulary**: Adhere to [VOCABULARY.md](references/VOCABULARY.md) (`module`, `interface`, `depth`, `seam`, `adapter`, `leverage`, `locality`; match `GLOSSARY.md`). Never substitute generic synonyms (*component*, *service*, *API*, *boundary*).
2. **Respect Existing ADRs**: Inspect `docs/adr/` first. Never re-litigate settled decisions unless recent churn proves active friction (*"Contradicts ADR-XXXX, but worth reopening because..."*).
3. **Deletion Test Quality Filter**: *"If we delete this wrapper, does complexity concentrate into a cohesive, testable module or disperse into chaos?"* Deepen shallow layers where deleting concentrates complexity cleanly behind a simple seam.
4. **Separate Presentation from Interface Design**: Do not propose concrete code interfaces in the initial candidate survey report; interface design starts only after candidate selection in the [Grilling Loop](#phase-3-grilling-loop).

---

## The 3-Phase Execution Workflow

```mermaid
flowchart TD
    P1["Phase 1: Explore & Scoping<br/>(Git churn hotspots, GLOSSARY.md, ADRs, Deletion Test)"] --> P2["Phase 2: Visual Report via generative_ui<br/>(Interactive HTML Artifact + Before/After cards)"]
    P2 --> P3["Candidate Selection<br/>(Interactive selection via ask_question)"]
    P3 --> P4["Phase 3: Grilling Loop<br/>(Call /grilling, update GLOSSARY.md, offer ADRs)"]
    P4 --> S1["Stage 1: Parallel Exploration<br/>(Dispatch 2-3 ephemeral design-explorer subagents [SWARM-01])"]
    S1 --> S2["Stage 2: Adversarial Cross-Examination<br/>(Cross-examine rival variants in fresh context [SWARM-02])"]
    S2 --> S3["Stage 3: Synthesis & Codemod Assessment<br/>(Debate matrix, optimal hybrid, /codemod recipe)"]
```

---

## Phase 1: Explore & Scoping

### Scope 1: Survey-First Discovery (`/improve-codebase-architecture`) ([SCOPE-01])
1. **Empirical Churn Analysis**: Identify hotspots across the last 50 commits:
   ```bash
   git log --format=format: --name-only -n 50 | sort | uniq -c | sort -nr | head -n 15
   ```
2. **Sparse Commit Fallback Mode ([EDGE-SCOPE-02])**: On new repos or shallow clones (`< 5` commits), fall back automatically from churn ranking to structural AST complexity scanning across public exported interfaces, noting fallback mode in the summary.
3. **Organic Friction Audit**: Inspect hotspots for scattered understanding (`4+` small files), shallow surfaces, lost locality, and leaking seams against `GLOSSARY.md` and `docs/adr/`.
4. **Visual Candidate Report & Selection**: Render candidate cards primarily via native `generative_ui` / interactive HTML Artifact (optionally saving static HTML to `.scratch/reports/<timestamp>-<slug>.html`), then prompt selection via `ask_question` and launch the 3-Stage Design It Twice swarm under `.scratch/architecture/<selected-module-slug>/`.
5. **Candidate Rejection & ADR Offer ([EDGE-SCOPE-01])**: If the operator rejects candidates for a load-bearing architectural reason, record the rationale and offer via `ask_question` to capture an ADR in `docs/adr/`.

### Scope 2: Targeted Module Deepening (`/improve-codebase-architecture <module-path>`) ([SCOPE-02])
1. **Module Path Validation ([ERR-SCOPE-01])**: If `<module-path>` does not exist or is invalid, exit `1` with an actionable file-not-found error and halt without creating scratch directories or spawning subagents.
2. **Survey Bypass & Direct Swarm Launch**: Skip repo-wide churn analysis and survey report generation; initialize `.scratch/architecture/<module-slug>/` (`proposals/`, `critiques/`) and launch the 3-Stage Design It Twice swarm directly.

### Scope 3: Direct Escape Hatch (`/improve-codebase-architecture --direct <module-path>`) ([SCOPE-03])
1. **Single-Turn Primary Session Sketch**: Sketch an improved deep interface in a single turn without spawning subagents.
2. **Polyglot Standards & Deletion Test Check**: Verify zero unchecked `any`/`Any`, strict boundary schemas, and Deletion Test compliance across the project's language (TypeScript, Python, Go, or Rust), then conclude with **Recommend-and-Stop**.
3. **Argument Validation ([ERR-SCOPE-02])**: If `--direct` omits `<module-path>` or conflicts with survey mode/multiple paths, exit `1` showing `--direct requires a concrete file path` before churn analysis or directory creation.

---

## Phase 2: Visual Report via Native `generative_ui` (`DEC-01`)

Render candidate reports **primarily as an interactive Antigravity `generative_ui` / HTML Artifact** (zero background HTTP server daemons or port bindings). When an offline static file is needed, scaffold `.scratch/reports/<timestamp>-<slug>.html` using [`templates/report-template.html`](../../templates/report-template.html) and [`templates/report-tokens.css`](../../templates/report-tokens.css) purely as static HTML structure.

Every candidate card requires (details in [HTML-REPORT.md](references/HTML-REPORT.md)):
1. **Title & Badges**: Action-oriented headline + strength (`Strong`, `Worth exploring`, `Speculative`) + category (`in-process`, `local-substitutable`, `ports & adapters`, `mock`).
2. **Files & Before/After Diagram**: Monospaced file chips and side-by-side Mermaid/SVG comparison.
3. **Problem / Solution / Wins**: 1-sentence problem, 1-sentence consolidation, `<= 6`-word design-vocabulary wins, and optional ADR callout.
4. **Top Recommendation**: Close with the highest-leverage recommendation and ask *"Which of these architecture candidates would you like to explore?"*

---

## Phase 3: Grilling Loop

Once a candidate is selected:
1. **Invoke `/grilling`**: Stress-test constraints, dependencies, state lifetimes, failure modes, and surviving seam tests.
2. **Inline Domain Updates & Rejection ADRs**: Update `GLOSSARY.md` immediately for refined concepts; offer an ADR if rejected for load-bearing reasons.
3. **Design It Twice Ephemeral Swarm ([SWARM-01])**: Run the 3-Stage Swarm below using parallel `design-explorer` subagents.
4. **Caller Blast Radius & Polyglot Codemod ([MOD-01], [MOD-02])**: Audit callers in `.scratch/architecture/<module-slug>/migration-assessment.md`. If `>= 3` caller files are impacted, embed a deterministic [`/codemod`](../codemod/SKILL.md) recipe (`ts-morph` / TypeScript compiler API for TypeScript, `python-ast-transformer.py` for Python, or ecosystem AST tooling) with the 3-step auto-rollback gate (`git status --porcelain`, AST transform, `git checkout -- .` on compiler/typecheck failure such as `tsc --noEmit`, `python3 -m mypy --strict`, `go vet ./...`, or `cargo check`).

---

## Three-Stage Ephemeral Architecture Swarm Pipeline

Full workspace locks, stage templates, and gate rules live in [SWARM-PIPELINE.md](references/SWARM-PIPELINE.md).

### Step 1: Pipeline Coordinator Persona & Workspace Safety ([SWARM-01], [ERR-DISK-01], [ERR-DISK-03])
- Primary session stays lean (`< 15,000` tokens) as **Pipeline Coordinator**; inline interface drafting or ad-hoc caller patching is barred.
- `init_architecture_workspace` evicts stale `.scratch/architecture/<module-slug>/` artifacts (`[ERR-DISK-01]`) and enforces `.lock` mutual exclusion (`[ERR-DISK-03]`).

### Step 2: Stage 1 — Parallel Multi-Archetype Generation ([SWARM-01])
- Dispatch 2–3 ephemeral `design-explorer` subagents (`Workspace: "inherit"`; inherit model tier per `model: inherit` with zero `Model:` overrides) with contrasting briefs: **Minimalist**, **Extensible**, and **Common-Path Zero-Config**.
- Workers persist 5-section proposals independently to `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`.

### Step 3: Stage 2 — Adversarial Cross-Examination ([SWARM-02], [SWARM-03], [EPHM-02], [ERR-SWARM-03], [TRIZ-01], [EDGE-TRIZ-01])
- Dispatch **fresh** `design-explorer` instances (`Workspace: "inherit"`, 0 prior tokens) — reusing Stage 1 conversation IDs is strictly barred (`[EPHM-02]`).
- Critique rival proposals against the Deletion Test, Two-Adapter Law, edge-case failure modes, call-site friction, and leaky abstractions into `.scratch/architecture/<module-slug>/critiques/`.
- **Opt-In TRIZ False-Compromise Lens (`--triz`, `[TRIZ-01]`, `[EDGE-TRIZ-01]`)**:
  - **Default Zero Overhead**: Default `/improve-codebase-architecture` runs without `--triz` (and without explicit operator selection during grilling/Stage 2) skip the TRIZ lens completely with zero added ceremony.
  - **When `--triz` is enabled**: Stage 2 `design-explorer` evaluates rival compromises against the 10 canonical patterns in [triz-patterns.md](references/triz-patterns.md). If a false compromise is dissolved, propose the concrete contradiction-resolving seam with a mandatory **Secondary Operational Liabilities** section; if competing designs already represent an irreducible, genuinely balanced trade-off, emit `"No false compromise detected"` verbatim and stop without forcing a speculative pattern.

### Step 4: Stage 3 — Synthesis & Migration Assessment ([SWARM-04], [MOD-01], [MOD-02])
- Dispatch a fresh `design-explorer` (`Role: "Architecture Synthesis & Migration Assessor"`, `Workspace: "inherit"`) to compile `debate-matrix.md`, synthesize the optimal hybrid seam, score Caller Blast Radius + embed any `/codemod` recipe in `migration-assessment.md`, and render the visual Before/After comparison via `generative_ui` (plus optional static `report.html` from `templates/report-template.html`).

### Step 5: Double-Verification Gate ([GATE-01], [GATE-02], [ERR-GATE-01], [ERR-GATE-02], [EDGE-GATE-01])
Run `python3 scripts/internal/verify_architecture_workspace.py --verify-gate`:
1. **Tier 1 (Physical Artifacts)**: Verify `proposals/variant-[a|b|c].md`, `critiques/`, `debate-matrix.md`, `migration-assessment.md`, and valid `report.html` when written on disk.
2. **Tier 2 (Polyglot Interface Integrity)**: Verify valid syntax, boundary schemas, typed errors, and zero unchecked `any`/`Any` or blind casts (`tsc --noEmit`, `mypy --strict`, `go vet`, `cargo check`).
3. **Tier 3 (Depth Ratio & Deletion Test)**: Verify documented Ousterhout depth ratio and Deletion Test justification.
4. **Tier 4 (Native Artifact Confirmation)**: Confirm inline `generative_ui` / HTML Artifact output (or static `report.html`) with zero background HTTP servers or port bindings.
5. **Gate Clearance**: Emit a **Lean Chat Summary (`<= 15` lines)** with clickable `file://` artifact links and proceed to Step 6.

### Step 6: Downstream Phase Boundary Routing ([ROUT-01], [ROUT-02], [ERR-ROUT-01], [EDGE-ROUT-01], [ERR-ROUT-02], [AIRGAP-03])
1. **Classify Downstream Handoff ([ROUT-01])**:
   - Brownfield living spec (`docs/specs/<domain>/`): recommend `/to-spec --delta <domain> --context .scratch/architecture/<module-slug>/`
   - Greenfield capability: recommend `/to-spec --context .scratch/architecture/<module-slug>/ && /to-tickets`
   - Isolated single-ticket refactor: recommend `/implement <ticket-path>`
2. **Unclassified Module Fallback ([EDGE-ROUT-01])**: When spanning multiple domains or missing `docs/specs/<domain>/`, suggest closest `GLOSSARY.md` terms and recommend greenfield `/to-spec`.
3. **Gate Pre-Condition & Airgap ([ERR-ROUT-02], [ROUT-02], [ERR-ROUT-01], [AIRGAP-03])**: Refuse downstream transition until all 4 verification tiers exit `0`. After emitting the lean summary, halt immediately under **Recommend-and-Stop** without editing source files or crossing into `/to-spec`, `/to-tickets`, or `/implement` autonomously.

---

## Supporting References & Resources

- [VOCABULARY.md](references/VOCABULARY.md): Authoritative definitions for `module`, `interface`, `depth`, `seam`, `adapter`, `leverage`, `locality`, and deletion test.
- [HTML-REPORT.md](references/HTML-REPORT.md): Native `generative_ui` artifact patterns, candidate card structure, and diagram templates.
- [SWARM-PIPELINE.md](references/SWARM-PIPELINE.md): Detailed workspace locking, Stage 1–3 contracts, and 4-tier gate checklists.
- [triz-patterns.md](references/triz-patterns.md): Opt-in (`--triz`) 10-pattern TRIZ False-Compromise catalog and anti-inflation gate.
- [Visual Report Static Reference](../../templates/report-template.html) & [Design Tokens](../../templates/report-tokens.css): Optional static HTML scaffold and light/dark CSS tokens.
- [Macro-Refactoring Codemod Engine (`/codemod`)](../codemod/SKILL.md): Rollback-safe TypeScript and Python AST caller migrations.
