---
name: scenario
description: >-
  Dual-mode, type-safe fixture and state generator synthesizing TypeScript factory functions
  derived directly from ORM domain models. Supports in-memory mocks (--memory) for unit TDD
  and relational seeders (--db) with foreign-key topological order for isolated worktree databases.
  Use when generating type-safe fixtures and state factories for in-memory mocks or relational databases.
---

# /scenario: Dual-Mode Type-Safe Scenario Fixture Engine

The `/scenario` skill eliminates the friction of authoring repetitive, fragile mock data and seed scripts in full-stack TypeScript and Python codebases. Rather than hand-rolling mock parsers or writing raw SQL inserts, `/scenario` synthesizes type-safe factory functions under `tests/factories/` with static types inferred directly from your domain models (TypeScript Prisma/Drizzle via `factory-template.ts`, or Python Pydantic v2/SQLAlchemy via `factory_template.py`).

> **Architectural Alignment: ADR 0005**
> Designed according to ADR 0005 (*Macro-Refactoring & State Fixtures*) to eliminate mock state authoring friction during TDD red cycles and worktree integration tests.

---

## Why `/scenario`?

In full-stack applications, developers and autonomous subagents frequently spend over 40% of their context creating mock database records. Subagents executing in isolated Git worktrees (`test_wt_<id>.db` via `.agents/plugins/agy-matt/scripts/setup-worktree-env.sh`) often write fragile SQL or ad-hoc seeds that lack foreign-key topological integrity and break whenever schemas migrate.

`/scenario` provides a dual-mode solution:

```mermaid
flowchart TD
    ORM["Domain ORM Models<br/>(Prisma Schema / Drizzle Tables)"] --> FACTORY["Factory Blueprint<br/>(skills/scenario/resources/factory-template.ts)"]
    FACTORY --> M1["Mode --memory<br/>(Pure In-Memory JS Objects)"]
    FACTORY --> M2["Mode --db<br/>(Relational Worktree Seeder)"]
    
    M1 --> U1["Unit TDD Red Phase (/tdd)"]
    M1 --> U2["UI Prototype Variants (/prototype)"]
    
    M2 --> I1["Integration Tests in Git Worktree"]
    M2 --> I2["Topological Foreign-Key Seeding (DATABASE_URL)"]
```

---

## Dual-Mode Operation

### 1. Mode `--memory` (In-Memory Fixtures)

- **Purpose**: Ultra-fast, zero-dependency JavaScript objects for unit tests, business logic assertions, and UI prototype variants.
- **Characteristics**:
  - Requires **zero database connection** and no network calls.
  - Employs deterministic sequence generators (`sequence(id => ...)`) so IDs and emails increment predictably (`user_1@test.local`, `user_2@test.local`).
  - Supports deep partial overrides (`build({ role: 'ADMIN' })`), filling unspecified fields with sensible, typed defaults.
- **Primary Use**: Consumed during the Red Phase of [`/tdd`](../tdd/SKILL.md) and [`/implement`](../implement/SKILL.md).

```typescript
import { userFactory } from '../factories/user.factory';

// In a unit test (zero database needed):
const testUser = userFactory.build({
  email: 'custom@domain.test',
  role: 'ADMIN',
});
```

### 2. Mode `--db` (Relational Database Seeders)

- **Purpose**: Persisted relational entities inserted directly into the isolated Git worktree database (`DATABASE_URL`).
- **Characteristics**:
  - Connects to the active worktree database (e.g. SQLite, PGlite, or isolated PostgreSQL database).
  - Guarantees **foreign-key topological order**: parent entities (organizations, workspaces) are persisted before child records (users, memberships, subscriptions).
  - Uses the project's native ORM client (`client.user.create(...)` or `client.insert(users).values(...)`), ensuring 100% database schema constraint compliance.
- **Primary Use**: Consumed during integration test suites in isolated subagent worktrees.

```typescript
import { prisma } from '@/db/client';
import { userFactory } from '../factories/user.factory';

// In an integration test (persisted to isolated worktree DB):
const persistedUser = await userFactory.create(
  { email: 'integration@test.local' },
  prisma
);
```

