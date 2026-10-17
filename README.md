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

`agy-matt` follows the **Global Install + Project-Level Declarative Enablement** workflow:
1. **Machine-Wide Install (Disabled by Default)**: The plugin is symlinked globally into Antigravity with `"disabled": true` so it never pollutes unrelated sessions or workspaces.
2. **Project-Level Declaration (On-Demand)**: Projects activate `agy-matt` by declaring it in `.agents/plugins.json`.

---

### Step 1: Install Globally on Machine (Once)

Clone the repository and run the default installer:

```bash
git clone https://github.com/<your-org>/agy-matt.git /srv/agy-workspaces/booster/agy-matt
cd /srv/agy-workspaces/booster/agy-matt
./install.sh
```

> **Why Symlink is Recommended ⭐**: The default installer creates a symbolic link (`~/.gemini/config/plugins/agy-matt` -> repository directory). Running `git pull` instantly updates your skills, subagents, and rules without reinstallation.

---

### Step 2: Enable in Your Target Project (Declarative Default)

Navigate to any project repository where you want to use the Matt Pocock engineering suite:

#### Method A: Turnkey Activation Script (Fastest)
Run the bundled script from inside your target project root (or pass the project path):

```bash
# Inside your project root:
bash /srv/agy-workspaces/booster/agy-matt/scripts/enable-in-project.sh

# Or with an explicit directory path:
bash /srv/agy-workspaces/booster/agy-matt/scripts/enable-in-project.sh /path/to/my-project
```

#### Method B: Manual Declarative Manifest (`.agents/plugins.json`)
Create or update `.agents/plugins.json` in your project root:

```json
{
  "entries": [
    {
      "path": "/srv/agy-workspaces/booster",
      "include_only": [
        "agy-matt"
      ]
    }
  ]
}
```

> **VCS-Friendly Team Sharing**: Commit `.agents/plugins.json` to your repository. Any teammate who has `agy-matt` installed on their machine will automatically have it active when opening the project.

---

### Step 3: Verification & Launch

1. **Restart Google Antigravity** or open a **New Session** in your project workspace.
2. Verify activation by typing `/ask-matt` into the chat prompt to launch the Master Flow Router!

---

### 🔄 Alternative Installation Options

- **Project-Specific Physical Copy**:
  To install a standalone physical copy isolated in a single project without global linking:
  ```bash
  ./install.sh --copy --project /path/to/your/project
  ```
- **Global Physical Copy**:
  ```bash
  ./install.sh --copy
  ```

---

### 🧹 Uninstallation

To remove the plugin cleanly at any time:

```bash
# Using the uninstaller script:
./uninstall.sh

# Or manual removal:
rm -rf ~/.gemini/config/plugins/agy-matt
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
