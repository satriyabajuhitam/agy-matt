---
trigger: glob
globs: "**/*.rs"
description: "Rust ownership and borrow discipline, ? error propagation, Serde boundary validation, and trait-based deep modules."
---

# Rust Ownership Discipline & Error Propagation

- **Strict Ownership & Borrow Discipline**: Prefer borrowed slices and references (`&T`, `&str`, `&[T]`) over owned values; avoid redundant `.clone()` calls on hot paths and loops.
- **Exhaustive Error & Option Handling with `?`**: Propagate recoverable failures through `Result<T, E>` and `Option<T>` using `?`; blind `.unwrap()`, `.expect()`, and `#[allow(...)]` suppressions are banned in production library code.
- **Boundary Validation via Serde**: Deserialize untrusted inputs using Serde schemas with explicit validation guards mapped to domain error types.
- **Deep Modules & Public Trait Seams**: Encapsulate implementation complexity behind cohesive public traits and minimal public structs passing `cargo check && cargo test`.
