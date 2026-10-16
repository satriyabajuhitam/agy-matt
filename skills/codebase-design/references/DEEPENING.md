# Deepening

How to deepen a cluster of shallow modules safely, given its dependencies. Assumes the canonical vocabulary defined in [SKILL.md](../SKILL.md): **module**, **interface**, **seam**, **adapter**, **depth**, **leverage**, and **locality**.

---

## Dependency Categories

When assessing an architectural candidate for deepening, systematically classify its dependencies. The category dictates how the deepened module is tested across its seam.

### 1. In-Process (Pure Logic & In-Memory State)
- **Characteristics**: Pure algorithmic computation, local transformations, memory state structures, zero external I/O.
- **Deepening Strategy**: Always deepenable. Consolidate fragmented wrappers into a single deep module.
- **Testing Approach**: Test through the new public interface directly. Zero adapters required.

---

### 2. Local-Substitutable (In-Memory Stand-ins)
- **Characteristics**: External dependencies that offer high-fidelity in-memory substitutes (e.g. SQLite `:memory:` / PGLite for PostgreSQL, virtual filesystem for disk I/O, fake timers for clocks).
- **Deepening Strategy**: Deepenable whenever the local stand-in accurately reproduces production invariants.
- **Testing Approach**: The deepened module is tested with the stand-in running directly inside the test runner process. The seam is strictly **internal**; do not expose ports or fake handles on the module's external interface.

---

### 3. Remote But Owned (Ports & Adapters)
- **Characteristics**: Services owned by your team or organization that cross a process or network boundary (microservices, internal RPCs, message queues, relational databases).
- **Deepening Strategy**: Define a clean **port** (interface) at the seam. The deep module encapsulates all core business domain logic, validation, state transitions, and retry policies; network transport is injected via an **adapter**.
- **Testing Approach**:
  - Tests utilize a lightweight in-memory adapter that exercises the domain logic instantaneously (< 5ms).
  - Production utilizes an HTTP / gRPC / Redis adapter.
- **Recommendation Formula**:
  > *"Define a port at the seam. Implement a production transport adapter and an in-memory test adapter so all business logic concentrates in one deep module even when deployed over a network."*

---

### 4. True External (Injected Mocks)
- **Characteristics**: Third-party external services outside your control (e.g. Stripe, Twilio, OpenAI, GitHub API).
- **Deepening Strategy**: The deep module accepts the third-party client via an injected port interface at its seam.
- **Testing Approach**: Automated test suites provide a mock or stub adapter satisfying the port.

---

## Seam Discipline

### The Two-Adapter Law
> **"One adapter means a hypothetical seam. Two adapters means a real one."**

Never introduce a port interface unless at least **two distinct adapters** are immediately justified (typically one for production execution and one for fast, deterministic in-memory testing). A seam with only a single implementation is wasteful indirection that adds cognitive overhead without leverage.

### Internal vs External Seams
- A deep module may contain **internal seams** (private interfaces used to structure its internal units or for specialized internal diagnostics).
- Keep internal seams private to the module's implementation. Never expose internal seams through the external interface merely because a test wants to touch them.

---

## Testing Strategy: Replace, Don't Layer

When consolidating shallow layers into a deep module, adopt a strict replacement philosophy:

1. **Purge Shallow Tests**: Unit tests written for legacy shallow wrappers become obsolete and toxic once the deep module interface is established. Delete them.
2. **The Interface is the Test Surface**: Write new tests that exercise the deep module strictly through its public interface. Callers and test runners cross the exact same seam.
3. **Assert on Observable Outcomes**: Tests must assert on observable return values, persisted outcomes, and error contracts—never on private internal variables or call counts.
4. **Resilience to Internal Refactors**: A well-designed deep module test suite survives internal implementation rewrites without modifications. If a test must change when internal private code is refactored, the test was testing past the interface.
