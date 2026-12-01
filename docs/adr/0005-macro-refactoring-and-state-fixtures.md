# ADR 0005: Macro-Refactoring Engine & Type-Safe State Fixtures

## Status
Accepted — Extended by [ADR 0045](./0045-polyglot-quality-standards-and-ast-fixture-automation.md)

## Context
As the `agy-matt` plugin expanded into full-stack application development (Track 5), two critical execution bottlenecks emerged when scaling agentic workflows to large codebases:
1. **The Caller Migration Token Trap**:
   In [`skills/to-tickets/SKILL.md`](../../skills/to-tickets/SKILL.md), wide architectural refactorings use the *Expand-Contract Pattern*. While the "Expand" phase (creating a new interface alongside the old one) is straightforward, the "Migrate" phase (updating dozens or hundreds of call sites) forces LLMs to edit files sequentially via `replace_file_content`. This triggers massive token consumption (50 files $\times$ 3,000 tokens = 150k+ tokens), exceeding the model's smart zone, causing syntactical hallucinations, and demanding 20–40 minutes of sequential chat round-trips.
2. **Relational Fixture & Mock State Friction**:
   When writing TDD integration tests or building throwaway prototypes ([`skills/prototype/`](../../skills/prototype/)), developers and subagents spend $>40\%$ of their context creating mock database records. Subagents executing in isolated worktrees (`test_wt_<id>.db` via `scripts/setup-worktree-env.sh`) frequently wrote repetitive, fragile SQL or ORM seed scripts that lacked foreign-key topological integrity and broke whenever domain schemas evolved.

## Decision
We introduce two complementary, zero-friction engineering skills to address these bottlenecks without altering the canonical 6-step Main Flow spine:

1. **Deterministic AST Codemod Engine (`skills/codemod/`)**:
   - We introduce `/codemod`, enabling agents to author targeted, deterministic Abstract Syntax Tree (AST) transformation scripts using high-level `ts-morph` or the native TypeScript Compiler API.
   - We enforce a **3-Step Auto-Rollback Gate**:
     1. Verify git working tree is clean (`git status --porcelain`).
     2. Execute the AST transformation across all target files in $<2$ seconds.
     3. Verify the transformation via `tsc --noEmit` and test suites. If errors are detected, the runner immediately executes `git checkout -- .` to auto-rollback, guaranteeing zero partially corrupted codebase states.
   - We integrate `/codemod` into the Expand-Contract "Migrate" phase of `skills/to-tickets/` and downstream of `skills/improve-codebase-architecture/`.

2. **Dual-Mode Type-Safe Scenario Engine (`skills/scenario/`)**:
   - We introduce `/scenario`, synthesizing type-safe TypeScript factory functions under `tests/factories/` with static types inferred directly from ORM domain models (`Prisma.UserCreateInput` or Drizzle `$inferInsert`), eliminating custom parser sprawl.
   - We establish **Dual-Mode Generation**:
     - **Mode `--memory`**: Generates pure in-memory JavaScript objects using deterministic counters or `@faker-js/faker` for instant TDD unit tests and UI prototypes without database requirements.
     - **Mode `--db`**: Generates relational seeders connected to the isolated worktree database (`DATABASE_URL`), inserting records in strict foreign-key topological order.
   - We integrate `/scenario` into `skills/to-tickets/` (Ticket 01 Foundation Horizontal scaffolds the initial factories) and `skills/tdd/` (Red Phase test setup).

3. **Router Harmonization (`skills/ask-matt/`)**:
   - We update the master router to guide developers to `/codemod` for wide AST migrations and `/scenario` for test fixture setup, preserving the pure linear flow for standard tickets.

## Consequences
- **Macro-Refactoring Velocity**: Batch caller migrations across hundreds of files execute in $<2$ seconds with zero LLM token bloat and automated compilation safety.
- **High-Velocity TDD**: Subagents in worktrees instantiate complex, relational mock states with one-line factory calls (`createScenario('tenant-with-subscription')`) instead of writing raw SQL inserts.
- **Zero-Friction Invariant**: The canonical Main Flow spine remains 100% linear and unburdened; neither skill is mandatory for standard feature development.
- **Clean Architecture Preservation**: Domain models remain unpolluted by custom mock parsers; type safety is strictly guaranteed via native ORM schema inference.
