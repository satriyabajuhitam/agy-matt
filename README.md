# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin-4285F4?logo=google&logoColor=white)](./plugin.json)
[![Skills Suite](https://img.shields.io/badge/Skills-25%2F25%20(100%25)-success)](#the-25-engineering-skills)
[![TypeScript Rigor](https://img.shields.io/badge/TypeScript-Strict%20%2F%20Zero%20Any-blue?logo=typescript)](./rules/typescript-standards.md)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(Python%203%20%2B%20Bash)-brightgreen)](#-zero-dependencies--reliability)
[![Integrity Tests](https://img.shields.io/badge/Tests-463%20Passing%20%2F%20100%25-success)](#-zero-dependencies--reliability)

Production-grade engineering operating system from Matt Pocock (Total TypeScript & AI Hero) ported, hardened, and optimized as a standalone **Google Antigravity Workspace Plugin (`plugin.json`)**.

Empowers developers and autonomous AI agents with a comprehensive development workflow featuring:
- **Living Specifications** (`docs/specs/<domain>/spec.md` with automated scenario preservation and Given/When/Then contracts)
- **8 Dedicated Subagents** (`spec-implementer`, `code-reviewer`, `bug-diagnoser`, `primary-researcher`, `design-explorer`, `prototype-builder`, `issue-triager`, `security-auditor`)
- **Parallel Git Worktree Swarms** (`Workspace: "share"`) with automated test environment provisioning and cleanup
- **Two-Axis Code Review & Security Auditing** (13 Fowler code smells, specification conformance, and defense-in-depth security checks)
- **Deterministic Quality Gates** (`hooks.json`) enforcing test-driven development and TypeScript compiler verification
- **Prompt Discipline & Structured Briefs** preventing agent drift and ensuring predictable execution
- **Clean Standalone Distribution** (zero configuration, no `.gitignore` pollution, single-command installer)
- **Zero External Dependencies** running entirely on POSIX Bash and Python 3 standard library

---

## 📐 End-to-End Workflow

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
        PR --> R["/retro<br/>(Workflow Retrospective)"]
    end
```

---

## ⚡ Quickstart & Installation

`agy-matt` is designed as a **Workspace Plugin** that lives directly inside your project root (`.agents/plugins/agy-matt/`). This keeps every project completely self-contained, preserves token context, and prevents rules from spilling into unrelated repositories.

---

### Method 1: Instant One-Liner (Recommended)

Run this single command from your project root to download and set up the workspace-scoped plugin bundle from GitHub:

```bash
curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash
```

---

### Method 2: Local Setup Script (`scripts/enable-in-project.sh` / `install.sh`)

If you have cloned this repository locally, you can enable it in any project using the workspace installer:

#### Standalone Copy (Default, `--copy`)
Copies the self-contained 11-asset plugin bundle into your target project's `.agents/plugins/agy-matt` directory without `.gitignore` pollution:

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

---

### Verify Installation

Check that the plugin is properly installed and recognized:

```bash
./scripts/enable-in-project.sh /path/to/my-project --verify
```

---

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

---

### How to Use

1. **Start a Session**: Open your project in Google Antigravity.
2. **Launch the Router**: Type `/ask-matt` in the chat to see available workflows, get step-by-step guidance, and choose the right skill for your task!

---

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

## The 25 Engineering Skills

The suite provides 25 focused engineering skills across 6 categories:

### 🚀 1. Getting Started (2 Skills)
- **[`setup-matt-pocock-skills`](./skills/setup-matt-pocock-skills/)**: Configure issue trackers (`gh`, `glab`, or local markdown), triage labels, and project documentation layout.
- **[`ask-matt`](./skills/ask-matt/)**: Master Flow Router providing contextual recommendations, phase guidance, and starter prompts.

### 🔄 2. Main Flow (6 Skills)
The core path from idea to reviewed, tested, and released code:
- **[`grill-with-docs`](./skills/grill-with-docs/)**: Structured interview to stress-test designs while maintaining the project glossary (`GLOSSARY.md`) and architectural decisions (`docs/adr/`).
- **[`to-spec`](./skills/to-spec/)**: Author comprehensive specifications, supporting both greenfield living specifications and brownfield change deltas (`--delta`) with Given/When/Then scenarios.
- **[`to-tickets`](./skills/to-tickets/)**: Deconstruct specifications into an executable task graph (DAG) of tracer-bullet tickets with dependency mapping.
- **[`implement`](./skills/implement/)**: Single-ticket execution engine enforcing test-driven development (TDD), compiler verification, and code review.
- **[`code-review`](./skills/code-review/)**: Two-axis review engine evaluating coding standards (13 Fowler smells baseline) and specification conformance via isolated subagents.
- **[`retro`](./skills/retro/)**: Session retrospective tool identifying development friction and creating automated quality checks or hooks (`hooks.json`).

### 🧭 3. Shaping (3 Skills)
Explore foggy problems and validate concepts before building:
- **[`wayfinder`](./skills/wayfinder/)**: Navigate complex initiatives with visual decision maps and exploratory tickets.
- **[`prototype`](./skills/prototype/)**: Build quick throwaway spikes (interactive HTML demos or UI variant switchers) to settle technical questions empirically.
- **[`research`](./skills/research/)**: Background fact-finding agent investigating primary documentation and capturing cited technical notes.

### ⚙️ 4. Engineering (8 Skills)
Specialized engineering utilities and automation:
- **[`improve-codebase-architecture`](./skills/improve-codebase-architecture/)**: Scan the codebase to identify opportunities for deeper module design and generate Before/After visual reports.
- **[`diagnosing-bugs`](./skills/diagnosing-bugs/)**: Systematic debugging workflow with deterministic reproduction commands and targeted diagnostic probes.
- **[`triage`](./skills/triage/)**: Triage inbound issues and pull requests, verify claims, check for duplicates, and generate actionable briefs.
- **[`wizard`](./skills/wizard/)**: Interactive script generator for manual tasks (cloud setup, credential configuration, environment variables).
- **[`implement-spawn`](./skills/implement-spawn/)**: Programmatic one-way tab spawner and ticket orchestration engine for the Command Center. Automates fresh conversation tab creation via `agentapi new-conversation`, enforces pre-flight reconcile, atomic claim tokens, and filesystem background watcher (`--watch`) for reactive auto-chaining.
- **[`codemod`](./skills/codemod/)**: Fast TypeScript AST transformer with automated safety rollback on compiler errors.
- **[`scenario`](./skills/scenario/)**: Generate type-safe test fixtures and state seeders directly from domain models.
- **[`security-audit`](./skills/security-audit/)**: Pre-release security auditor checking code diffs against 5 full-stack threat vectors (IDOR, authorization, input validation, mass assignment, secret leaks).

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

`agy-matt` includes 8 specialized subagents ready to handle delegated tasks without context contamination:

- **[`spec-implementer`](./agents/spec-implementer.md)**: Builds single tickets in isolated Git worktrees with strict TDD.
- **[`code-reviewer`](./agents/code-reviewer.md)**: Independent reviewer evaluating standards and specification conformance side-by-side.
- **[`bug-diagnoser`](./agents/bug-diagnoser.md)**: Isolates and reproduces bugs with minimal reproduction commands.
- **[`primary-researcher`](./agents/primary-researcher.md)**: Investigates primary sources (official docs, RFCs, GitHub) and writes cited notes.
- **[`design-explorer`](./agents/design-explorer.md)**: Explores interface designs and compares trade-offs (Design It Twice pattern).
- **[`prototype-builder`](./agents/prototype-builder.md)**: Builds rapid HTML prototypes or UI variants on temporary branches.
- **[`issue-triager`](./agents/issue-triager.md)**: Evaluates inbound issues, verifies claims, and produces structured briefs.
- **[`security-auditor`](./agents/security-auditor.md)**: Audits staged code changes for security vulnerabilities before release.

---

## Engineering Rules & Quality Standards (`rules/`)

The plugin automatically configures proven engineering standards for AI agents operating in your project:
- **[`rules/AGENTS.md`](./rules/AGENTS.md)**: Central rules entrypoint composing all standards.
- **[`rules/typescript-standards.md`](./rules/typescript-standards.md)**: Strict TypeScript rigor: zero `any`, runtime boundary parsing with schemas, and no syntax-repeating comments.
- **[`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md)**: Behavioral safeguards: no placeholder code truncation, mandatory read-before-write inspection, and automated test scenario preservation.
- **[`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md)**: Automated delegation triggers and structured subagent brief format.
- **[`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md)**: Red-Green-Refactor testing at public seams with zero mocking of internal details.
- **[`rules/architectural-principles.md`](./rules/architectural-principles.md)**: Deep module design, deletion test, and structured project knowledge (`GLOSSARY.md`, architectural decisions, and living specifications).
- **[`rules/prompt-engineering-discipline.md`](./rules/prompt-engineering-discipline.md)**: Session hygiene and context budget management.

---

## 🧪 Zero Dependencies & Reliability

`agy-matt` requires **zero external packages** (no `npm install`, no external `pip` packages). It runs entirely on the standard Python 3.10+ library and POSIX Bash.

To verify the plugin installation and run the internal validation suite:

```bash
# Verify plugin integrity (skills, agents, schemas, and links):
./scripts/verify-plugin-integrity.sh

# Run specification engine tests:
python3 -m unittest tests/test_spec_engine.py
bash tests/test_spec_reconciliation.sh
```

---

## Authoritative Documentation

- **System Architecture**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Roadmap & Progress**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Domain Vocabulary**: [`GLOSSARY.md`](./GLOSSARY.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
