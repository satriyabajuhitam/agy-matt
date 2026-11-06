# Spec: Polyglot Quality Standards and AST/Fixture Automation

Domain: polyglot-standards-and-ast-automation
Status: ready-for-agent

## Context & Motivation
The `agy-matt` Antigravity Plugin ports Matt Pocock's complete 25-skill engineering methodology into an autonomous, production-ready developer platform. In [ADR 0005](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0005-macro-refactoring-and-state-fixtures.md), we established `/codemod` (3-step auto-rollback AST refactoring) and `/scenario` (dual-mode in-memory and relational database fixture generation) to eliminate the Caller Migration Token Trap and mock state authoring friction. In [ADR 0042](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0042-installer-asset-parity-and-dual-manifest-contract.md), we introduced the **Polyglot Verification Invariant** (`[POLY-01]`), requiring subagents (`spec-implementer`, `bug-diagnoser`, `code-reviewer`) to dynamically verify correctness against the host project's native toolchains (`mypy`, `cargo check`, `go vet`, `verify-build.sh`) rather than hardcoding `tsc --noEmit`.

However, as identified in `AUDIT_REPORT.md` (Tahap 3: Jangka Panjang Agenda 1) and codified in [ADR 0045](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0045-polyglot-quality-standards-and-ast-fixture-automation.md), the broader quality enforcement and automation ecosystem in `agy-matt` remains substantially biased toward TypeScript and Node.js:
1. **Rule Composition Gap**: `rules/typescript-standards.md` explicitly enforces Total TypeScript idioms (ban on `any`, Zod schema parsing, inference over clutter), but equivalent non-negotiable standards for Python, Go, and Rust are absent or fragmented.
2. **AST Codemod Language Coupling**: `scripts/codemod.sh` defaults its verification gate to `npx tsc --noEmit` and only bundles TypeScript AST transformer templates (`ts-morph` and native TS compiler API), lacking support for Python, Go, or Rust AST refactoring.
3. **Fixture Generation Monoculture**: `skills/scenario/` and its blueprint templates (`factory-template.ts`) assume Prisma or Drizzle ORM schemas, offering no native fixture generation for Python backend stacks (Pydantic v2, SQLAlchemy 2.0).
4. **Security Auditor Framework Bias**: `agents/security-auditor.md` frames its 5 full-stack threat vectors almost exclusively around Next.js Server Actions and Prisma IDOR, missing direct heuristics for FastAPI, Django, Gin, Axum, or SQLx.

### Architectural Invariant: Zero External Dependencies on Core Plugin Runtime
A foundational requirement of the `agy-matt` Antigravity Plugin is that the plugin core MUST run with **zero external dependencies** (strictly Python 3.10+ standard library and POSIX Bash). The plugin distribution must never require `pip install`, `npm install`, `cargo`, or bundled third-party binary executables inside the plugin root. Host workspaces may utilize their own toolchains (`mypy`, `pytest`, `cargo`, `go`), but the plugin runtime itself executes strictly via Python 3 standard library modules (`ast`, `argparse`, `pathlib`, `json`, `dataclasses`, `re`, `subprocess`) and standard POSIX utilities.

This specification formalizes the **Polyglot Quality Standards and AST/Fixture Automation Architecture**, establishing modular quality rules, the Polyglot Compiler Auto-Rollback Cascade, runner auto-detection in `scripts/codemod.sh`, the zero-dependency Python AST transformer blueprint, the dual-mode Python scenario engine, the cross-ecosystem Polyglot Threat Vector Matrix, and mechanical integrity validation.

## Requirements
### Requirement: Modular Polyglot Standards Architecture
The rules architecture MUST codify non-negotiable polyglot quality standards across Python, Go, and Rust ecosystems in a standalone modular rule file (`rules/polyglot-standards.md`) dynamically included in `rules/AGENTS.md` via `@[polyglot-standards](polyglot-standards.md)`, while strictly observing the Progressive Disclosure Ceiling (<= 150 lines, < 8 KB) to prevent context saturation in pure TypeScript projects.

