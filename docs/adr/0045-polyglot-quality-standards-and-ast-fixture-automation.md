# ADR 0045: Polyglot Quality Standards and AST Fixture Automation

## Status
Accepted (Inception Phase) — Establishes architectural foundation for Track 48 (Tahap 3A: Polyglot Standards, Codemod AST Adapter, Scenario Fixture Generator).

---

## Context

In [ADR 0005](./0005-macro-refactoring-and-state-fixtures.md), we introduced `/codemod` (3-step auto-rollback AST refactoring) and `/scenario` (dual-mode in-memory and relational database fixture generation) to eliminate the Caller Migration Token Trap and mock state authoring friction. In [ADR 0042](./0042-installer-asset-parity-and-dual-manifest-contract.md), we established the **Polyglot Verification Invariant** (`[POLY-01]`), requiring subagents (`spec-implementer`, `bug-diagnoser`, `code-reviewer`) to dynamically verify correctness against the project's native toolchains (`mypy`, `cargo check`, `go vet`, `verify-build.sh`) rather than hardcoding `tsc --noEmit`.

However, as highlighted in `AUDIT_REPORT.md` (Tahap 3: Jangka Panjang Agenda 1), the broader quality enforcement and automation ecosystem in `agy-matt` remains substantially biased toward TypeScript and Node.js:
1. **Rule Composition Gap**: `rules/typescript-standards.md` explicitly enforces Total TypeScript idioms (ban on `any`, Zod schema parsing, inference over clutter), but equivalent non-negotiable standards for Python, Go, and Rust are absent or fragmented.
2. **AST Codemod Language Coupling**: `scripts/codemod.sh` defaults its verification gate to `npx tsc --noEmit` and only bundles TypeScript AST transformer templates (`ts-morph` and native TS compiler API), lacking support for Python, Go, or Rust AST refactoring.
3. **Fixture Generation Monoculture**: `skills/scenario/` and its blueprint templates (`factory-template.ts`) assume Prisma or Drizzle ORM schemas, offering no native fixture generation for Python backend stacks (Pydantic v2, SQLAlchemy 2.0).
4. **Security Auditor Framework Bias**: `agents/security-auditor.md` frames its 5 full-stack threat vectors almost exclusively around Next.js Server Actions and Prisma IDOR, missing direct heuristics for FastAPI, Django, Gin, Axum, or SQLx.

### Architectural Invariant: Zero External Dependencies on Core Plugin Runtime
A foundational requirement of the `agy-matt` Antigravity Plugin is that the plugin core MUST run with **zero external dependencies** (strictly Python 3.10+ standard library and POSIX Bash). The plugin distribution must never require `pip install`, `npm install`, `cargo`, or bundled third-party binary executables (such as precompiled `ast-grep` or `libcst` binaries) inside the plugin root.

---

## Decision

We establish the **Polyglot Quality Standards and AST/Fixture Automation Architecture** for Track 48 (Tahap 3A):

```mermaid
flowchart TD
    subgraph PluginCore["agy-matt Plugin Core (100% Python 3 stdlib + POSIX Bash)"]
        RULES["rules/polyglot-standards.md<br/>(Python, Go, Rust Invariants <= 150 lines)"]
        CODEMOD["scripts/codemod.sh<br/>(Polyglot Compiler Cascade & Runner Auto-Detection)"]
        SCENARIO["skills/scenario/resources/<br/>(factory-template.py & factory-template.ts)"]
        AUDITOR["agents/security-auditor.md<br/>(Polyglot Threat Vector Matrix)"]
    end

    subgraph HostWorkspace["Target Host Project (Any Ecosystem)"]
        TS["TypeScript Project<br/>(tsc, vitest, prisma/drizzle)"]
        PY["Python Project<br/>(mypy, pytest, ruff, pydantic/sqlalchemy)"]
        GO["Go Project<br/>(go vet, go test, minimal interfaces)"]
        RS["Rust Project<br/>(cargo check, cargo test, serde/sqlx)"]
    end

    RULES -->|Universal Typing & Boundaries| HostWorkspace
    CODEMOD -->|Dynamic Compiler Verification Gate| HostWorkspace
    SCENARIO -->|Generates Local Typed Factories| HostWorkspace
    AUDITOR -->|Semantic Audit on Staged Diffs| HostWorkspace
```

