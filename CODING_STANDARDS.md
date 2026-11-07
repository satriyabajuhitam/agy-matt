# Coding Standards & TypeScript Rigor (`agy-matt`)

This document serves as the canonical root pointer to the coding and architectural standards enforced across the `agy-matt` Antigravity Plugin and managed workspaces.

All subagents, code reviewers, and automated checks audit against these modular standards:

---

## Authoritative Standards Documents

- **TypeScript Rigor & Type-Driven Standards**: [`rules/typescript-standards.md`](./rules/typescript-standards.md)
  - Zero tolerance on `any` (neither parameters, returns, nor `as any`).
  - Strict ban on blind type assertions and double-casting (`as unknown as TargetType`).
  - Native type inference over redundant annotations.
  - Parse at boundaries with runtime schemas (Zod/Valibot); infer static types.
  - The TypeScript compiler (`tsc --noEmit`) is an automated, non-negotiable proof of correctness.

- **Architectural Principles & Deep Module Standards**: [`rules/architectural-principles.md`](./rules/architectural-principles.md)
  - Deep modules over shallow sprawl (high interface-to-implementation leverage).
  - The Deletion Test (features cleanly removable without cascading breakage).
  - Ubiquitous language strictly observed via [`GLOSSARY.md`](./GLOSSARY.md).
  - High-impact architectural decisions preserved via [`docs/adr/`](./docs/adr/).

- **Test-Driven Development & Verification**: [`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md)
  - Red-Green-Refactor loop: no production code without a failing test first.
  - Test strictly at the highest public architectural seam; never mock internal details.
  - Terminal output as empirical ground truth.

- **Gemini & Argon Model Behavior Guardrails**: [`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md)
  - Absolute prohibition of lazy truncation, ellipsis comments, or placeholder snippets.
  - Mandatory read-before-write inspection (`view_file`).
  - Anti-sycophancy and phase boundary discipline ("Recommend and Stop").
  - Prohibition of premature victory ("False Green").

- **Autonomous Subagent Orchestration & Swarm Triggers**: [`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md)
  - Anti-monolithic bias; 8 automated delegation triggers (Triggers A through H).
  - Sparse context pointers (`file#Lxx-Lyy`); ban on raw context dumping.
  - Concurrency caps (2–4 workers) and reactive wakeup without polling loops.

- **Prompt Engineering Discipline**: [`rules/prompt-engineering-discipline.md`](./rules/prompt-engineering-discipline.md)
  - Semantic XML delimiters (`<context_pointers>`, `<verification_gate>`, etc.).
  - Context load budgeting and positive behavioral steering.
  - Structured 6-field brief schema for subagent delegations.

- **Polyglot Quality Standards (Python, Go, & Rust Rigor)**: [`rules/polyglot-standards.md`](./rules/polyglot-standards.md)
  - Strict typechecking mandate across Python (`mypy --strict`), Go, and Rust.
  - Zero unchecked `Any` in public signatures; use `object`, constrained `TypeVar`, or `typing.Protocol`.
  - Strict ban on bare `# type: ignore` without bracketed codes.
  - Parse untrusted boundary data via runtime schemas (Pydantic v2, Serde).
  - Minimal consumer interfaces in Go; comma-ok assertions; `%w` error wrapping.
  - Ownership & borrow discipline in Rust; propagate errors via `?`; ban blind `.unwrap()`.

- **Polyglot Fixture & Template Hygiene**:
  - **Structural Protocols over Untyped Dependencies**: Encapsulate session and transaction boundaries using explicit structural protocols (`typing.Protocol`) rather than untyped third-party objects.
  - **Cohesive Reflection Utilities**: Extract foreign-key and model attribute inspection into single-responsibility helper functions to eliminate duplication across topological sorting and dynamic propagation (ban Fowler Smell #2).
  - **Generic Return Narrowing**: Use `TypeVar` (e.g., `TEntity = TypeVar("TEntity")`) for factory methods (`seed_entity(model: Type[TEntity]) -> TEntity`) to grant callers static type inference rather than degrading to `Any`.

- **Thesis-Antithesis Fact Verification & Bounded Research Standards**: [`skills/research/SKILL.md`](./skills/research/SKILL.md) & [`rules/orchestration/trigger-d-f-research-and-spikes.md`](./rules/orchestration/trigger-d-f-research-and-spikes.md)
  - Dialectical research methodology: Primary Fact-Finder (Stage 1 Thesis) -> Adversarial Fact-Checker (Stage 2 Antithesis) with Three-Tag handoff contract.
  - Mandatory on-disk note schema (`.scratch/research/<slug>.md`) with `## Invalidation & Antithesis Audit` and Tier 1/2 citation table.
  - Snippet Compilation Gate: code snippets must be executable or explicitly tagged `[UNVERIFIED_SNIPPET]` / `[THEORETICAL]`.
  - Zero-dependency mechanical validation via [`scripts/verify-research.sh`](./scripts/verify-research.sh).
  - Ubiquitous research terminology synchronized in [`GLOSSARY.md`](./GLOSSARY.md).

- **Clean Comment Discipline (Fowler Smell #13: Obvious Comments)**:
  - **Strict Ban on Obvious Comments**: Never write "What-comments" repeating syntax (e.g. `# Cache hit: deserialise stored results`, `# Cache miss: invoke native search`, `# Persist results for subsequent queries`).
  - **The Why-Comment Invariant**: Reserve comments exclusively for non-obvious context: architectural invariants, RFCs, exponential retry backoff delays, or bug workarounds.

- **Test Method Signatures & Type Narrowing Rigor**:
  - **Explicit Return Annotations**: All newly authored test method signatures MUST declare explicit `-> None` return types (`[TYPE-01]`, `[ERR-POLY-RULE-03]`).
  - **Narrowing Optional Fixtures**: When asserting on optional test fixtures (`re.Match | None`, `Optional[T]`), follow `self.assertIsNotNone(x)` with `assert x is not None` to enable static typecheckers (`mypy --strict`) to narrow types before member access.

- **Shell & Hook Script Resilience Standards**:
  - **Fail-Fast Boundaries**: All bash scripts must begin with `set -euo pipefail`.
  - **Bounded Network Calls**: All network invocations (`curl`, `wget`) MUST declare explicit connection and execution time bounds (e.g., `curl -s --connect-timeout 3 --max-time 10`). Unbounded CLI network commands are rejected by `scripts/internal/verify_integrity.py`.
  - **Fail-Safe Pre-Tool Hooks**: Pre-tool hooks must default to exit code `0` on network or parsing failure to prevent blocking user sessions, reserving non-zero exits strictly for intentional stop gates.
  - **Idempotency**: File creations and modifications (e.g. cache writes, `.env` updates) must be atomic or idempotent.

- **Consolidated Master Rule**: [`rules/AGENTS.md`](./rules/AGENTS.md)
  - Ingested automatically by Google Antigravity across projects declaring `agy-matt` in `.agents/plugins.json`.