#### Scenario: [POLY-RULE-01] Dynamic inclusion of polyglot standards in Master Composer
- GIVEN the master rules entrypoint `rules/AGENTS.md`
- WHEN the agent or plugin loader parses the active rule directives
- THEN `rules/AGENTS.md` includes `rules/polyglot-standards.md` via the Antigravity include directive `@[polyglot-standards](polyglot-standards.md)`
- AND the loaded rules provide authoritative guidelines for Python, Go, and Rust alongside existing TypeScript invariants

#### Scenario: [POLY-RULE-02] Python strict typing and boundary schema parsing enforcement
- GIVEN a Python codebase inspected by agent roles (`spec-implementer`, `code-reviewer`)
- WHEN the agent reviews or authors Python code
- THEN it enforces `mypy --strict` compliance on all public function signatures and module boundaries
- AND it requires untrusted input payloads to be parsed through runtime schema models (Pydantic v2 `BaseModel` or validated dataclasses)
- AND it bans bare `# type: ignore` directives, requiring explicit bracketed error codes (e.g. `# type: ignore[attr-defined]`)
- AND it prohibits unchecked `Any` usage in public APIs, mandating `object`, TypeVar, or `typing.Protocol`

#### Scenario: [POLY-RULE-03] Go minimal consumer interfaces and error wrapping enforcement
- GIVEN a Go codebase evaluated under polyglot standards
- WHEN the agent reviews or authors Go packages
- THEN it enforces minimal consumer-defined interfaces at caller boundaries rather than large producer interfaces
- AND it mandates explicit error wrapping using `fmt.Errorf("...: %w", err)` to preserve causal error chains
- AND it mandates the comma-ok idiom (`v, ok := val.(T)`) for type assertions, banning blind panicking casts
- AND it requires table-driven testing utilizing `testing.T` and `t.Parallel()`

#### Scenario: [POLY-RULE-04] Rust ownership discipline and strict error propagation enforcement
- GIVEN a Rust codebase evaluated under polyglot standards
- WHEN the agent reviews or authors Rust modules
- THEN it enforces strict ownership and borrow discipline, banning redundant `.clone()` invocations on hot execution paths
- AND it mandates exhaustive `Result<T, E>` and `Option<T>` handling with the `?` operator
- AND it strictly prohibits blind `.unwrap()` or `.expect()` calls in production library code
- AND it enforces Serde boundary deserialization with validation guards on untrusted data entry points

#### Scenario: [ERR-POLY-RULE-01] Progressive disclosure line ceiling breach rejection
- GIVEN the rule file `rules/polyglot-standards.md`
- WHEN changes or additions are made to its content
- THEN the total file length MUST NOT exceed 150 lines and file size MUST remain strictly under 8 KB
- AND if a change causes the file to exceed 150 lines or 8 KB, the plugin integrity validator flags a `RULE_SIZE_EXCEEDED` error and rejects the build

#### Scenario: [ERR-POLY-RULE-02] Detection and rejection of bare type suppression in polyglot codebases
- GIVEN a staged pull request or code diff containing bare `# type: ignore`, `//nolint`, or unchecked type casts
- WHEN `agents/code-reviewer.md` executes Axis A (Standards Reviewer)
- THEN the reviewer flags the unbracketed type suppression as a hard blocking violation
- AND it demands either typed resolution, proper schema parsing, or bracketed error codes with documented justifications

#### Scenario: [ERR-POLY-RULE-03] Rejection of unannotated public function signatures on polyglot seams
- GIVEN a Python, Go, or Rust public module seam evaluated by `agents/code-reviewer.md` or static typing verification
- WHEN a public function or interface export omits parameter type annotations or return types
- THEN the reviewer flags the seam under `[TYPE-01]` as a hard blocking review defect
- AND it demands explicit type annotations or generic constraints before approval

