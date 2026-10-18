# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin-4285F4?logo=google&logoColor=white)](./plugin.json)
[![Skills Suite](https://img.shields.io/badge/Skills-25%2F25%20(100%25)-success)](#the-25-engineering-skills)
[![TypeScript Rigor](https://img.shields.io/badge/TypeScript-Strict%20%2F%20Zero%20Any-blue?logo=typescript)](./rules/typescript-standards.md)

Production-grade engineering skills from Matt Pocock (Total TypeScript & AI Hero) ported and optimized as a standalone **Google Antigravity Plugin (`plugin.json`)**.

Empowers developers and autonomous AI agents with a comprehensive development operating system featuring:
- **8 Dedicated Subagents** (`spec-implementer`, `code-reviewer`, `bug-diagnoser`, `primary-researcher`, `design-explorer`, `prototype-builder`, `issue-triager`, `security-auditor`)
- **Parallel Git Worktree Swarms** (`Workspace: "share"`) with automated environment provisioning and lifecycle pruning
- **Deterministic Lifecycle Hooks** (`hooks.json`) enforcing TDD and adaptive TypeScript compiler quality gates
- **Pre-PR Semantic Defense-in-Depth** (Trigger H attack surface auditing against 5 threat vectors)
- **Dual-Session Prompt Discipline & Structured Subagent Briefs** (Zero-Click Push Invariant)
- **Zero-Dependency Integrity Verification** (`./scripts/verify-plugin-integrity.sh`) scanning links, schemas, and frontmatter
- **Interactive Decision Modals** (`ask_question`) & Rich Generative UI Artifacts

---

## ⚡ Quickstart & Installation Guide

Conforming to official [Google Antigravity Plugin Specifications](https://antigravity.google/docs/plugins/) and [ADR 0010](./docs/adr/0010-workspace-scoped-plugin-distribution.md), `agy-matt` is designed as a **Workspace-Scoped Plugin by Default**:
- **Why Workspace-Scoped?**: `agy-matt` packages 25 skills, 8 subagents, and 7 strict behavioral/TypeScript rules. Restricting the plugin strictly to target project roots (`.agents/plugins/agy-matt/`) prevents token context bloat, hook execution overhead, and rule intrusion on non-TypeScript projects (e.g., Python, Go, DevOps, or Markdown wikis). Global machine-level installation is officially classified as an anti-pattern.
- **Canonical Discovery Standard**: Placed directly inside `.agents/plugins/agy-matt/`, the plugin is automatically discovered across the Antigravity App, CLI (`agy`), and standalone IDE without requiring secondary configuration files (`plugins.json`).

---

### Step 1: Enable in Your Target Project (Dual-Strategy)

We provide the bundled [`scripts/enable-in-project.sh`](./scripts/enable-in-project.sh) activator supporting both local booster development and collaborative team repositories:

#### Option A: Local Development (Symlink Mode — Default)
Best for local workstations and active development across sister projects (e.g. within `/srv/agy-workspaces/booster/`):

```bash
# Run from within agy-matt pointing to target project:
./scripts/enable-in-project.sh /path/to/my-project

# Or run from inside your target project root:
/path/to/agy-matt/scripts/enable-in-project.sh
```

> **Automated Git Hygiene**: The script automatically appends `.agents/plugins/agy-matt` to the target project's `.gitignore`, ensuring machine-local symlinks never leak into team commits.

#### Option B: Collaborative Team Repositories (Git Submodule Mode)
Best when committing the project to GitHub so teammates automatically receive `agy-matt` upon cloning:

```bash
# Add as a Git submodule via the activator:
./scripts/enable-in-project.sh /path/to/my-project --submodule

# Or manually using Git CLI:
cd /path/to/my-project
git submodule add https://github.com/satriyabajuhitam/agy-matt.git .agents/plugins/agy-matt
```

---

### Step 2: Verification & Launch

1. **Open or Reload Session**: Open a session in your target project workspace.
2. **Verify Active Skills**: Type `/ask-matt` into the chat prompt to launch the Master Flow Router and explore available workflows!

---

### 🔄 Self-Hosting / Dogfooding

When developing inside the `agy-matt` repository itself, the plugin activates its own skills via a relative self-hosting symlink (`.agents/plugins/agy-matt -> ../..`). Running `./scripts/enable-in-project.sh .` automatically sets up this link.

---

### 🧹 Uninstallation

To disable or remove `agy-matt` from a project:

```bash
# For Symlink Mode (Local):
rm -f .agents/plugins/agy-matt

# For Submodule Mode (Team):
git submodule deinit -f .agents/plugins/agy-matt
git rm -f .agents/plugins/agy-matt
```


---

## The 25 Engineering Skills

The suite is organized into 6 cohesive categories:

### 🚀 1. Getting Started (2 Skills)
The essential scaffolding and flow navigation foundation:
- **[`setup-matt-pocock-skills`](./skills/setup-matt-pocock-skills/)**: Repository scaffolding for issue trackers (`gh`, `glab`, `.scratch/`), triage labels, and domain documentation layouts.
- **[`ask-matt`](./skills/ask-matt/)**: Master Flow Router ("Recommend and Stop") mapping situations to the exact engineering flow with visual Mermaid diagrams and phase boundary rules.

### 🔄 2. Main Flow (6 Skills)
The canonical path from concept to verified, reviewed, and retrospected software:
- **[`grill-with-docs`](./skills/grill-with-docs/)**: Stateful interview orchestrator running design grilling while maintaining `GLOSSARY.md` and ADR records.
- **[`to-spec`](./skills/to-spec/)**: Technical specification synthesizer verifying highest testing seams and drafting exhaustive user stories.
- **[`to-tickets`](./skills/to-tickets/)**: Tracer-bullet DAG deconstructor mapping dependencies, expand-contract refactors, and Mermaid DAG task graphs.
- **[`implement`](./skills/implement/)**: Single-ticket execution engine enforcing "never reopen plan", TDD vertical slices, continuous `tsc` checks, and two-axis review.
- **[`code-review`](./skills/code-review/)**: Strict two-axis review engine auditing Standards (12 Fowler smells) and Spec Conformance via isolated subagents.
- **[`retro`](./skills/retro/)**: Agent environment auditor investigating friction across 7 categories and synthesizing deterministic Antigravity hooks (`hooks.json`).

### 🧭 3. Shaping (3 Skills)
Navigating uncertainty, establishing boundaries, and finding primary truths:
- **[`wayfinder`](./skills/wayfinder/)**: Decision-mapping engine for massive greenfield / foggy efforts with interactive Mermaid fog DAGs and prototype branches.
- **[`prototype`](./skills/prototype/)**: Throwaway spike engine settling design questions via Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants).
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
- **[`pr`](./skills/pr/)**: Evidence-driven pull request generator with visual architecture summaries (pseudocode, trees, diffs) and merge danger assessments.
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
- **[`code-reviewer`](./agents/code-reviewer.md)**: Independent 2-axis reviewer auditing Standards violations and Spec conformance side-by-side.
- **[`bug-diagnoser`](./agents/bug-diagnoser.md)**: Isolated bug reproduction and minimal feedback loop explorer.
- **[`primary-researcher`](./agents/primary-researcher.md)**: Bounded fact-finding researcher tracing technical claims to high-trust Tier 1/2 primary sources and synthesizing cited markdown notes.
- **[`design-explorer`](./agents/design-explorer.md)**: Architectural interface designer exploring deep module abstractions and contrasting trade-offs for the Design It Twice pattern.
- **[`prototype-builder`](./agents/prototype-builder.md)**: Rapid throwaway spike builder constructing Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher) on isolated spike branches.
- **[`issue-triager`](./agents/issue-triager.md)**: Inbound issue and external PR triage auditor evaluating claims empirically, querying `.out-of-scope/` prior art, and producing actionable agent briefs.
- **[`security-auditor`](./agents/security-auditor.md)**: Dedicated semantic security auditor evaluating staged diffs and server attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, schema validation, mass assignment, client secret exposure).

---

## Rules Architecture & Master Composer (`rules/`)

The plugin enforces Total TypeScript rigor and Gemini behavior guardrails via the **Master Composer with Native Include Pattern** (`@[label](path)`):
- **[`rules/AGENTS.md`](./rules/AGENTS.md)**: Canonical entrypoint dynamically composing modular rules.
- **[`rules/prompt-engineering-discipline.md`](./rules/prompt-engineering-discipline.md)**: Dual-session architecture, session hygiene, anti-drift invariants, and context budget management.
- **[`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md)**: 8 automatic delegation triggers (Triggers A-H) and the canonical 6-field Structured Subagent Brief contract.
- **[`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md)**: Anti-truncation, read-before-write inspection, anti-sycophancy, and "recommend-and-stop" enforcement.
- **[`rules/typescript-standards.md`](./rules/typescript-standards.md)**: Zero tolerance on `any`, native inference over clutter, parse at boundaries with Zod, and strict cast bans.
- **[`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md)**: Red-Green-Refactor loop at verified public seams, zero internal mocking, and terminal output as truth.
- **[`rules/architectural-principles.md`](./rules/architectural-principles.md)**: Deep modules over shallow sprawl, deletion test, domain glossary integrity, and never reopen settled plans.

---

## Authoritative Documentation
- **Architecture Blueprint**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Roadmap & State Tracker**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
