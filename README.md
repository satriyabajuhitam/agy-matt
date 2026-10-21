# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin-4285F4?logo=google&logoColor=white)](./plugin.json)
[![Skills Suite](https://img.shields.io/badge/Skills-25%2F25%20(100%25)-success)](#the-25-engineering-skills)
[![TypeScript Rigor](https://img.shields.io/badge/TypeScript-Strict%20%2F%20Zero%20Any-blue?logo=typescript)](./rules/typescript-standards.md)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(Python%203%20%2B%20Bash)-brightgreen)](#-zero-dependency-mechanical-integrity)
[![Integrity Tests](https://img.shields.io/badge/Tests-463%20Passing%20%2F%20100%25-success)](#-zero-dependency-mechanical-integrity)

Production-grade engineering operating system from Matt Pocock (Total TypeScript & AI Hero) ported, hardened, and optimized as a standalone **Google Antigravity Workspace Plugin (`plugin.json`)**.

Empowers developers and autonomous AI agents with a comprehensive development workflow featuring:
- **Living Specifications & Brownfield Delta Engine** (`docs/specs/<domain>/spec.md` with zero-dependency Additive Scenario Merging and OpenSpec grammar)
- **8 Dedicated Subagents** (`spec-implementer`, `code-reviewer`, `bug-diagnoser`, `primary-researcher`, `design-explorer`, `prototype-builder`, `issue-triager`, `security-auditor`)
- **Parallel Git Worktree Swarms** (`Workspace: "share"`) with automated test environment provisioning and hygiene pruning
- **Two-Axis Code Review & Pre-PR Security Auditing** (13 Fowler smells baseline, spec compliance, and 5-vector defense-in-depth)
- **Deterministic Lifecycle Hooks** (`hooks.json`) enforcing TDD and adaptive TypeScript compiler quality gates
- **Dual-Session Prompt Discipline & Structured Subagent Briefs** (Zero-Click Push Invariant)
- **Clean Standalone Distribution** (Zero `.gitignore` pollution, standalone physical bundle, or 1-line curl installer)
- **Zero-Dependency Mechanical Verification** (`./scripts/verify-plugin-integrity.sh`) scanning links, schemas, evals, and frontmatter

---

## 📐 End-to-End SDLC Architecture

```mermaid
flowchart LR
    subgraph Shaping ["1. Shaping & Inception"]
        W["/wayfinder<br/>(Fog DAG)"] --> P["/prototype<br/>(HTML Spike)"]
        P --> G["/grill-with-docs<br/>(ADR & Glossary)"]
    end

    subgraph Specification ["2. Specification"]
        G --> TS["/to-spec<br/>(Living Spec or Delta Spec)"]
        TS --> TT["/to-tickets<br/>(Tracer-Bullet DAG)"]
    end

    subgraph Implementation ["3. Autonomous Implementation"]
        TT --> IS["/implement-spec<br/>(Worktree Swarm)"]
        TT --> I["/implement<br/>(Single TDD Slice)"]
    end

    subgraph Verification ["4. Review & Release"]
        IS & I --> CR["/code-review<br/>(Standards vs Spec)"]
        CR --> SA["/security-audit<br/>(5 Threat Vectors)"]
        SA --> PR["/pr<br/>(Spec Reconcile & Evidence)"]
        PR --> R["/retro<br/>(Environment Audit)"]
    end
```

---

## ⚡ Quickstart & Installation Guide

Conforming to official [Google Antigravity Plugin Specifications](https://antigravity.google/docs/plugins/) and [ADR 0010](./docs/adr/0010-workspace-scoped-plugin-distribution.md), `agy-matt` is designed as a **Workspace-Scoped Plugin by Default**:
- **Why Workspace-Scoped?**: `agy-matt` packages 25 skills, 8 subagents, and 7 strict behavioral/TypeScript rules. Restricting the plugin strictly to target project roots (`.agents/plugins/agy-matt/`) prevents token context bloat, hook execution overhead, and rule intrusion on non-TypeScript projects (e.g., Python, Go, DevOps, or Markdown wikis). Global machine-level installation is officially classified as an anti-pattern.
- **Canonical Discovery Standard**: Placed directly inside `.agents/plugins/agy-matt/`, the plugin is automatically discovered across the Antigravity App, CLI (`agy`), and standalone IDE without requiring secondary configuration files (`plugins.json`).

---

### Method 1: Instant One-Liner Remote Installer (Recommended)

Run this command in any target project root to download and unpack the latest clean runtime bundle directly into `.agents/plugins/agy-matt`:

```bash
curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash
```

---

### Method 2: Local Activator (`scripts/enable-in-project.sh`)

For multi-repository workstations or local dogfooding, use the bundled activator script:

#### Option A: Clean Standalone Copy (Default Standard — [ADR 0012](./docs/adr/0012-clean-standalone-plugin-distribution.md))
Installs a self-contained runtime directory into `.agents/plugins/agy-matt/` with zero symlinks and zero `.gitignore` modifications. Fully safe to commit to version control for team portability:

```bash
# From within agy-matt pointing to target project:
./scripts/enable-in-project.sh /path/to/my-project

# Or run with explicit copy flag:
./scripts/enable-in-project.sh /path/to/my-project --copy
```

#### Option B: Local Development / Booster Mode (`--dev` / `--symlink`)
Best for active development across local sibling repositories (e.g., within `/srv/agy-workspaces/booster/`). Creates a machine-local symlink that updates in real-time, automatically adding an exclusion entry to `.gitignore`:

```bash
./scripts/enable-in-project.sh /path/to/my-project --dev
```

#### Option C: Collaborative Team Repositories (`--submodule`)
Adds `agy-matt` as a version-controlled Git submodule:

```bash
./scripts/enable-in-project.sh /path/to/my-project --submodule
```

---

### Diagnostic Verification

Verify the plugin installation and health status in any target project:

```bash
./scripts/enable-in-project.sh /path/to/my-project --verify
```

---

### Step 2: Launch & Workflow Navigation

1. **Open or Reload Session**: Open a session in your target project workspace.
2. **Run Master Router**: Type `/ask-matt` into the chat prompt to launch the Master Flow Router and explore available workflows.

---

### 🔄 Self-Hosting / Dogfooding

When developing inside the `agy-matt` repository itself, the plugin activates its own skills via a relative self-hosting symlink (`.agents/plugins/agy-matt -> ../..`). Running `./scripts/enable-in-project.sh .` automatically configures this link.

---

### 🧹 Uninstallation

To disable or remove `agy-matt` from a project:

```bash
# For Standalone Copy or Symlink Mode:
rm -rf .agents/plugins/agy-matt

# For Submodule Mode:
git submodule deinit -f .agents/plugins/agy-matt
git rm -f .agents/plugins/agy-matt
```

---

## The 25 Engineering Skills

The suite is organized into 6 cohesive categories:

### 🚀 1. Getting Started (2 Skills)
The essential scaffolding and flow navigation foundation:
- **[`setup-matt-pocock-skills`](./skills/setup-matt-pocock-skills/)**: Repository scaffolding for issue trackers (`gh`, `glab`, `.scratch/`), triage labels, and domain documentation layouts.
- **[`ask-matt`](./skills/ask-matt/)**: Master Flow Router ("Recommend and Stop") mapping situations to the exact engineering flow with visual Mermaid diagrams, living spec guidance, and phase boundary rules.

### 🔄 2. Main Flow (6 Skills)
The canonical path from concept to verified, reviewed, and retrospected software:
- **[`grill-with-docs`](./skills/grill-with-docs/)**: Stateful interview orchestrator running design grilling while maintaining `GLOSSARY.md` (Tier 1) and ADR records (`docs/adr/`, Tier 2).
- **[`to-spec`](./skills/to-spec/)**: Dual-mode specification synthesizer authoring Greenfield Living Specs (`docs/specs/<domain>/spec.md`) or Brownfield Delta Specs (`--delta`) with Given/When/Then scenarios.
- **[`to-tickets`](./skills/to-tickets/)**: Tracer-bullet DAG deconstructor mapping dependencies, expand-contract refactors, Ticket 01 `[PRUNE]` deletions, and Mermaid DAG task graphs.
- **[`implement`](./skills/implement/)**: Single-ticket execution engine enforcing "never reopen plan", TDD vertical slices, continuous `tsc` checks, and two-axis review.
- **[`code-review`](./skills/code-review/)**: Strict two-axis review engine auditing Standards (13 Fowler smells baseline) and Spec Conformance (Tripartite Spec Audit) via isolated subagents.
- **[`retro`](./skills/retro/)**: Agent environment auditor investigating friction across 7 categories and synthesizing deterministic Antigravity hooks (`hooks.json`).

### 🧭 3. Shaping (3 Skills)
Navigating uncertainty, establishing boundaries, and finding primary truths:
- **[`wayfinder`](./skills/wayfinder/)**: Decision-mapping engine for massive greenfield / foggy efforts with interactive Mermaid fog DAGs and prototype branches.
- **[`prototype`](./skills/prototype/)**: Throwaway spike engine settling design questions via Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher).
- **[`research`](./skills/research/)**: Delegated background fact-finding engine tracing primary sources into cited Markdown notes with bounded subagents.

### ⚙️ 4. Engineering (8 Skills)
High-leverage engineering utilities, macro-refactoring, and task graph orchestration:
- **[`improve-codebase-architecture`](./skills/improve-codebase-architecture/)**: Architectural survey engine proposing module deepening opportunities via standalone Before/After visual HTML reports.
- **[`diagnosing-bugs`](./skills/diagnosing-bugs/)**: Tight feedback loop for hard bugs, flakiness, and regressions with red-capable pass/fail commands and tagged probe instrumentation.
- **[`triage`](./skills/triage/)**: Inbound issue and external PR triage engine with 5-state machine, claim verification, and `.out-of-scope/` knowledge base.
- **[`wizard`](./skills/wizard/)**: Interactive bash wizard generator for human-only steps (secrets, cloud infra, OAuth, cutovers) with idempotent `.env` management.
- **[`implement-spec`](./skills/implement-spec/)**: Multi-ticket task graph orchestrator driving parallel worker subagents on Git worktrees (`Workspace: "share"`).
- **[`codemod`](./skills/codemod/)**: Targeted TypeScript Abstract Syntax Tree (AST) transformer (<2s execution) protected by a deterministic 3-step auto-rollback gate.
- **[`scenario`](./skills/scenario/)**: Dual-mode, type-safe fixture and state generator synthesizing TypeScript factory functions from ORM domain models (in-memory mocks and relational DB seeders).
- **[`security-audit`](./skills/security-audit/)**: Semantic defense-in-depth security auditor evaluating diffs and attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, boundary input validation, mass assignment, client secret leaks).

### 📚 5. Reference Skills (5 Skills)
Foundational vocabularies, architectural idioms, and engineering invariants:
- **[`pr`](./skills/pr/)**: Evidence-driven pull request generator with pre-PR living spec reconciliation (`verify-spec.sh --reconcile`), visual architecture summaries, and merge danger assessments.
- **[`codebase-design`](./skills/codebase-design/)**: Canonical vocabulary for deep modules, the deletion test, 4 dependency categories, and the "Design It Twice" pattern.
- **[`domain-modeling`](./skills/domain-modeling/)**: Active domain vocabulary modeling, glossary upkeep, and 3-gate ADR evaluations.
- **[`grilling`](./skills/grilling/)**: Structured interview engine with Design Trees, active Frontiers, and unblocked numbered rounds.
- **[`tdd`](./skills/tdd/)**: Test-driven development engine driving the red-green-refactor loop with vertical slicing and public seam contracts.

### ⚡ 6. Productivity Skills (1 Skill)
Meta-engineering and communication optimization for human-agent collaboration:
- **[`writing-for-agents`](./skills/writing-for-agents/)**: Reference discipline for authoring agent-consumed markdown (skills, `AGENTS.md`, context pointers). Governs the two loads, progressive disclosure, completion criteria, and no-op pruning.

---

## Dedicated Subagents (`agents/` — 8 Subagents)

- **[`spec-implementer`](./agents/spec-implementer.md)**: Autonomous ticket builder operating in isolated Git worktrees (`Workspace: "share"`), enforcing vertical slice TDD and zero-error compilation.
- **[`code-reviewer`](./agents/code-reviewer.md)**: Independent 2-axis reviewer auditing Standards violations (13 Fowler smells) and Spec conformance side-by-side.
- **[`bug-diagnoser`](./agents/bug-diagnoser.md)**: Isolated bug reproduction and minimal feedback loop explorer.
- **[`primary-researcher`](./agents/primary-researcher.md)**: Bounded fact-finding researcher tracing technical claims to high-trust Tier 1/2 primary sources and synthesizing cited markdown notes.
- **[`design-explorer`](./agents/design-explorer.md)**: Architectural interface designer exploring deep module abstractions and contrasting trade-offs for the Design It Twice pattern.
- **[`prototype-builder`](./agents/prototype-builder.md)**: Rapid throwaway spike builder constructing Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher) on isolated spike branches.
- **[`issue-triager`](./agents/issue-triager.md)**: Inbound issue and external PR triage auditor evaluating claims empirically, querying `.out-of-scope/` prior art, and producing actionable agent briefs.
- **[`security-auditor`](./agents/security-auditor.md)**: Dedicated semantic security auditor evaluating staged diffs and server attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, schema validation, mass assignment, client secret exposure).

---

## Rules Architecture & Master Composer (`rules/`)

The plugin enforces Total TypeScript rigor, living specification contracts, and Gemini behavior guardrails via the **Master Composer with Native Include Pattern** (`@[label](path)`):
- **[`rules/AGENTS.md`](./rules/AGENTS.md)**: Canonical entrypoint dynamically composing modular rules.
- **[`rules/prompt-engineering-discipline.md`](./rules/prompt-engineering-discipline.md)**: Dual-session architecture, session hygiene, anti-drift invariants, and context budget management.
- **[`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md)**: 8 automatic delegation triggers (Triggers A-H), Adversarial Interrogation Protocol, and the canonical 6-field Structured Subagent Brief contract.
- **[`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md)**: Anti-truncation, read-before-write inspection, anti-sycophancy, Empirical Question Classification Gate, and Anti-Scenario-Loss Invariant (Additive Scenario Discipline).
- **[`rules/typescript-standards.md`](./rules/typescript-standards.md)**: Zero tolerance on `any`, native inference over clutter, parse at boundaries with Zod, and strict cast bans.
- **[`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md)**: Red-Green-Refactor loop at verified public seams, zero internal mocking, and terminal output as truth.
- **[`rules/architectural-principles.md`](./rules/architectural-principles.md)**: Deep modules over shallow sprawl, deletion test, 3-Tier Knowledge Hierarchy (`GLOSSARY.md`, `docs/adr/`, `docs/specs/`), and never reopen settled plans.

---

## 🧪 Zero-Dependency Mechanical Integrity

The entire plugin platform relies exclusively on standard **POSIX Bash** and the **Python 3.10+ standard library** (zero `npm`, zero external `pip` packages). Mechanical correctness is verified deterministically across multiple layers:

```bash
# Run full plugin integrity validation (skills, agents, rules, schemas, and markdown links):
./scripts/verify-plugin-integrity.sh

# Run specification grammar and reconciliation engine tests:
python3 -m unittest tests/test_spec_engine.py
bash tests/test_spec_reconciliation.sh

# Run workspace plugin distribution test suite:
bash tests/test_enable_in_project.sh
bash tests/test_install.sh
bash tests/test_package_bundle.sh
```

- **Integrity Baseline**: 463 automated tests passing (334 Python unit tests, 129 behavioral tests across 8 suites, 100% routing evals, 0 skill description collisions).

---

## Authoritative Documentation & Architecture Records

- **System Architecture**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Live Progress & Roadmap**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Canonical Domain Vocabulary**: [`GLOSSARY.md`](./GLOSSARY.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
- **Architectural Decision Records (`docs/adr/`)**:
  - [ADR 0010: Workspace-Scoped Plugin Distribution](./docs/adr/0010-workspace-scoped-plugin-distribution.md)
  - [ADR 0011: Workspace Plugin Hardening & Context Isolation](./docs/adr/0011-workspace-plugin-hardening-and-context-isolation.md)
  - [ADR 0012: Clean Standalone Plugin Distribution as Canonical Default](./docs/adr/0012-clean-standalone-plugin-distribution.md)
  - [ADR 0013: Living Specifications and Brownfield Delta Engine](./docs/adr/0013-living-specifications-and-brownfield-delta-engine.md)