#### Scenario: [EDGE-POLY-RULE-01] Safe boundary adapter isolation for untyped third-party dependencies
- GIVEN a Python codebase integrating a legacy third-party library lacking `py.typed` marker or type annotations
- WHEN an engineer or agent writes integration code at the library boundary
- THEN the polyglot standard requires encapsulating the untyped dependency inside a dedicated adapter module with explicit `typing.Protocol` interfaces
- AND it prohibits leaking unconstrained `Any` or unbracketed `# type: ignore` into internal domain models or callers

### Requirement: Polyglot Compiler Cascade & Runner Auto-Detection in scripts/codemod.sh
The `scripts/codemod.sh` script MUST automatically detect the appropriate script runner based on transformer file extension and execute a deterministic 4-tier Polyglot Compiler Auto-Rollback Cascade, executing `git checkout -- . && git clean -fd` whenever transformer execution fails, compiler checks return non-zero exit codes, or `--dry-run` is specified.

#### Scenario: [CASCADE-01] Runner auto-detection across multi-language transformer scripts
- GIVEN a transformer script passed to `scripts/codemod.sh --script <path>`
- WHEN no explicit `--runner` CLI flag is provided
- THEN the runner resolves `.py` files to `python3 <script>` (or active virtualenv interpreter)
- AND it resolves `.ts` or `.tsx` files to `npx tsx <script>` (falling back to `tsx` or `node`)
- AND it resolves `.js` files to `node <script>`
- AND it resolves `.go` files to `go run <script>`
- AND it executes files with POSIX executable permissions (`+x`) directly as `<script>`

#### Scenario: [CASCADE-02] 4-tier compiler discovery and execution precedence
- GIVEN an AST transform executed cleanly in Step 2 of `scripts/codemod.sh`
- WHEN Step 3 (Verification & Auto-Rollback Gate) initiates
- THEN it evaluates Tier 1: CLI flag `--compiler-check "<cmd>"` if explicitly provided
- AND if Tier 1 is absent, it evaluates Tier 2: executable `./scripts/verify-build.sh` in the workspace root
- AND if Tier 2 is absent, it evaluates Tier 3 root manifest heuristics in order:
- AND if Tier 3 detects no matching manifest, it proceeds to Tier 4: logs an advisory warning and skips compilation without failing

#### Scenario: [CASCADE-03] Pre-flight clean git working tree assertion
- GIVEN a workspace with modified, unstaged, or untracked files
- WHEN an operator or subagent invokes `scripts/codemod.sh --script <path>`
- THEN Step 1 intercepts the command via `git status --porcelain`
- AND it aborts execution immediately with exit code 1, emitting an error detailing uncommitted files without modifying the workspace

#### Scenario: [CASCADE-04] Deterministic auto-rollback on compiler verification failure
- GIVEN an AST transformer that introduces a syntax error, missing import, or typing violation
- WHEN the resolved compiler command in Step 3 exits with a non-zero exit code
- THEN `scripts/codemod.sh` logs an `[AUTO-ROLLBACK]` error message
- AND it automatically triggers `git checkout -- .` and `git clean -fd`
- AND it restores the workspace to its exact clean pre-flight state and exits with code 1

#### Scenario: [CASCADE-05] Dry-run mode diff inspection and guaranteed rollback
- GIVEN an operator evaluating a codemod transform
- WHEN `scripts/codemod.sh --script <path> --dry-run` is invoked
- THEN Step 2 executes the transformer
- AND Step 3 prints the preview diff via `git diff --stat` (and `git diff` if verbose)
- AND it executes `git checkout -- .` and `git clean -fd` to guarantee zero persistent changes on disk, exiting with code 0

#### Scenario: [ERR-CASCADE-01] Missing or non-existent transformer script path rejection
- GIVEN an invocation of `scripts/codemod.sh`
- WHEN the `--script` flag is omitted or points to a non-existent file path
- THEN `scripts/codemod.sh` rejects the invocation with exit code 1
- AND it displays actionable usage instructions without modifying the workspace or invoking git commands

#### Scenario: [ERR-CASCADE-02] Transformer script runtime execution failure rollback
- GIVEN a transformer script that raises a runtime exception or unhandled exit code in Step 2
- WHEN `scripts/codemod.sh` executes the runner
- THEN the script intercepts the non-zero exit code of the transformer
- AND it immediately executes `git checkout -- .` and `git clean -fd`
- AND it exits with the failing transformer exit code, preventing partial or corrupt AST file writes from lingering on disk

