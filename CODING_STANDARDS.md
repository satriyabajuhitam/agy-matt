# Matt Pocock Engineering & Coding Standards

This document serves as the canonical root navigation pointer for all coding standards, type-level disciplines, and architectural invariants enforced across this repository and its autonomous agents.

---

## 1. Primary Rule Specifications

All standards are modularized under [`rules/`](./rules/) and consolidated into [`rules/AGENTS.md`](./rules/AGENTS.md) for automatic ingestion:

- **TypeScript Rigor & Type-Driven Standards**: [`rules/typescript-standards.md`](./rules/typescript-standards.md)
  - Zero tolerance on `any` (neither as parameter, return type, variable, nor via `as any`).
  - Inference over annotation clutter.
  - Ban on blind type assertions (`as TargetType`) and `@ts-ignore` / `@ts-nocheck`.
  - Scoped type assertions on browser DOM event targets (e.g., `e.target as HTMLInputElement`) are authorized exceptions.
  - Parse at boundaries with runtime schemas (Zod, Valibot) and infer domain types.
- **Architectural Principles & Deep Modules**: [`rules/architectural-principles.md`](./rules/architectural-principles.md)
  - Deep modules over shallow sprawl (maximize internal complexity hidden to interface complexity exposed).
  - The Deletion Test (removable by deleting module folder and 1-2 call sites with zero cascade breakage).
  - 4 Dependency Categories: Foundational $\to$ Domain Logic $\to$ Application Services $\to$ Edge Adapters.
  - Never reopen settled plans during implementation.
- **TDD & Verification Rigor**: [`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md)
  - Strict Red-Green-Refactor loop.
  - Test strictly at public architectural seams (ban on mocking internals).
  - Terminal output and compiler checks (`tsc --noEmit`) as ground truth.
- **Model Behavior Guardrails**: [`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md)
  - Anti-truncation invariant (no ellipsis/placeholders).
  - Mandatory read-before-write inspection.
  - Anti-sycophancy and recommend-and-stop discipline.

---

## 2. Code Review & Code Smell Baseline

For pull request reviews and staged diff evaluations, refer to:
- **Dedicated Reviewer Agent**: [`agents/code-reviewer.md`](./agents/code-reviewer.md)
- **Fowler 12 Code Smells Reference**: [`skills/code-review/resources/fowler-smells.md`](./skills/code-review/resources/fowler-smells.md)
  - Includes pragmatic full-stack exemptions:
    - *Middle Man (#11)*: Thin HTTP controllers, Next.js route handlers, and server actions delegating to domain services are legitimate boundary adapters.
    - *Shotgun Surgery (#7)*: Cohesive vertical slices altering relational database columns across schema, migration, and form UI are not flagged as shotgun surgery.

---

## 3. Active Domain Glossary & ADRs

- **Canonical Domain Vocabulary**: [`GLOSSARY.md`](./GLOSSARY.md)
- **Architectural Decision Records**: [`docs/adr/`](./docs/adr/)
