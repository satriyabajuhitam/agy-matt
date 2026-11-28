---
trigger: glob
globs: "**/*.go"
description: "Go consumer-defined interfaces, explicit %w error wrapping, comma-ok type assertions, and table-driven parallel tests."
---

# Go Consumer Interfaces & Error Discipline

- **Minimal Consumer-Defined Interfaces**: Define minimal consumer-owned interfaces (1–3 methods) at caller boundaries rather than producer packages to preserve decoupling and satisfy the deletion test.
- **Explicit Error Wrapping (`%w`)**: Wrap propagated errors with `fmt.Errorf("context message: %w", err)` to preserve causal chains for `errors.Is` and `errors.As`; avoid blind `//nolint` suppressions.
- **Safe Type Assertions via Comma-Ok Idiom**: Direct panicking type assertions are banned; always use `v, ok := val.(TargetType)`.
- **Table-Driven Tests with Concurrency Isolation**: Author unit and integration tests using table-driven `struct` slices and invoke `t.Parallel()` on independent cases; verify with `go vet ./... && go test ./...`.