#### Scenario: [ERR-CASCADE-03] Non-git repository execution rejection
- GIVEN a working directory that is not inside an initialized Git repository
- WHEN `scripts/codemod.sh --script transformer.py` is invoked
- THEN Step 1 intercepts the command via `git rev-parse --is-inside-work-tree`
- AND it aborts immediately with exit code 1 emitting an error indicating a Git repository is required
- AND zero file modifications or untracked changes are made

#### Scenario: [ERR-CASCADE-04] Missing runner executable in PATH aborts before file mutation
- GIVEN a transformer script requiring a runtime not installed or missing from `PATH` (such as `go` runtime for a `.go` transformer)
- WHEN `scripts/codemod.sh` resolves the auto-detected runner
- THEN it checks for runner availability via `command -v <runner>`
- AND if the runner executable is not found in `PATH`, it terminates immediately with exit code 1 emitting a missing runtime error
- AND it halts before executing Step 2 without modifying or corrupting workspace files

#### Scenario: [EDGE-CASCADE-01] Multi-manifest workspace precedence resolution
- GIVEN a hybrid polyglot monorepo containing both `package.json` and `pyproject.toml`
- WHEN `scripts/codemod.sh --script transformer.py` is invoked without `--compiler-check`
- THEN the cascade prioritizes the toolchain matching the transformer script language (Python -> `python3 -m mypy .`)
- AND it executes the language-appropriate verification check deterministically

#### Scenario: [EDGE-CASCADE-02] Preserving untracked files outside workspace during auto-rollback
- GIVEN untracked files ignored by `.gitignore` in the target repository
- WHEN an AST transformer fails verification triggering Step 3 auto-rollback
- THEN `scripts/codemod.sh` executes `git checkout -- .` and `git clean -fd`
- AND tracked files modified by the transformer are reverted to clean HEAD
- AND ignored files listed in `.gitignore` are preserved without unintended data loss

### Requirement: Zero-Dependency Python AST Transformer Blueprint
The `skills/codemod/resources/python-ast-transformer.py` resource MUST provide a standalone, zero-external-dependency macro-refactoring template using strictly Python 3 standard library `ast.NodeTransformer` and `ast.unparse()`, capable of performing symbol renaming, import rewriting, and parameter updates across codebases in <2 seconds without pip dependencies.

#### Scenario: [PY-AST-01] Zero-dependency stdlib Python AST parsing and unparsing
- GIVEN the template `skills/codemod/resources/python-ast-transformer.py`
- WHEN executed by `python3` in a pristine Python environment without third-party pip packages installed
- THEN the script imports only Python 3 standard library modules (`ast`, `argparse`, `pathlib`, `sys`)
- AND it successfully parses target Python source files into `ast.AST` nodes and re-emits formatted Python code via `ast.unparse()`

#### Scenario: [PY-AST-02] Codebase-wide symbol and function renaming in under two seconds
- GIVEN a Python codebase with 50+ files containing calls to a target function or class
- WHEN `python3 skills/codemod/resources/python-ast-transformer.py --target "**/*.py" --rename-symbol "old_func:new_func"` is executed
- THEN the `ast.NodeTransformer` visits all `ast.FunctionDef`, `ast.Name`, and `ast.Attribute` nodes matching `old_func`
- AND it updates symbol identifiers to `new_func` across all target files
- AND total wall-clock transformation completes in under 2.0 seconds

#### Scenario: [PY-AST-03] Import statement rewriting and module path mutation
- GIVEN Python source files containing legacy imports (`from old_module import helper`, `import old_module`)
- WHEN the transformer executes import mutation rules
- THEN it visits `ast.Import` and `ast.ImportFrom` nodes
- AND it rewrites module paths and imported aliases cleanly while preserving unmodified imports
- AND the resulting unparsed files contain valid Python syntax without corrupting comments or module docstrings

