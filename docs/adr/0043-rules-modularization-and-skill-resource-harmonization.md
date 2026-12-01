# ADR 0043: Subagent Orchestration Modularization, Skill Progressive Disclosure Ceiling, and Local Resource Harmonization

## Status
Calibrated/Superseded in part by [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) (`rules/subagent-orchestration.md` & `rules/orchestration/*` retired in favor of 1-level native `rules/` + `skills/`; progressive disclosure ceiling preserved) — Originally amended ADR 0016.

## Context
A comprehensive architectural evaluation (`AUDIT_REPORT.md`, Phase 2) identified three key areas for optimizing context consumption, token efficiency, and developer ergonomics:

1. **Monolithic Subagent Orchestration Rule Bloat**:
   `rules/subagent-orchestration.md` has expanded to ~59 KB (511 lines) across Triggers A through H. While comprehensive, ingesting the entire orchestration rule during simple tasks injects unnecessary cognitive load, and including it directly into `rules/AGENTS.md` violates the mechanical 20,000-byte expanded rule ceiling (`validate_rule_size_limit`).
2. **Deep Runbook Sprawl in Primary Skills**:
   Core skills such as `skills/implement/SKILL.md` (470 lines) and `skills/diagnosing-bugs/SKILL.md` (460 lines) co-locate concise stage sequencing with voluminous error-handling tables, retry matrices, and probe catalogs. This forces models to load deep reference edge cases into context even during initial skill routing and standard execution paths.
3. **Template Coupling and Skill Boundary Leakage**:
   `templates/codemod/` and `templates/scenario/` reside in the repository root `templates/` directory despite being exclusively coupled to their respective skills (`skills/codemod` and `skills/scenario`). This violates the principle of Skill Self-Containment, obscuring skill boundaries and preventing clean standalone distribution.

---

## Decision

We establish three binding architectural standards executed in **Track 51 (Token & Context Hygiene)**:

### 1. Modular Subagent Orchestration Architecture (`rules/orchestration/`)
- Deconstruct `rules/subagent-orchestration.md` into thematic trigger modules under `rules/orchestration/`:
  - `trigger-a-spec-and-implementation.md`: Sub-Triggers A1 (Feature Branch Mandate), A2 (Two-Stage Micro-Swarm), A3 (DAG Multi-Worker), and A4 (Two-Stage Ephemeral Spec Swarm).
  - `trigger-b-code-review.md`: Trigger B (Two-Axis Code Reviewer Swarm).
  - `trigger-c-bug-diagnosis.md`: Trigger C (Three-Stage Ephemeral Bug Isolator Swarm).
  - `trigger-d-f-research-and-spikes.md`: Triggers D (Primary Source Fact-Finding) and F (Logic & UI Prototype Spikes).
  - `trigger-e-design-swarm.md`: Trigger E (Multi-Perspective Architecture Swarm & Design It Twice).
  - `trigger-g-h-triage-and-security.md`: Triggers G (Issue & PR Triage) and H (Semantic Pre-PR Security Audit).
- `rules/subagent-orchestration.md` is maintained as the canonical composer entrypoint composing these modules via Antigravity native includes (`@[trigger-label](orchestration/...)`), while preserving universal preamble contracts (6-field brief schema, context hygiene invariants).

### 2. Progressive Disclosure Ceiling for Skills ($\le$ 250 Lines)
- Establish a structural soft ceiling of $\le$ 250 lines for primary `SKILL.md` files.
- High-volume reference tables—such as error recovery cascades, fallback procedures, and probe diagnostic catalogs—are extracted into dedicated markdown files under `skills/<skill>/references/`:
  - `skills/implement/references/error-handling-and-recovery.md`
  - `skills/diagnosing-bugs/references/probe-catalogue-and-falsification.md`
- Primary `SKILL.md` files maintain the essential workflow overview, phase sequence diagrams, execution steps, and explicit contextual links pointing to `references/` when deep recovery is needed.

### 3. Skill Self-Containment for Domain Templates
- Relocate skill-specific templates from root `templates/` into their canonical local skill resource directories:
  - Move `templates/codemod/` $\to$ `skills/codemod/resources/`
  - Move `templates/scenario/` $\to$ `skills/scenario/resources/`
- Update all relative documentation links in `skills/codemod/SKILL.md` and `skills/scenario/SKILL.md`.
- Update `scripts/internal/verify_integrity.py` (`ManifestValidator.validate_templates`) to validate templates within both `templates/` and `skills/<skill>/resources/`, ensuring zero broken validation assertions.

---

## Considered Options

1. **Monolithic Inlining into `rules/AGENTS.md`**: Rejected because inlining 59 KB exceeds Antigravity's context limits and violates `validate_rule_size_limit` (20,000 bytes maximum).
2. **Retaining Templates in Root `templates/`**: Rejected because it maintains unnecessary coupling and prevents skills from functioning as truly portable, standalone modules.
3. **Single Massive Track for Phase 2**: Rejected in favor of splitting into Track 51 (Token & Context Hygiene) and Track 52 (Runtime Ergonomics & Monorepo Adaptability) to minimize change blast radius and keep verification runs deterministic.

---

## Consequences

- **Significant Context Reduction**: Agent context footprint is minimized during routine skill execution by deferring edge-case catalogs to progressive disclosure references.
- **Strict Compliance with Mechanical Ceilings**: Rules stay well below individual context thresholds while remaining cleanly discoverable.
- **Pure Skill Portability**: Skills encapsulate their own templates and references, making them fully standalone.
- **Paved Path for Track 52**: Isolating context and file restructuring in Track 51 leaves runtime engine improvements (`--relaxed` and monorepo detection) for a clean, conflict-free Track 52.
