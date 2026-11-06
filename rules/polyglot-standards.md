# Polyglot Quality Standards: Python, Go, & Rust Rigor

<a id="polyglot_standards"></a>
<a id="language_invariants"></a>

Authoritative quality standards and typing invariants translating Matt Pocock's Total TypeScript rigor into non-TypeScript polyglot ecosystems (Python, Go, and Rust) within the `agy-matt` plugin.

---

## 1. Python Typing & Boundary Validation Invariants

- **Strict Typechecking Mandate (`mypy --strict`)**:
  - All public function signatures, method parameters, and module return types must be explicitly annotated.
  - Public module boundaries must pass `mypy --strict` with zero diagnostic errors.
- **Parse at Boundaries via Schemas**:
  - Untrusted incoming data (HTTP payloads, environment variables, files, CLI arguments) must be parsed through runtime schema models (Pydantic v2 `BaseModel` or validated `@dataclass`).
  - Never pass raw, untyped `dict[str, Any]` across architectural module seams.
- **Strict Ban on Bare Type Ignore**:
  - Bare `# type: ignore` without bracketed codes is strictly prohibited.
  - Any unavoidable suppression must specify the exact bracketed error code (e.g., `# type: ignore[attr-defined]`) and include a comment documenting the rationale.
- **Zero Unchecked `Any` in Public APIs**:
  - Do not use unchecked `Any` as a shortcut. Use `object` with runtime type narrowing, constrained `TypeVar`, or structural `typing.Protocol`.

---

## 2. Go Consumer Interfaces & Error Discipline

- **Minimal Consumer-Defined Interfaces**:
  - Define interfaces at the consumer (caller) package boundary rather than the producer (implementation) package.
  - Keep interfaces small (1-3 methods) to preserve decoupled deep modules and satisfy the deletion test.
- **Explicit Error Wrapping (`%w`)**:
  - Always wrap underlying errors using `fmt.Errorf("context message: %w", err)` to preserve causal error lineages for `errors.Is` and `errors.As`.
  - Never discard errors or return bare sentinel errors without context.
- **Safe Type Assertions via Comma-Ok Idiom**:
  - Direct panicking type assertions (`val.(TargetType)`) are strictly banned in production code.
  - Always employ the comma-ok idiom: `v, ok := val.(TargetType)`.
- **Table-Driven Tests with Concurrency Isolation**:
  - Author unit and integration tests using table-driven test cases over `struct` slices.
  - Always invoke `t.Parallel()` on independent test cases to enforce thread safety and concurrency isolation.

---

## 3. Rust Ownership Discipline & Error Propagation

- **Strict Ownership & Borrow Discipline**:
  - Pass references (`&T`, `&str`, `&[T]`) rather than owned values wherever caller ownership is not required.
  - Ban gratuitous `.clone()` invocations on hot paths and performance-critical loops.
- **Exhaustive Error & Option Handling with `?`**:
  - Propagate recoverable errors via `Result<T, E>` and `Option<T>` using the `?` operator.
  - Blind `.unwrap()` and `.expect()` calls are strictly banned in library and production code.
- **Boundary Validation via Serde**:
  - Deserialize untrusted edge data using Serde schemas with custom validators or boundary parsing guards.
  - Map deserialization errors directly to domain-specific error types rather than propagating raw parser errors.
- **Deep Modules & Public Trait Seams**:
  - Hide implementation complexity behind cohesive public traits and minimal public structs.
  - Ensure features satisfy the deletion test: cleanly removable by deleting the module and 1-2 call sites.