#### Scenario: [PY-AST-04] Function signature and parameter list modification
- GIVEN function definitions requiring parameter reordering, addition of default arguments, or parameter deprecation
- WHEN the transformer processes target `ast.FunctionDef` nodes
- THEN it safely mutates the `args` attribute (`ast.arguments`)
- AND it correctly generates updated parameter signatures compatible with Python 3.10+ typing syntax

#### Scenario: [ERR-PY-AST-01] Syntax error handling in target source files
- GIVEN a target Python source file containing unparseable syntax errors
- WHEN the AST transformer attempts to parse the file via `ast.parse()`
- THEN the transformer catches the `SyntaxError` exception
- AND it logs a structured error with line and column numbers to stderr without crashing unhandled
- AND it exits with non-zero exit code, triggering auto-rollback in `scripts/codemod.sh`

#### Scenario: [ERR-PY-AST-02] Malformed transformation CLI argument rejection
- GIVEN an invocation of `skills/codemod/resources/python-ast-transformer.py`
- WHEN CLI arguments contain invalid formats (such as `--rename-symbol` missing the colon delimiter or empty `--target`)
- THEN the script catches the argument validation error
- AND it prints actionable syntax usage to stderr and exits with code 1
- AND zero files are modified

#### Scenario: [ERR-PY-AST-03] Target file write permission error handling
- GIVEN a target Python source file with read-only permissions preventing modification
- WHEN the transformer attempts to overwrite the transformed AST to disk
- THEN the script catches `PermissionError` or `OSError`
- AND it logs a structured error indicating the inaccessible file path to stderr
- AND it exits with non-zero exit code to trigger immediate auto-rollback in `scripts/codemod.sh`

#### Scenario: [EDGE-PY-AST-01] Preservation of top-level docstrings and shebang lines
- GIVEN a Python file beginning with a `#!/usr/bin/env python3` shebang and a module-level docstring
- WHEN transformed and re-emitted via `ast.unparse()`
- THEN the transformer preserves the top-level docstring and restores the shebang header
- AND the transformed file remains executable with identical permissions

#### Scenario: [EDGE-PY-AST-02] Idempotent transformation across consecutive runs
- GIVEN a codebase transformed by `skills/codemod/resources/python-ast-transformer.py`
- WHEN the same transformer is executed a second time with identical CLI flags
- THEN the transformer processes target files and detects that AST nodes already reflect the target state
- AND it completes with 0 additional diff lines (`git diff` remains empty) and exits with code 0

#### Scenario: [EDGE-PY-AST-03] Zero-match target glob handling
- GIVEN a `--target` glob pattern that matches zero files in the workspace (such as `nonexistent/**/*.py`)
- WHEN `skills/codemod/resources/python-ast-transformer.py` executes
- THEN it logs an informational message indicating zero matching files found
- AND it exits cleanly with code 0 without raising unhandled exceptions

### Requirement: Dual-Mode Python Scenario Fixture Engine
The `skills/scenario/resources/factory-template.py` resource MUST provide type-safe, dual-mode fixture generation for Python domain models, supporting in-memory mocks (`--memory`) for Pydantic v2 `BaseModel` and relational database seeders (`--db`) for SQLAlchemy 2.0 and SQLModel with deterministic sequence numbering and topological foreign-key sorting.

#### Scenario: [PY-SCEN-01] Deterministic sequence numbering and test isolation reset
- GIVEN the factory engine in `skills/scenario/resources/factory-template.py`
- WHEN a factory generator utilizes `sequence(lambda n: f"user_{n}@example.com")`
- THEN successive calls produce deterministic, monotonically increasing values (`user_1@example.com`, `user_2@example.com`)
- AND when `reset_sequences()` is invoked during test tear-down or setup
- THEN the sequence counter resets to 1, guaranteeing repeatable, isolated test fixture state