### 1. Strict Runtime Separation Boundary
We enforce a strict separation between the plugin's internal runtime and the host project's toolchains:
- **Core Plugin Runtime**:
  - Operates 100% on Python 3 standard library (`ast`, `json`, `pathlib`, `dataclasses`, `re`, `subprocess`) and POSIX Bash.
  - Zero external pip or npm packages required for core plugin commands, integrity validators, or lifecycle hooks.
- **Host Workspace Toolchains**:
  - The plugin and its subagents interact with host project toolchains (`mypy`, `ruff`, `pytest`, `cargo`, `go`, `libcst`, `ast-grep`) via the execution environment (`run_command`).
  - If an optional host tool (e.g., `ast-grep` or `libcst`) is absent, the system falls back gracefully to built-in zero-dependency stdlib solutions (e.g. Python stdlib `ast.NodeTransformer` + `ast.unparse`).

### 2. Modular Polyglot Standards Architecture (`rules/polyglot-standards.md`)
We introduce `rules/polyglot-standards.md`, composed dynamically into `rules/AGENTS.md` via Antigravity include directives:
```markdown
@[polyglot-standards](polyglot-standards.md)
```
To prevent token bloat in pure TypeScript projects and respect the Progressive Disclosure Ceiling ([ADR 0043](./0043-rules-modularization-and-skill-resource-harmonization.md)), `rules/polyglot-standards.md` is strictly capped at $\le 150$ lines ($< 8$ KB). It codifies crisp, non-negotiable invariants:
- **Python**:
  - Strict typing mandate: `mypy --strict` compliance on public seams.
  - Prohibition of bare `# type: ignore` (error code mandatory: `# type: ignore[code]`).
  - Zero unchecked `Any`: use `object`, type variables, or `typing.Protocol`.
  - Boundary parsing: Untrusted data must be parsed through runtime schemas (Pydantic v2 `BaseModel` or `@dataclass` with type validation).
- **Go**:
  - Deep modules via minimal consumer-defined interfaces at caller boundaries.
  - Explicit error wrapping: `fmt.Errorf("...: %w", err)` for actionable failure lineages.
  - Strict type assertion safety: Mandatory comma-ok pattern (`v, ok := val.(T)`).
  - Idiomatic testing: Table-driven unit tests utilizing `testing.T` and `t.Parallel()`.
- **Rust**:
  - Ownership & borrow discipline: Avoid premature `.clone()` on hot execution paths.
  - Strict error propagation: Exhaustive `Result<T, E>` / `Option<T>` with `?` operator. Ban on blind `.unwrap()` / `.expect()` in production code.
  - Boundary validation: Serde schema deserialization at untrusted entry points.
  - Trait-based public seams with clear deletion test characteristics.

### 3. Zero-Dependency AST Codemod Runner (`scripts/codemod.sh`)
`scripts/codemod.sh` is enhanced with the **Polyglot Compiler Cascade** and **Runner Auto-Detection**:
1. **Runner Auto-Detection**:
   - `.py` extension $\rightarrow$ `python3 <script>` (or active virtualenv Python).
   - `.ts` / `.js` extension $\rightarrow$ `npx tsx <script>` / `node <script>`.
   - `.go` extension $\rightarrow$ `go run <script>`.
   - Executable script (`+x`) $\rightarrow$ `<script>`.
2. **Polyglot Compiler Auto-Rollback Cascade**:
   - *Tier 1 (Explicit)*: CLI argument `--compiler-check "<cmd>"`.
   - *Tier 2 (Project Script)*: `./scripts/verify-build.sh` if present and executable.
   - *Tier 3 (Manifest Heuristics)*:
     - `pyproject.toml` / `mypy.ini` / `setup.cfg` $\rightarrow$ `python3 -m mypy .` (or fallback `ruff check .`).
     - `Cargo.toml` $\rightarrow$ `cargo check`.
     - `go.mod` $\rightarrow$ `go vet ./...`.
     - `tsconfig.json` / `package.json` $\rightarrow$ `npx tsc --noEmit`.
   - *Tier 4 (Fallback)*: Warning log and skip compiler step if no toolchain is recognized.
