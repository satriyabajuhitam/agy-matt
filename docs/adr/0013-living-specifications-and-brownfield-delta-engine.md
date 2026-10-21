# ADR 0013: Living System Specifications & Brownfield Delta Engine

## Status
Accepted

## Context
In `agy-matt`, feature specifications were previously transient artifacts residing in `.scratch/<feature-slug>/spec.md` or published directly to issue trackers. Once an implementation was delivered and merged, these specifications remained ephemeral and Git-ignored. This created three core architectural limitations:

1. **Absence of Living Behavioral Contracts**:
   - Codebases lacked an evergreen, canonical source of truth for current module behaviors. Subsequent agents or developers had to reverse-engineer system intent by reading raw source code or searching through historical pull requests, leading to context drift and hallucination.
2. **Brownfield Specification Fragility**:
   - Modifying an existing capability previously forced agents to draft monolithic specifications from scratch. This increased cognitive load and token consumption while introducing the risk of unintentionally altering or breaking established system behaviors that should have remained intact.
3. **Upstream OpenSpec Overwrite Vulnerability**:
   - External Spec-Driven Development frameworks like OpenSpec (`Fission-AI/OpenSpec`) introduce Delta Specifications (`ADDED`, `MODIFIED`, `REMOVED`), but rely on naive block replacement during reconciliation. When an LLM under token compression specifies only the single scenario it altered under `## MODIFIED Requirements`, upstream OpenSpec silently deletes all other preexisting scenarios in the living specification.

## Decision

We establish four binding architectural standards for specification management and brownfield evolution across all projects using `agy-matt`:

### 1. The 3-Tier Knowledge Hierarchy
Every repository adopting `agy-matt` maintains a strict, tripartite documentation architecture:
- **Tier 1: Domain Vocabulary (`GLOSSARY.md`)**: The ubiquitous language, canonical terms, and anti-synonym rules of the system.
- **Tier 2: Architectural Decisions (`docs/adr/`)**: Immutable records of *why* high-impact, hard-to-reverse technical and structural choices were made.
- **Tier 3: Living System Specifications (`docs/specs/<domain>/spec.md`)**: Evergreen behavioral contracts documenting *what* each bounded domain guarantees at its public architectural seams using BDD-style Given/When/Then scenarios.
- **Ephemeral Layer (`.scratch/<feature-slug>/`)**: Transient, Git-ignored workspace housing active Delta Specs (`spec.md`) and tracer-bullet implementation tickets (`issues/*.md`).

### 2. Dual-Mode Specification Synthesis (`/to-spec`)
The `/to-spec` skill dynamically evaluates repository state to determine the appropriate specification format:
- **Greenfield Mode**: If `docs/specs/<domain>/spec.md` does not exist, `/to-spec` outputs a complete canonical Living System Specification directly into the target domain directory (staged via `.scratch/`), defining the initial public seams and behavioral requirements.
- **Brownfield Delta Mode (`--delta`)**: If `docs/specs/<domain>/spec.md` exists, `/to-spec` automatically switches to Delta Specification format, requiring explicit change sections:
  - `## ADDED Requirements`: Brand new capabilities and scenarios.
  - `## MODIFIED Requirements`: Targeted alterations to existing capabilities.
  - `## REMOVED Requirements`: Deprecated capabilities to be pruned.

### 3. Additive Scenario Merging & Idempotent Reconciliation
To counter the upstream scenario omission trap, the zero-dependency reconciliation engine (`scripts/internal/verify_spec.py`) implements **Additive Scenario Merging**:
- When processing `## MODIFIED Requirements`, scenarios matching existing titles are updated, and new scenarios are appended.
- Preexisting scenarios in the baseline living specification are **strictly preserved** unless the parent requirement is explicitly declared under `## REMOVED Requirements`.
- Reconciliation is **idempotent**: running `./scripts/verify-spec.sh --reconcile .scratch/<feature-slug>/spec.md` re-applies intent cleanly onto rebased living specifications without line-offset Git merge conflicts.
- Reconciliation is wired directly into [`skills/pr/SKILL.md`](../../skills/pr/SKILL.md), committing the updated living specifications in the PR diff and injecting a `## Specification Delta` summary into the PR description.

### 4. Downstream Lifecycle Harmonization & Zero-Dependency Validation
- **`/to-tickets`**: Automatically deconstructs `## REMOVED Requirements` into **Ticket 01 `[PRUNE]`**, enforcing the Track 10 Subtract-Before-Add invariant before new abstractions are constructed.
- **`/implement` & `spec-implementer`**: Maps Given/When/Then scenarios directly to TDD Red-phase behavior tests at the public seam.
- **`/code-review`**: Evaluates Axis B (Spec Conformance) against a strict tripartite checklist (`ADDED` tested, `MODIFIED` non-breaking, `REMOVED` fully pruned).
- **Zero-Dependency Engine**: All validation, reconciliation, DAG checking, and coverage verification are executed strictly via Python 3 standard library and Bash (`scripts/internal/verify_spec.py` and `scripts/verify-spec.sh`), maintaining 100% compliance with `agy-matt` standalone plugin invariants.

## Consequences

### Positive
- Codebases possess self-updating, evergreen living documentation of observable system behavior.
- Brownfield modifications are high-precision and token-efficient, eliminating monolithic spec rewrites.
- Additive merging prevents accidental deletion of existing test scenarios during LLM reconciliation.
- Pre-PR reconciliation guarantees PR reviewers can inspect specification diffs alongside code diffs.
- Downstream skills (TDD, worktree swarms, code review) operate against falsifiable behavioral scenarios.

### Negative / Trade-Offs
- Developers and agents must maintain discipline when defining domain boundaries under `docs/specs/<domain>/`.
- Renaming requirements requires using `REMOVED` + `ADDED` rather than direct inline edits to avoid key matching mismatches.