#### Scenario: [PY-SCEN-02] In-memory fixture generation for Pydantic v2 models (--memory)
- GIVEN a Pydantic v2 domain model (`class UserModel(BaseModel): ...`)
- WHEN the operator or subagent generates an in-memory factory via `/scenario --memory`
- THEN the engine creates a typed factory function returning validated Pydantic model instances
- AND optional override kwargs dynamically merge with default attributes before instantiation
- AND invalid types or missing required fields raise Pydantic `ValidationError` at the boundary

#### Scenario: [PY-SCEN-03] Relational database seeder generation with foreign-key topology (--db)
- GIVEN relational domain models in SQLAlchemy 2.0 or SQLModel with foreign-key relationships (e.g. `Tenant` -> `User` -> `Project`)
- WHEN `/scenario --db` generates the database seeder script
- THEN the seeder analyzes model dependency graphs and sorts table insertions in topological foreign-key order
- AND parent entities (`Tenant`) are seeded and committed before child entities (`User`, `Project`)
- AND primary key references are dynamically propagated to child foreign-key columns

#### Scenario: [EDGE-PY-SCEN-01] Circular foreign-key relationship detection and resolution
- GIVEN relational models with mutually dependent foreign keys or self-referential relationships (e.g. `User.manager_id` referencing `User.id`)
- WHEN the topological sorter analyzes the model graph
- THEN it detects the circular or self-referential dependency
- AND it emits a two-pass insertion strategy (insert record with null foreign key, then update reference post-commit)
- AND it executes without foreign-key constraint violations

#### Scenario: [EDGE-PY-SCEN-02] Thread-safe sequence generation under concurrent execution
- GIVEN a multi-threaded test environment invoking factory `sequence()` simultaneously across worker threads
- WHEN multiple threads request sequential values concurrently
- THEN sequence generation is protected by an internal lock (`threading.Lock`)
- AND all returned sequence numbers are strictly unique and monotonically incremented without duplicate values or race conditions

#### Scenario: [ERR-PY-SCEN-01] Schema validation failure on invalid factory override attributes
- GIVEN a generated factory for a Pydantic model with strict field types (e.g., `age: int`)
- WHEN an in-memory test attempts to create a fixture with an invalid type override (e.g., `user_factory(age="invalid")`)
- THEN the factory execution raises a validation error immediately
- AND the exception message identifies the invalid attribute path and expected type without silent truncation

#### Scenario: [ERR-PY-SCEN-02] Unregistered factory dependency error in scenario composer
- GIVEN a scenario composition using `create_scenario`
- WHEN a required entity relationship references a factory name not registered in the factory registry
- THEN the scenario engine raises a descriptive `KeyError` or `ValueError` specifying the missing factory key
- AND it provides an actionable error message listing registered factory names

#### Scenario: [ERR-PY-SCEN-03] Database transaction rollback on persistence constraint failure
- GIVEN a relational database seeding operation via `--db`
- WHEN a database insert triggers an integrity error (such as unique constraint violation or disconnected session)
- THEN the seeder catches the database exception
- AND it executes `session.rollback()` on the active SQLAlchemy session
- AND it re-raises the failure with entity details without leaving uncommitted partial transactions in the database connection

### Requirement: Polyglot Threat Vector Matrix in Security Auditor & Code Reviewer
The `agents/security-auditor.md` and `agents/code-reviewer.md` manifests MUST generalize the 5 full-stack vulnerability threat vectors across TypeScript, Python, Go, and Rust ecosystems, evaluating staged diffs for tenancy isolation, unauthenticated endpoints, boundary schema validation, mass assignment, and client secret leaks regardless of target language.

#### Scenario: [SEC-POLY-01] Polyglot Tenancy & BOLA/IDOR evaluation
- GIVEN staged diffs containing database queries across ORM or query layers (Prisma or Drizzle in TS, SQLAlchemy or Django in Python, GORM or sqlc in Go, SQLx or Diesel in Rust)
- WHEN `agents/security-auditor.md` audits the changeset
- THEN it verifies that every mutation or sensitive query filters by verified tenant or session credentials
- AND it flags any mutation filtering solely by an unverified caller-supplied identifier as a Critical BOLA/IDOR finding

