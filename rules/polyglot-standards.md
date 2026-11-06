# Polyglot Quality Standards: Python, Go, & Rust Rigor

<a id="polyglot_standards"></a>
<a id="language_invariants"></a>

Authoritative typing and boundary invariants translating Total TypeScript rigor into Python, Go, and Rust ecosystems.

---

## 1. Python Typing & Boundary Validation Invariants ([POLY-RULE-02])

- **Strict Typechecking Mandate (`mypy --strict`)**: All public function signatures, parameters, and return types must be explicitly annotated; module boundaries must pass `mypy --strict` with zero errors.
- **Parse at Boundaries via Schemas**: Untrusted input payloads must be parsed through runtime schema models (Pydantic v2 `BaseModel` or validated `@dataclass`). Never pass raw, untyped `dict[str, Any]` across architectural module seams.
- **Strict Ban on Bare Type Ignore**: Bare `# type: ignore` without bracketed codes is strictly prohibited. Unavoidable suppression must specify the exact bracketed error code (e.g., `# type: ignore[attr-defined]`) with documented rationale.
- **Zero Unchecked `Any` in Public APIs**: Unchecked `Any` is banned in public APIs. Mandate `object` with runtime type narrowing, constrained `TypeVar`, or structural `typing.Protocol`.
- **Safe Boundary Adapter Isolation for Untyped Dependencies ([EDGE-POLY-RULE-01])**: Untyped third-party libraries lacking `py.typed` markers must be encapsulated in dedicated adapter modules with explicit `typing.Protocol` interfaces; unconstrained `Any` or unbracketed `# type: ignore` must not leak to callers.

---

## 2. Go Consumer Interfaces & Error Discipline ([POLY-RULE-03])

- **Minimal Consumer-Defined Interfaces**: Define minimal consumer-defined interfaces (1-3 methods) at caller boundaries rather than producer packages to satisfy the deletion test.
- **Explicit Error Wrapping (`%w`)**: Always wrap underlying errors using `fmt.Errorf("context message: %w", err)` to preserve causal error lineages for `errors.Is` and `errors.As`.
- **Safe Type Assertions via Comma-Ok Idiom**: Direct panicking type assertions are banned; mandate the comma-ok idiom: `v, ok := val.(TargetType)`.
- **Table-Driven Tests with Concurrency Isolation**: Author unit and integration tests using table-driven test cases over `struct` slices; invoke `t.Parallel()` on independent tests for concurrency isolation.

---

## 3. Rust Ownership Discipline & Error Propagation ([POLY-RULE-04])

- **Strict Ownership & Borrow Discipline**: Pass references (`&T`, `&str`, `&[T]`) rather than owned values; ban redundant `.clone()` invocations on hot paths and performance loops.
- **Exhaustive Error & Option Handling with `?`**: Propagate recoverable errors via `Result<T, E>` and `Option<T>` using the `?` operator; blind `.unwrap()` and `.expect()` calls are banned in production library code.
- **Boundary Validation via Serde**: Deserialize untrusted edge data using Serde schemas with validation guards, mapping errors directly to domain-specific error types.
- **Deep Modules & Public Trait Seams**: Hide implementation complexity behind cohesive public traits and minimal public structs satisfying the deletion test.

