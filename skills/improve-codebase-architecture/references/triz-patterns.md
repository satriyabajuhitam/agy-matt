# TRIZ False-Compromise Patterns for Architecture Cross-Examination

[← Back to improve-codebase-architecture SKILL.md](../SKILL.md)

Opt-in contradiction-dissolving catalog for Stage 2 Cross-Examination (`--triz` or explicit operator selection during grilling/Stage 2). Default `/improve-codebase-architecture` runs without `--triz` skip this lens completely.

> **Anti-Inflation Invariant (`[EDGE-TRIZ-01]`)**: When competing proposals already represent an irreducible, genuinely balanced trade-off, emit `"No false compromise detected"` verbatim and stop without forcing a speculative pattern. Every proposed pattern MUST include a **Secondary Operational Liabilities** section.

---

## 1. Separation in Time

- **Pattern Name**: Separation in Time
- **Contradiction Dissolved**: Fast synchronous caller latency vs. expensive consistency, indexing, or verification work on the same write path.
- **Software Example**: Accept validated writes synchronously into an append log and compute derived search projections asynchronously on a background worker rather than blocking request handlers.
- **Typical Secondary Operational Liabilities**: Eventual consistency windows, outbox/consumer lag monitoring, dead-letter replay complexity, and duplicate/out-of-order event handling.
- **Anti-Inflation Gate**: Do not introduce async queues if synchronous execution already meets latency SLAs or if callers strictly require read-your-writes atomicity without compensation.

## 2. Separation in Space

- **Pattern Name**: Separation in Space
- **Contradiction Dissolved**: Shared hot-path contention vs. isolated analytical, multi-tenant, or bulk-mutation workloads sharing one module/table boundary.
- **Software Example**: Split read-heavy query projections or tenant-scoped state partitions away from the transactional command store while keeping one unified module seam.
- **Typical Secondary Operational Liabilities**: Cross-partition synchronization drift, split-backup coordination, and increased routing/sharding test matrix overhead.
- **Anti-Inflation Gate**: Reject spatial partitioning when a single transactional store handles peak contention cleanly with indexed queries.

## 3. Separation on Condition

- **Pattern Name**: Separation on Condition
- **Contradiction Dissolved**: Strict safety/audit overhead on untrusted edge paths vs. zero-ceremony throughput on already-verified internal paths.
- **Software Example**: Parse untrusted boundary payloads once into branded domain types at the ingress adapter so inner domain functions operate directly on verified values without re-validating.
- **Typical Secondary Operational Liabilities**: Subtle invariant bypass if internal callers construct unbranded values or if trust boundaries shift across future entry points.
- **Anti-Inflation Gate**: Skip conditional splitting when all call sites share uniform validation cost or when boundary trust cannot be statically enforced.

## 4. Prior Action / Precomputation

- **Pattern Name**: Prior Action / Precomputation
- **Contradiction Dissolved**: Rich runtime query expressiveness vs. predictable sub-millisecond read latency.
- **Software Example**: Precompute dependency DAG topological order or permission bitmasks on write/commit instead of traversing graphs on every read request.
- **Typical Secondary Operational Liabilities**: Stale precomputed caches after schema/rule changes, write-amplification spikes, and backfill/rebuild tooling requirements.
- **Anti-Inflation Gate**: Avoid precomputation when read volume is low or write invalidation fan-out exceeds query savings.

## 5. Local Quality

- **Pattern Name**: Local Quality
- **Contradiction Dissolved**: Uniform global abstraction constraints vs. localized hotspot performance or precision requirements.
- **Software Example**: Keep the public module seam uniform while replacing only the hot serialization or matching inner step with a specialized parser/index.
- **Typical Secondary Operational Liabilities**: Behavioral divergence between fast-path and fallback-path implementations and dual-path regression testing burden.
- **Anti-Inflation Gate**: Do not specialize inner paths without empirical profiling or a clear structural bottleneck; `"No false compromise detected"` applies if uniform logic is fast enough.

## 6. Asymmetry

- **Pattern Name**: Asymmetry
- **Contradiction Dissolved**: Symmetric read/write or client/server data contracts forcing bloated payloads or chatty round-trips.
- **Software Example**: Separate compact command DTOs (minimal write intents) from tailored read view models behind a single domain module instead of reusing one symmetric CRUD record.
- **Typical Secondary Operational Liabilities**: Dual schema maintenance and mapping drift between command inputs and query projections.
- **Anti-Inflation Gate**: Keep a symmetric contract when read and write shapes naturally match with minimal over-fetching or validation friction.

## 7. Dynamicity

- **Pattern Name**: Dynamicity
- **Contradiction Dissolved**: Static compile-time configuration simplicity vs. runtime adaptability to load, tenant policy, or feature flags.
- **Software Example**: Inject a typed policy/strategy resolver interface at the module seam so behavior adapts per request or tenant without hardcoding branches inside callers.
- **Typical Secondary Operational Liabilities**: Harder static reachability tracing, runtime configuration misconfiguration states, and combinatorial flag testing.
- **Anti-Inflation Gate**: Refuse dynamic policy indirection when a single static implementation satisfies all known callers.

## 8. Intermediary / Indirection

- **Pattern Name**: Intermediary / Indirection
- **Contradiction Dissolved**: Direct coupling to volatile third-party/transport APIs vs. deterministic in-memory unit testability.
- **Software Example**: Introduce a narrow port interface (Two-Adapter Law) hiding transport retries, pagination, and rate limiting behind a single domain-vocabulary adapter seam.
- **Typical Secondary Operational Liabilities**: Extra adapter boilerplate, potential latency/allocation hop, and risk of fake-vs-production behavioral drift without contract tests.
- **Anti-Inflation Gate**: Do not insert an intermediary if the dependency is pure in-process computation or fails the Deletion Test as a shallow passthrough.

## 9. Self-Service / Push-Down

- **Pattern Name**: Self-Service / Push-Down
- **Contradiction Dissolved**: Orchestrator bloat coordinating caller state vs. encapsulating lifecycle invariants inside the owning module or storage engine.
- **Software Example**: Push idempotency keys, optimistic lock checks, or state-transition guards down into atomic module/DB operations rather than coordinating check-then-act in callers.
- **Typical Secondary Operational Liabilities**: Tighter coupling to storage semantics (transactions/constraints) and trickier cross-store portability.
- **Anti-Inflation Gate**: Avoid push-down when invariants inherently span independent remote-owned services requiring explicit saga coordination.

## 10. Copying / Immutable Projection

- **Pattern Name**: Copying / Immutable Projection
- **Contradiction Dissolved**: Concurrent mutation safety vs. lock-free read snapshots and auditability.
- **Software Example**: Emit immutable snapshot projections or copy-on-write state records across stage boundaries (e.g., unidirectional markdown rendering from canonical JSON state) instead of mutating shared state in place.
- **Typical Secondary Operational Liabilities**: Increased memory/storage churn for large snapshots and explicit retention/garbage-collection policies.
- **Anti-Inflation Gate**: Do not introduce immutable copying for small single-owner lifecycles where in-place mutation behind a private boundary is already race-free.