#### Scenario: [SEC-POLY-02] Polyglot unauthenticated boundary endpoint detection
- GIVEN exported API endpoints across server frameworks (Next.js Server Actions, FastAPI or Flask route functions, Gin or Echo handlers, Axum or Actix handlers)
- WHEN the security auditor inspects endpoint definitions
- THEN it flags any route or server action modifying state without explicit authentication dependency injection, middleware binding, or session verification
- AND it assigns a High severity rating requiring blocking remediation

#### Scenario: [SEC-POLY-03] Polyglot boundary schema validation enforcement
- GIVEN external untrusted payloads entering backend handlers across ecosystems
- WHEN diffs are audited by the security auditor or code reviewer
- THEN it verifies that untrusted data is parsed through runtime validation schemas (Zod in TS, Pydantic v2 in Python, `go-playground/validator` in Go, Serde with validation in Rust)
- AND it flags blind type casts or unvalidated request parsing as review-blocking defects

#### Scenario: [SEC-POLY-04] Polyglot mass assignment prevention
- GIVEN database creation or update operations in staged diffs
- WHEN the auditor inspects request payload binding
- THEN it flags unsafe unpacking of untrusted payloads into database models (`{ ...payload }` in TS, `Model(**payload.model_dump())` in Python, `json.Unmarshal` directly into ORM structs in Go)
- AND it mandates explicit schema field allowlists before database persistence

#### Scenario: [SEC-POLY-05] Polyglot client secret exposure detection
- GIVEN frontend or client-side assets across frameworks
- WHEN the auditor scans staged files
- THEN it detects private server keys, database connection strings, or cloud tokens referenced in client bundles, Docker build arguments, or public configuration objects
- AND it flags the leak as a Critical blocking finding

#### Scenario: [ERR-SEC-POLY-01] Auditor blocking gate on polyglot security findings
- GIVEN a code diff containing a Critical or High polyglot security violation
- WHEN `agents/security-auditor.md` generates its audit report
- THEN the audit verdict is marked as `FAIL`
- AND the coordinator halts the `/pr` pipeline, preventing pull request generation until the vulnerability is remediated

#### Scenario: [ERR-SEC-POLY-02] Empty or malformed diff input handling
- GIVEN an audit request dispatched to `agents/security-auditor.md`
- WHEN the provided git diff is empty or does not contain valid unified diff hunks
- THEN the auditor emits a clear status message indicating no reviewable code changes detected
- AND it requests valid diff context rather than emitting a false-green `PASS` or crashing

#### Scenario: [EDGE-SEC-POLY-01] Legitimate public endpoint recognition via explicit architectural annotation
- GIVEN a public HTTP route handler (such as an OAuth callback or public healthcheck) lacking session authentication
- WHEN the file contains an explicit architectural exemption comment documenting why authentication is omitted
- THEN `agents/security-auditor.md` parses the exemption comment
- AND it logs an informational notice without raising a false-positive blocking `FAIL` verdict
- AND it still validates that input payloads entering the public handler undergo strict schema validation

#### Scenario: [EDGE-SEC-POLY-02] Multi-language changeset audit integrity without heuristic cross-contamination
- GIVEN a staged pull request modifying both Python backend endpoints and TypeScript frontend components
- WHEN `agents/security-auditor.md` executes the 5-vector audit
- THEN it evaluates Python files against Python heuristics (FastAPI auth dependencies, Pydantic parsing)
- AND it evaluates TypeScript files against TypeScript heuristics (Server Actions, Zod parsing)
- AND each file is evaluated against its respective ecosystem heuristics without dropping checks or cross-contaminating findings

### Requirement: Mechanical Plugin Integrity Validation for Polyglot Assets
The `scripts/internal/verify_integrity.py` validator MUST mechanically validate all polyglot templates and assets using Python 3 stdlib `ast.parse()` (`validate_python_template`), verify `rules/polyglot-standards.md` inclusion in `rules/AGENTS.md`, enforce rule size limits (<= 20,000 bytes and <= 150 lines), and validate internal link integrity across all polyglot documentation.

