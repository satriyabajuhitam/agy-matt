# ADR 0004: Full-Stack Workflow Adaptations

## Status
Accepted

## Context
The `agy-matt` plugin was initially designed and benchmarked against pure logic, CLI engines, and standalone TypeScript libraries. When applied to full-stack web applications (Next.js, Remix, Node/Fastify, Prisma/Drizzle, Tailwind CSS, PostgreSQL):
1. **Relational Schema Churn**: Strict prohibition of horizontal cuts in `skills/to-tickets/` contradicted the architecture example in `skills/implement-spec/references/WORKTREE-SWARM.md`. Pure vertical slicing from inception caused repeated schema rework and migration collisions between parallel worktrees.
2. **Missing Container Daemon**: Empirical testing confirmed the environment lacks a Docker daemon (`which docker -> not found`). Matt Pocock's strict ban on internal mocking prevented integration testing against external PostgreSQL containers, while shared SQLite databases triggered lock contention across parallel Git worktrees.
3. **Worktree Environment Gaps**: Ephemeral Git worktrees (`.worktrees/ticket-<id>`) lacked git-ignored runtime dependencies (`.env.test`, `.env.local`, and symlinked `node_modules`), causing subagents to fail test runs or duplicate gigabytes of npm dependencies.
4. **Adaptive Quality Gate Fragility**: Tier 3 of `scripts/internal/adaptive_gate.py` executed `tsc --noEmit` and skipped test runners, failed on monorepo composite configs (`TS6305`), omitted Next.js generated route types, and frequently timed out under the 60-second limit.
5. **Code Review False Positives**: Documented Fowler code smells in `skills/code-review/resources/fowler-smells.md` penalized standard full-stack patterns: flagging thin route handlers/Server Actions as *Middle Man* (Smell #11), relational ORM IDs as *Primitive Obsession* (Smell #5), and cross-layer database schema modifications as *Shotgun Surgery* (Smell #7). In addition, strict bans on `as` assertions in `rules/typescript-standards.md` created heavy boilerplate for browser DOM event handling (`e.target as HTMLInputElement`).

## Decision
1. **Foundation-First Task Graph Slicing**:
   We amend the task graph decomposition rules. For full-stack applications with relational persistence, **Ticket 01 (Foundation Horizontal)** is explicitly authorized to establish core domain schemas, initial database migrations, base layouts, and authentication context boundaries. All subsequent tickets (Ticket 02+) must strictly follow tracer-bullet vertical slices.
2. **Embedded Database Isolation Strategy**:
   We establish that integration test suites in Antigravity worktrees must execute real database engines in-process without relying on Docker. For PostgreSQL stacks, test suites must use **PGlite** (in-process WebAssembly Postgres) or isolated in-memory SQLite instances with unique names (`test_wt_<ticket_id>.db`) per worker.
3. **Automated Worktree Environment Provisioning (`scripts/setup-worktree-env.sh`)**:
   We introduce a zero-dependency provisioner script executed during worktree initialization to:
   - Copy `.env.test` into the worktree.
   - Symlink `node_modules` from the workspace root to prevent redundant package installations.
   - Inject unique test database connection parameters into the subagent environment.
4. **Adaptive Quality Gate Full-Stack Enhancements**:
   We upgrade `scripts/internal/adaptive_gate.py` to:
   - Detect monorepos (`pnpm-workspace.yaml`, `turbo.json`) and run composite typechecks (`tsc -b`) or targeted workspace checks.
   - Pre-execute schema code generators (`prisma generate`, Next.js typegen) if schema files are modified.
   - Run test runners (`npm test`, `vitest run`) in addition to typechecking when a test script is defined.
   - Increase default gate timeout to 180 seconds for full-stack cold builds.
5. **Full-Stack Pragmatic Reviewer & DOM Exemptions**:
   - `agents/code-reviewer.md`: Thin HTTP controllers, Next.js Route Handlers, and Server Action adapters are explicitly exempt from *Middle Man*. Database column modifications touching schema, migrations, and UI forms are exempt from *Shotgun Surgery*.
   - `rules/typescript-standards.md`: Scoped type assertions (`as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLFormElement`) are explicitly permitted for browser DOM event handling to avoid unnecessary predicate guard boilerplate.

## Consequences
- **Zero-Collision Swarms**: Parallel subagent worktrees can execute database migrations and integration tests independently without database lock crashes or timestamp collisions.
- **Docker Independence**: Full-stack integration tests run deterministically inside the sandbox using WASM-based embedded databases.
- **Accurate Code Reviews**: Subagent code reviews will no longer produce false positive rejections on standard web framework conventions.
- **Unified Documentation**: Resolves the internal contradiction between `to-tickets` and `WORKTREE-SWARM.md`.
