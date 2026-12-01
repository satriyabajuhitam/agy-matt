# Coding Standards & Authoring Conventions (`agy-matt`)

This document serves as the canonical root pointer to the coding, typing, and authoring conventions enforced across the `agy-matt` Antigravity Plugin and managed workspaces.

---

## Authoritative Runtime Standards (`rules/`)

- **Master Invariants Entrypoint**: [`rules/AGENTS.md`](./rules/AGENTS.md)
  - Behavioral guardrails (anti-truncation, read-before-write via `read_file`, Recommend-and-Stop, no False Green, Session-Scoped Sandbox Fallback).
  - Swarm & orchestration invariants (Pipeline Coordinator, Two-Stage Micro-Swarm, Double-Verification Gate, `[GATE-01]`, `[PRUNE-01]`, `[AIRGAP-01..03]`).
  - Architectural invariants (deep modules, deletion test, Red-Green-Refactor at public seams, clean comment discipline, `[TYPE-01]` pre-review static typing).
- **TypeScript Rigor (`*.ts, *.tsx`)**: [`rules/typescript-standards.md`](./rules/typescript-standards.md)
  - Zero tolerance on `any` or blind type assertions (`as TargetType`); parse at boundaries with runtime schemas (Zod/Valibot); `tsc --noEmit` as proof of correctness.
- **Python Rigor (`*.py`)**: [`rules/python-standards.md`](./rules/python-standards.md)
  - Strict `mypy --strict` compliance on public signatures; Pydantic v2 / validated `@dataclass` boundary schemas; zero bare `# type: ignore` without bracketed error codes; `typing.Protocol` adapters for untyped third-party dependencies.
- **Go Rigor (`*.go`)**: [`rules/go-standards.md`](./rules/go-standards.md)
  - Minimal consumer-defined interfaces (1–3 methods); explicit `%w` error wrapping; comma-ok type assertions; table-driven tests with `t.Parallel()`.
- **Rust Rigor (`*.rs`)**: [`rules/rust-standards.md`](./rules/rust-standards.md)
  - Ownership & borrow discipline (`&T`, `&str`, `&[T]`); propagate recoverable errors via `?` (ban blind `.unwrap()`/`.expect()`); Serde boundary validation.
- **Domain Vocabulary & Decisions**: [`GLOSSARY.md`](./GLOSSARY.md) & [`docs/adr/`](./docs/adr/).

---

## Authoring-Only `agy-matt` Conventions

- **Multiline Anchor Invariant (`[ANCHOR-RULE-01]`)**:
  - All regex patterns matching ticket frontmatter or markdown metadata statuses (e.g., `Status: resolved`, `**Status:** in-progress`) across parsers, renderers, watchers, and linters MUST enforce multiline start-of-line anchors `(?im)^\s*(?:\*\*Status:\*\*|Status:)\s*`.
  - Unanchored searches that could match inline markdown prose or template commentary are strictly prohibited.
- **Test Method Signatures & Type Narrowing Rigor (`[TYPE-01]`, `[ERR-POLY-RULE-03]`)**:
  - All newly authored Python test methods MUST declare explicit `-> None` return annotations.
  - When asserting on optional fixtures (`re.Match[str] | None`, `T | None`), follow `self.assertIsNotNone(x)` with `assert x is not None` so `mypy --strict` narrows the type cleanly before member access.
- **Polyglot Fixture & Template Hygiene**:
  - Encapsulate session and transaction boundaries using explicit structural protocols (`typing.Protocol`) rather than untyped third-party objects.
  - Extract shared reflection and topological-ordering helpers rather than duplicating logic (ban Fowler Smell #2).
  - Use constrained `TypeVar` (`TEntity = TypeVar("TEntity")`) on generic factory functions to preserve static inference.
- **Clean Comment Discipline (Fowler Smell #13: Obvious Comments)**:
  - Never write syntax-repeating "What-comments"; reserve inline comments strictly for non-obvious invariants, RFC links, or workaround rationales ("Why-comments").
- **Thesis-Antithesis Fact Verification**: [`skills/research/SKILL.md`](./skills/research/SKILL.md)
  - Stage 1 Primary Fact-Finder + Stage 2 Adversarial Fact-Checker with on-disk `.scratch/research/<slug>.md` notes validated via [`scripts/internal/verify_research.py`](./scripts/internal/verify_research.py).
- **Shell Script Resilience**:
  - All bash scripts must begin with `set -euo pipefail`.
  - Network invocations (`curl`, `wget`) MUST specify explicit connect and max timeouts (`--connect-timeout`, `--max-time`), enforced by `scripts/internal/verify_integrity.py`.
  - File creations and updates must be atomic or idempotent.
  - Note on Antigravity `PreToolUse` / `Stop` hooks (`hooks.json`): Per Google Antigravity plugin specification, `PreToolUse` hooks fail open on non-zero exit codes (unlike `Stop` hooks which return JSON `{}` / `{"decision": "continue", "reason": "..."}`); keep lifecycle gates aligned with [`scripts/adaptive-gate.sh`](./scripts/adaptive-gate.sh).