---

## Factory Conventions & Layout

All factories generated or maintained under this skill reside in `tests/factories/` and adhere to strict conventions:

```text
tests/
└── factories/
    ├── index.ts                     # Central barrel re-exporting all factories and composers
    ├── organization.factory.ts      # Organization entity factory
    ├── user.factory.ts              # User entity factory
    └── subscription.factory.ts      # Subscription entity factory
```

### Core Blueprint: `resources/factory-template.ts`

The canonical factory template is located at [`resources/factory-template.ts`](./resources/factory-template.ts) and exports four core primitives:

1. **`sequence<T>(generator: (id: number) => T): () => T`**:
   Deterministic counter advancing on each invocation (1, 2, 3...).
2. **`resetSequences(): void`**:
   Global reset helper. Place in `beforeEach` or `afterEach` hooks to ensure test independence.
3. **`defineFactory<TModel, TInput, TClient>(config): Factory<TModel, TInput, TClient>`**:
   Type-safe factory factory exposing `build(overrides)`, `create(overrides, client)`, `buildList(count, overrides)`, and `createList(count, overrides, client)`.
4. **`createScenario(name, client, registry)`**:
   High-level scenario composer resolving multi-entity fixture sets.

### Python Blueprint: `resources/factory_template.py`

The canonical Python factory blueprint is located at [`resources/factory_template.py`](./resources/factory_template.py) and provides type-safe, in-memory fixture generation for Pydantic v2 domain models:

1. **`sequence(generator_fn)`**: Thread-safe monotonic counter starting at 1 with reentrant locking.
2. **`reset_sequences()`**: Global reset registry for test isolation.
3. **`define_factory(model_cls, default_builder_fn=None, **defaults)`**: Produces validated Pydantic v2 `BaseModel` instances with deep partial override merging and boundary schema validation.
4. **`create_scenario(name, registry, *args, **kwargs)`**: Scenario composer with registration error reporting.
5. **`topological_sort_models(models, handle_cycles=True)`**: Analyzes model foreign-key dependencies, sorting tables in topological order (parent before child) while detecting self-referential and circular relationships with two-pass insertion metadata or raising `TopologicalSortError`.
6. **`create_db_seeder(session, models=None)`**: Relational database seeder executing insertions in topological order, dynamically propagating primary keys to child foreign-key columns, resolving two-pass cycles, and executing `session.rollback()` on persistence constraint failure (`SeedingError`).


---

## Scenario Composer (`createScenario`)

When testing complex business capabilities, tests often require multiple interdependent entities (e.g. a tenant organization, an active subscription, and a team administrator).

The scenario composer bundles these into named graphs resolved in strict topological foreign-key order:

```typescript
import { createScenario } from '../factories';
import { prisma } from '@/db/client';

test('tenant billing webhook upgrades plan', async () => {
  // Composes organization, admin user, and active subscription in 1 line:
  const { organization, admin, subscription } = await createScenario(
    'multi-tenant-active-billing',
    prisma
  );

  // Assert on system behavior at the public seam
  const result = await handleBillingEvent({
    orgId: organization.id,
    action: 'UPGRADE_TIER',
  });

  expect(result.status).toBe('SUCCESS');
});
```

---

## Integration with the Engineering Flow

- **During Specification Deconstruction ([`/to-tickets`](../to-tickets/SKILL.md))**:
  Ticket 01 (Foundation Horizontal) is responsible for setting up `tests/factories/` and scaffolding initial factories alongside database migrations.
- **During Single-Ticket Implementation ([`/implement`](../implement/SKILL.md))**:
  The subagent or developer calls factory `build(...)` methods during the TDD Red phase to establish test fixtures without writing ad-hoc mock objects.
- **During Throwaway Prototyping ([`/prototype`](../prototype/SKILL.md))**:
  Use `buildList(...)` to hydrate UI prototype state variants with realistic, deterministically generated collections.
