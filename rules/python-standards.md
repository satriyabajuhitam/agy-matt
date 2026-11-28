---
trigger: glob
globs: "**/*.py"
description: "Python strict typing (mypy --strict), boundary schema parsing, bracketed type ignores, and untyped adapter isolation."
---

# Python Typing & Boundary Validation Standards

- **Strict Typechecking Mandate (`mypy --strict`)**: Annotate all public function parameters, return types, and module seams explicitly; verify with `python3 -m mypy --strict` at zero errors.
- **Parse at Boundaries via Schemas**: Parse untrusted input payloads through runtime schema models (Pydantic v2 `BaseModel` or validated `@dataclass`). Never pass raw, untyped `dict[str, Any]` across architectural module seams.
- **Strict Ban on Bare Type Ignore**: Bare `# type: ignore` without bracketed error codes is strictly prohibited. Unavoidable suppressions must specify the exact bracketed code (e.g., `# type: ignore[attr-defined]`) with documented rationale.
- **Zero Unchecked `Any` in Public APIs**: Unchecked `Any` is banned in public APIs. Use `object` with runtime narrowing, constrained `TypeVar`, or structural `typing.Protocol`.
- **Safe Boundary Adapter Isolation**: Encapsulate untyped third-party libraries lacking `py.typed` markers inside dedicated adapter modules exposing explicit `typing.Protocol` interfaces so `Any` never leaks to callers.
