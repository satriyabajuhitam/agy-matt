# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin-4285F4?logo=google&logoColor=white)](./plugin.json)
[![Skills Suite](https://img.shields.io/badge/Skills-Modular%20Suite-success)](#engineering-skills-skills)
[![Polyglot Rigor](https://img.shields.io/badge/Polyglot-TS%20%7C%20Python%20%7C%20Go%20%7C%20Rust-blue)](./rules/AGENTS.md)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(Python%203%20%2B%20Bash)-brightgreen)](#-zero-dependencies--reliability)

Production-grade engineering operating system from Matt Pocock (Total TypeScript & AI Hero) ported, hardened, and optimized as a standalone **Google Antigravity Workspace Plugin (`plugin.json`)**.

Empowers developers and autonomous AI agents with a comprehensive development workflow featuring:
- **Living Specifications** (`docs/specs/<domain>/spec.md` with additive scenario preservation and Given/When/Then contracts)
- **Dedicated Subagents** (`spec-implementer`, `code-reviewer`, `bug-diagnoser`, `primary-researcher`, `design-explorer`, `prototype-builder`, `issue-triager`, `security-auditor`)
- **Parallel Git Worktree Swarms** (`Workspace: "share"`) with automated test environment provisioning and cleanup
- **Two-Axis Code Review & Security Auditing** (13 Fowler code smells, specification conformance, and defense-in-depth security checks)
- **Deterministic Quality Gates** (`hooks.json`) enforcing test-driven development and polyglot static analysis
- **Prompt Discipline & Structured Briefs** preventing agent drift and ensuring predictable execution
- **Clean Standalone Distribution** (workspace-scoped 9-asset bundle, no `.gitignore` pollution, single-command installer)
- **Zero External Dependencies** running entirely on POSIX Bash and Python 3 standard library

---

## 📐 End-to-End Main Flow

```mermaid
flowchart LR
    subgraph Shaping ["1. Shaping & Exploration"]
        W["/wayfinder<br/>(Fog Navigation)"] --> P["/prototype<br/>(Fast Spikes)"]
        P --> G["/grill-with-docs<br/>(Interview & Architecture)"]
    end

    subgraph Specification ["2. Specification"]
        G --> TS["/to-spec<br/>(Living Specs & Deltas)"]
        TS --> TT["/to-tickets<br/>(Task Graph DAG)"]
    end

    subgraph Implementation ["3. Autonomous Implementation"]
        TT --> ISP["/implement-spawn<br/>(Command Center Tabs)"]
        TT --> NSW["Native /swarm<br/>(Opt-in Parallel)"]
        ISP --> I["/implement<br/>(Single TDD Slice)"]
        TT --> I
    end

    subgraph Verification ["4. Review & Release"]
        NSW & I --> CR["/code-review<br/>(Standards vs Spec)"]
        CR --> SA["/security-audit<br/>(Security Review)"]
        SA --> PR["/pr<br/>(Spec Reconcile & PR)"]
    end
```

*(Note: `/retro` is an on-demand Engineering Operation invoked outside the 3-stage Main Flow, which terminates cleanly at `/pr`.)*

---

## ⚡ Quickstart & Installation

`agy-matt` is designed as a **Workspace Plugin** that lives directly inside your project root (`.agents/plugins/agy-matt/`). This keeps every project self-contained, preserves token context, and prevents rules from spilling into unrelated repositories.

### Method 1: Instant One-Liner (Recommended)

Run this single command from your project root to download and set up the workspace-scoped plugin bundle from GitHub:

```bash
curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash
```

### Method 2: Local Setup Script (`scripts/enable-in-project.sh` / `install.sh`)

If you have cloned this repository locally, you can enable it in any project using the workspace installer:

#### Standalone Copy (Default, `--copy`)
Copies the self-contained **9-asset runtime bundle** (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills/`, `agents/`, `rules/`, `scripts/`, `templates/`) into your target project's `.agents/plugins/agy-matt` directory without `.gitignore` pollution:

```bash
# From within the agy-matt directory:
./scripts/enable-in-project.sh /path/to/my-project --copy
# Or via root installer:
./install.sh --project /path/to/my-project --copy
```

#### Git Submodule (`--submodule`)
Adds the plugin as a standard Git submodule:

```bash
./scripts/enable-in-project.sh /path/to/my-project --submodule
```

### Verify Installation

Check that the plugin is properly installed and passes native validation:

```bash
./scripts/enable-in-project.sh /path/to/my-project --verify
```

### Updating from GitHub

All installations and updates pull directly from GitHub (`satriyabajuhitam/agy-matt`) into workspace-scoped `.agents/plugins/agy-matt`:

```bash
# Built-in atomic per-project self-update (recommended inside any consumer workspace):
.agents/plugins/agy-matt/scripts/agy-matt update

# Or re-install/update current project directly from GitHub:
curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash

# Update all projects containing .agents/plugins/agy-matt under a workspace root:
curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- --update-projects /path/to/workspaces
```

### How to Use

1. **Start a Session**: Open your project in Google Antigravity.
2. **Launch the Router**: Type `/ask-matt` in the chat to see available workflows, get step-by-step guidance, and choose the right skill for your task!

### Uninstallation

To remove `agy-matt` from your project or clean up legacy global installations:

```bash
# For Standalone Copy:
./uninstall.sh --project /path/to/my-project

# For Submodule Mode:
git submodule deinit -f .agents/plugins/agy-matt
git rm -f .agents/plugins/agy-matt

# Purge legacy global plugin and CLI installation artifacts:
./uninstall.sh --purge-global
```

---

## Engineering Skills (`skills/`)

The suite provides focused engineering skills organized across 6 categories:

### 🚀 1. Getting Started (2 Skills)
- **[`setup-matt-pocock-skills`](./skills/setup-matt-pocock-skills/)**: Configure issue trackers (`gh`, `glab`, or local markdown), triage labels, and project documentation layout.
- **[`ask-matt`](./skills/ask-matt/)**: Master Flow Router providing contextual recommendations, phase guidance, and starter prompts.

### 🔄 2. Main Flow (5 Skills)
The core 3-stage path from idea to reviewed, tested, and released code:
- **[`grill-with-docs`](./skills/grill-with-docs/)**: Structured interview to stress-test designs while maintaining `GLOSSARY.md` and `docs/adr/`.
- **[`to-spec`](./skills/to-spec/)**: Author comprehensive specifications, supporting greenfield living specs and brownfield deltas (`--delta`) with Given/When/Then scenarios.
- **[`to-tickets`](./skills/to-tickets/)**: Deconstruct specifications into an executable task graph (DAG) of tracer-bullet tickets with dependency mapping.
- **[`implement`](./skills/implement/)**: Single-ticket execution engine enforcing test-driven development (TDD), polyglot verification, and code review.
- **[`code-review`](./skills/code-review/)**: Two-axis review engine evaluating coding standards (13 Fowler smells baseline) and specification conformance via isolated subagents.

### 🧭 3. Shaping (3 Skills)
Explore foggy problems and validate concepts before building:
- **[`wayfinder`](./skills/wayfinder/)**: Navigate complex initiatives with visual decision maps and exploratory tickets.
- **[`prototype`](./skills/prototype/)**: Build quick throwaway spikes (interactive HTML demos or UI variant switchers) to settle technical questions empirically.
- **[`research`](./skills/research/)**: Background fact-finding agent investigating primary documentation and capturing cited technical notes.

### ⚙️ 4. Engineering (9 Skills)
Specialized engineering utilities, orchestration, and operations:
- **[`improve-codebase-architecture`](./skills/improve-codebase-architecture/)**: Scan the codebase for deeper module design opportunities and render visual reports via native `generative_ui` / HTML Artifacts.
- **[`diagnosing-bugs`](./skills/diagnosing-bugs/)**: Systematic debugging workflow with deterministic reproduction commands and targeted diagnostic probes.
- **[`triage`](./skills/triage/)**: Triage inbound issues and pull requests, verify claims, check for duplicates, and generate actionable briefs.
- **[`wizard`](./skills/wizard/)**: Interactive script generator for manual tasks (cloud setup, credential configuration, environment variables).
- **[`implement-spawn`](./skills/implement-spawn/)**: Programmatic one-way tab spawner and ticket orchestration engine for the Command Center with pre-flight reconcile, atomic claim tokens, and `--watch` worker quiescence detection.
- **[`codemod`](./skills/codemod/)**: Polyglot AST transformation engine (TypeScript `ts-morph` and Python `LibCST` / stdlib `ast`) with automated 3-step safety rollback on verification errors.
- **[`scenario`](./skills/scenario/)**: Generate type-safe test fixtures and state seeders (`--memory` / `--db`) directly from domain models.
- **[`security-audit`](./skills/security-audit/)**: Pre-release security auditor checking code diffs against 5 full-stack threat vectors (IDOR, authorization, input validation, mass assignment, secret leaks).
- **[`retro`](./skills/retro/)**: On-demand session retrospective auditing environment friction and generating workspace-owned `.agents/hooks.json` proposals while enforcing the Consumer Plugin Boundary Guard.

### 📚 5. Reference Skills (5 Skills)
Engineering principles and foundational patterns:
- **[`pr`](./skills/pr/)**: Pull request generator with living specification reconciliation, visual architecture summaries, and risk assessments.
- **[`codebase-design`](./skills/codebase-design/)**: Design principles for deep modules, interface simplicity, and the "Design It Twice" pattern.
- **[`domain-modeling`](./skills/domain-modeling/)**: Model domain vocabulary and evaluate architectural trade-offs.
- **[`grilling`](./skills/grilling/)**: Relentless design interview technique to uncover edge cases and unblock decisions.
- **[`tdd`](./skills/tdd/)**: Test-driven development methodology driving the red-green-refactor loop at public module interfaces.

### ⚡ 6. Productivity Skills (1 Skill)
- **[`writing-for-agents`](./skills/writing-for-agents/)**: Guidelines for authoring clean, effective markdown documentation that AI agents can parse and execute reliably.

---

## Dedicated Subagents (`agents/`)

`agy-matt` includes specialized subagents ready to handle delegated tasks without context contamination:

- **[`spec-implementer`](./agents/spec-implementer.md)**: Builds single tickets in isolated Git worktrees (`Workspace: "share"`) with strict TDD.
- **[`code-reviewer`](./agents/code-reviewer.md)**: Independent reviewer evaluating standards and specification conformance side-by-side.
- **[`bug-diagnoser`](./agents/bug-diagnoser.md)**: Isolates and reproduces bugs with minimal reproduction commands.
- **[`primary-researcher`](./agents/primary-researcher.md)**: Investigates primary sources (official docs, RFCs, GitHub) and writes cited notes.
- **[`design-explorer`](./agents/design-explorer.md)**: Explores interface designs and compares trade-offs (Design It Twice pattern).
- **[`prototype-builder`](./agents/prototype-builder.md)**: Builds rapid HTML prototypes or UI variants on temporary branches.
- **[`issue-triager`](./agents/issue-triager.md)**: Evaluates inbound issues, verifies claims, and produces structured briefs.
- **[`security-auditor`](./agents/security-auditor.md)**: Audits staged code changes for security vulnerabilities before release.

---

## Engineering Rules & Quality Standards (`rules/`)

Antigravity natively discovers 1-level rule files in `rules/` (`AGENTS.md` plus `trigger: glob` language rules):
- **[`rules/AGENTS.md`](./rules/AGENTS.md)**: Canonical always-on behavioral, swarm, and quality invariants entrypoint.
- **[`rules/typescript-standards.md`](./rules/typescript-standards.md)**: Strict TypeScript rigor (`*.ts, *.tsx`): zero `any`, schema boundary parsing, and scoped DOM assertions.
- **[`rules/python-standards.md`](./rules/python-standards.md)**: Strict Python rigor (`*.py`): `mypy --strict`, runtime boundary schemas, and bracketed `# type: ignore[...]`.
- **[`rules/go-standards.md`](./rules/go-standards.md)**: Go rigor (`*.go`): consumer-defined interfaces, `%w` error wrapping, and comma-ok assertions.
- **[`rules/rust-standards.md`](./rules/rust-standards.md)**: Rust rigor (`*.rs`): ownership/borrow discipline, `?` error propagation, and Serde boundary schemas.

---

## 🧪 Zero Dependencies & Reliability

`agy-matt` requires **zero external runtime packages** (no `npm install`, no external `pip` packages). It runs entirely on Python 3.10+ stdlib and POSIX Bash.

To verify plugin integrity, native `agy plugin validate --json`, routing evals, `mypy --strict`, and all test suites:

```bash
# Run full integrity gate and automated test suites:
./scripts/verify-plugin-integrity.sh --run-tests

# Or run specification engine tests directly:
python3 -m unittest tests/test_spec_engine.py
bash tests/test_spec_reconciliation.sh
```

Note on `.scratch/` workspace hygiene: active feature tracks and audit reports live in `.scratch/<feature-slug>/` (Tier 1), completed tracks are pruned post-merge (Tier 2), and throwaway local labs/caches should be cleaned regularly (Tier 3). See [`docs/agents/issue-tracker.md`](./docs/agents/issue-tracker.md) for the full 3-tier retention policy.

---

## Authoritative Documentation

- **System Architecture**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Roadmap & Progress**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Coding Standards**: [`CODING_STANDARDS.md`](./CODING_STANDARDS.md)
- **Domain Vocabulary**: [`GLOSSARY.md`](./GLOSSARY.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