#### Scenario: [INTEG-POLY-01] Python template AST syntax validation via stdlib ast.parse()
- GIVEN template assets located under `skills/*/resources/*.py` or `templates/*.py`
- WHEN `scripts/internal/verify_integrity.py` executes `validate_templates`
- THEN it invokes `ast.parse()` on every `.py` template file
- AND it asserts that the template parses cleanly into a valid Python AST with zero syntax errors
- AND it records successful template validation in the integrity scan tally

#### Scenario: [INTEG-POLY-02] Master Composer polyglot rule inclusion validation
- GIVEN the plugin rules directory `rules/`
- WHEN `scripts/internal/verify_integrity.py` validates rule architecture (`validate_rules`)
- THEN it asserts that `rules/polyglot-standards.md` exists and is non-empty
- AND it verifies that `rules/AGENTS.md` contains the active Antigravity include directive `@[polyglot-standards](polyglot-standards.md)`
- AND it asserts that `rules/polyglot-standards.md` complies with the byte and line size ceiling

#### Scenario: [INTEG-POLY-03] Referential integrity of internal polyglot documentation links
- GIVEN markdown documents referencing polyglot ADRs, rules, and glossary definitions
- WHEN `scripts/internal/verify_integrity.py` validates internal links (`validate_all`)
- THEN it verifies that all relative links to `docs/adr/0045-*.md`, `rules/polyglot-standards.md`, and polyglot glossary anchors exist on disk
- AND it reports 0 broken internal links

#### Scenario: [ERR-INTEG-POLY-01] Rejection of syntactically invalid Python template assets
- GIVEN a `.py` resource template containing invalid Python syntax (e.g. unclosed parenthesis or invalid keyword)
- WHEN `validate_python_template` executes `ast.parse()` on the file
- THEN the validator catches `SyntaxError`
- AND it appends a `TEMPLATE_PYTHON_SYNTAX_ERROR` validation error specifying the exact file and line number
- AND `./scripts/verify-plugin-integrity.sh` exits with code 1

#### Scenario: [ERR-INTEG-POLY-02] Rejection of uncomposed polyglot rule file
- GIVEN `rules/polyglot-standards.md` exists on disk but is omitted from `rules/AGENTS.md`
- WHEN `validate_rules` runs
- THEN the validator detects the missing include directive
- AND it reports a `RULE_NOT_INCLUDED` validation error, preventing silent rule omission

#### Scenario: [ERR-INTEG-POLY-03] Empty Python template asset rejection
- GIVEN a Python template asset located under `skills/*/resources/*.py` or `templates/*.py`
- WHEN `scripts/internal/verify_integrity.py` executes `validate_python_template`
- THEN if the file content is empty or contains whitespace only
- AND the validator reports a `TEMPLATE_EMPTY` validation error
- AND `./scripts/verify-plugin-integrity.sh` exits with code 1

#### Scenario: [ERR-INTEG-POLY-04] Template file read or encoding failure detection
- GIVEN a template file with invalid non-UTF-8 encoding or restricted file read permissions
- WHEN `validate_python_template` attempts to read the file
- THEN the validator catches `UnicodeDecodeError` or `OSError`
- AND it appends a `FILE_READ_ERROR` validation error indicating the unreadable asset path
- AND validation terminates with exit code 1

#### Scenario: [ERR-INTEG-POLY-05] Rule byte size limit breach rejection
- GIVEN the rule file `rules/polyglot-standards.md`
- WHEN changes or additions cause its file size to reach or exceed 8,192 bytes (8 KB)
- THEN `scripts/internal/verify_integrity.py` detects that the byte size exceeds the progressive disclosure threshold
- AND it records a `RULE_SIZE_EXCEEDED` error and halts integrity verification with exit code 1

#### Scenario: [EDGE-INTEG-POLY-01] Python template placeholder syntax tolerance
- GIVEN a Python template containing intentional scaffold docstrings or type annotations
- WHEN `ast.parse()` processes the file
- THEN the template is authored with syntactically valid Python constructs (such as `...` ellipsis in function bodies or `pass`)
- AND `ast.parse()` succeeds without requiring runtime imports or external modules