3. **Built-in Python AST Transformer Blueprint**:
   - `skills/codemod/resources/python-ast-transformer.py` provides a zero-dependency Python 3 stdlib transformer template using `ast.NodeTransformer` and `ast.unparse()`, capable of renaming symbols, modifying imports, and mutating function signatures in $<2$ seconds without pip dependencies.

### 4. Dual-Mode Polyglot Fixture Engine (`skills/scenario/`)
In v1 of Track 48, `/scenario` expands beyond TypeScript (Prisma/Drizzle) to officially support **Python**:
- **Target Stacks for v1**:
  - In-Memory Mocks (`--memory`): Pydantic v2 `BaseModel` and Python `dataclasses`.
  - Relational Database Seeders (`--db`): SQLAlchemy 2.0 Declarative Models and SQLModel.
- **Python Factory Blueprint (`skills/scenario/resources/factory-template.py`)**:
  - Built-in deterministic sequence generator: `sequence(lambda id: f"user_{id}@example.test")`.
  - Global registry reset hook: `reset_sequences()` for test isolation.
  - Topological foreign-key dependency resolution for database seeding.
- Go and Rust fixture generators are scheduled for v2, where standardized compile-free schema extraction patterns will be established.

### 5. Polyglot Threat Vector Matrix (`agents/security-auditor.md`)
The 5 full-stack threat vectors in `agents/security-auditor.md` are generalized across ecosystems:
1. **Tenancy & BOLA/IDOR**:
   - *TS*: Prisma `where: { id, tenantId }`.
   - *Python*: SQLAlchemy `filter(Model.id == id, Model.tenant_id == tenant_id)`.
   - *Go*: GORM / sqlc queries requiring explicit tenant predicates.
   - *Rust*: SQLx / Diesel queries requiring tenant parameter binding.
2. **Unauthenticated Boundary Endpoints**:
   - *TS*: Next.js `'use server'` Server Actions.
   - *Python*: FastAPI endpoints missing `Depends(get_current_user)` or auth decorators.
   - *Go*: Gin/Echo/Chi handlers lacking auth middleware.
   - *Rust*: Axum/Actix-web handlers lacking authentication extractors.
3. **Boundary Schema Validation**:
   - *TS*: Zod / Valibot.
   - *Python*: Pydantic v2 `TypeAdapter` / `BaseModel`.
   - *Go*: `go-playground/validator` or explicit validation methods.
   - *Rust*: Serde deserialization with custom validation guards.
4. **Mass Assignment**:
   - *TS*: Object spread into database updates (`{ ...data }`).
   - *Python*: `Model(**payload.model_dump())` without field exclusions.
   - *Go*: `json.Unmarshal` directly into ORM entities without DTO mapping.
   - *Rust*: Blind struct unpacking into database records.
5. **Secret Exposure**:
   - Leaking environment variables, service keys, or tokens into client builds, log streams, or unauthenticated HTTP responses.

---

## Consequences

### Positive
- **True Multi-Language Coverage**: Translates Matt Pocock's Total TypeScript engineering rigor and Ousterhout deep module principles to Python, Go, and Rust codebases.
- **Strict Invariant Preservation**: Guarantees that the core plugin runtime maintains 100% Zero External Dependencies (Python 3 stdlib + POSIX Bash).
- **Fast, Safe Macro-Refactoring**: Extends the deterministic 3-step auto-rollback gate to Python, Go, and Rust without forcing external dependencies onto the developer.
- **Context Budget Protection**: Modular rule inclusion and progressive disclosure ensure that pure TypeScript projects experience minimal prompt overhead.

### Trade-offs & Mitigations
- **Heuristic Compiler Discovery**: Heuristic root detection in `scripts/codemod.sh` might pick an overly broad typechecker command; mitigated by explicit `--compiler-check` flag priority and `./scripts/verify-build.sh` integration.
- **Scope Phasing**: Go and Rust relational database fixtures are deferred to v2 to avoid shipping fragile or bloated schema reflection scripts.
