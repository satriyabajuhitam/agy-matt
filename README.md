# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin-4285F4?logo=google&logoColor=white)](./plugin.json)
[![Skills Suite](https://img.shields.io/badge/Skills-22%2F22%20(100%25)-success)](#the-22-engineering-skills)
[![TypeScript Rigor](https://img.shields.io/badge/TypeScript-Strict%20%2F%20Zero%20Any-blue?logo=typescript)](./rules/typescript-standards.md)

Production-grade engineering skills from Matt Pocock (Total TypeScript & AI Hero) ported and optimized as a standalone **Google Antigravity Plugin (`plugin.json`)**.

Empowers developers and autonomous AI agents with a comprehensive development operating system featuring:
- **Dedicated Subagents** (`spec-implementer`, `code-reviewer`, `bug-diagnoser`)
- **Parallel Git Worktree Swarms** (`Workspace: "share"`)
- **Deterministic Lifecycle Hooks** (`hooks.json`) enforcing TDD and TypeScript compiler quality gates
- **Interactive Decision Modals** (`ask_question`) & Rich Artifacts

---

## ⚡ Installation & Setup Guide

You can install `agy-matt` either **globally** (available across all projects on your machine) or **locally per-project**.

### Why Symlink is Recommended ⭐
Installing via **Symbolic Link (`symlink`)** connects your cloned git repository directly to Antigravity's plugin discovery directory. Whenever you run `git pull` to fetch the latest updates, your Antigravity plugin is updated **instantly without needing reinstallation**.

---

### Method 1: Automated Installer (Recommended)

Clone the repository and run the bundled installer script:

```bash
git clone https://github.com/<your-org>/agy-matt.git
cd agy-matt

# 1. Global Install via Symlink (Disabled by Default)
./install.sh

# 2. Enable Declaratively in a Specific Project (Recommended)
# Run from inside target project or pass project path:
bash /srv/agy-workspaces/booster/agy-matt/scripts/enable-in-project.sh /path/to/your/project

# 3. Project-Specific Install (Physical copy)
./install.sh --copy --project /path/to/your/project
```

---

### 📦 Declarative Per-Project Enablement (Recommended Workflow)

To keep `agy-matt` cleanly separated and activated **only in projects that require it**, `agy-matt` installs with `"disabled": true` globally by default.

To enable it for a project:

#### Option A: Quick Activation Script
Run the turnkey script:
```bash
# Inside your target project root:
bash /srv/agy-workspaces/booster/agy-matt/scripts/enable-in-project.sh
```

#### Option B: Manual Declarative Config (`.agents/plugins.json`)
Create or update `.agents/plugins.json` in your project root:

```json
{
  "entries": [
    {
      "path": "~/.gemini/config/plugins/agy-matt"
    }
  ]
}
```
*Commit `.agents/plugins.json` to your git repository so any team member with `agy-matt` installed automatically activates it.*

---

### Verification & Activation

1. **Restart Google Antigravity** or open a **New Session** in your workspace.
2. Verify installation by typing `/ask-matt` into the chat prompt to launch the Master Flow Router!

---

### Uninstallation

To remove the plugin cleanly at any time:

```bash
# Using the uninstaller script:
./uninstall.sh

# Or manual removal:
rm -rf ~/.gemini/config/plugins/agy-matt
```

---

## The 22 Engineering Skills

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

### ⚙️ 4. Engineering (5 Skills)
High-leverage engineering utilities and task graph orchestration:
- **[`improve-codebase-architecture`](./skills/improve-codebase-architecture/)**: Architectural survey engine proposing module deepening opportunities via standalone Before/After visual HTML reports.
- **[`diagnosing-bugs`](./skills/diagnosing-bugs/)**: Tight feedback loop for hard bugs, flakiness, and regressions with red-capable pass/fail commands and tagged probe instrumentation.
- **[`triage`](./skills/triage/)**: Inbound issue and external PR triage engine with 5-state machine, claim verification, and `.out-of-scope/` knowledge base.
- **[`wizard`](./skills/wizard/)**: Interactive bash wizard generator for human-only steps (secrets, cloud infra, OAuth, cutovers) with idempotent `.env` management.
- **[`implement-spec`](./skills/implement-spec/)**: Multi-ticket task graph orchestrator driving parallel worker subagents on Git worktrees (`Workspace: "share"`).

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

## Dedicated Subagents (`agents/` — 7 Subagents)

- **[`spec-implementer`](./agents/spec-implementer.md)**: Autonomous ticket builder operating in isolated Git worktrees (`Workspace: "share"`), enforcing vertical slice TDD and zero-error compilation.
- **[`code-reviewer`](./agents/code-reviewer.md)**: Independent 2-axis reviewer auditing Standards violations and Spec conformance side-by-side.
- **[`bug-diagnoser`](./agents/bug-diagnoser.md)**: Isolated bug reproduction and minimal feedback loop explorer.
- **[`primary-researcher`](./agents/primary-researcher.md)**: Bounded fact-finding researcher tracing technical claims to high-trust Tier 1/2 primary sources and synthesizing cited markdown notes.
- **[`design-explorer`](./agents/design-explorer.md)**: Architectural interface designer exploring deep module abstractions and contrasting trade-offs for the Design It Twice pattern.
- **[`prototype-builder`](./agents/prototype-builder.md)**: Rapid throwaway spike builder constructing Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher) on isolated spike branches.
- **[`issue-triager`](./agents/issue-triager.md)**: Inbound issue and external PR triage auditor evaluating claims empirically, querying `.out-of-scope/` prior art, and producing actionable agent briefs.

---

## Authoritative Documentation
- **Architecture Blueprint**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Roadmap & State Tracker**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
