# Architecture Blueprint: Matt Pocock Engineering Suite for Antigravity (`agy-matt`)

## 1. Executive Summary & Vision

This repository builds the authoritative, production-ready **Google Antigravity Plugin** port of Matt Pocock's 20-skill engineering methodology (Total TypeScript & AI Hero).

Rather than merely copying markdown prompts designed for single-turn chat interfaces, `agy-matt` transforms this suite into an **autonomous agentic operating system** powered natively by Google Antigravity 2.0 / CLI primitives:
- **Dedicated Subagents** operating on isolated Git Worktrees (`Workspace: "share"`) and branched clones (`Workspace: "branch"`).
- **Mechanical Lifecycle Hooks (`hooks.json`)** that enforce TypeScript compilation and TDD assertions before the agent can terminate.
- **Interactive Decision Modals (`ask_question`) & Artifacts** for structured grilling, DAG task graphs, and technical specifications.
- **Cognitive Boost Mode (`/boost`)** for high-fog architectural exploration (`/wayfinder`).

---

## 2. Structural Invariants

1. **Decoupled & Standalone Plugin**:
   The entire suite under this repository is 100% independent of any local machine memory engines or non-standard background daemons. It installs and runs as an official Antigravity Plugin (`plugin.json`) across any project or team workspace.
2. **Language Policy**:
   Conversations with the developer (Bang Ben) are conducted in Indonesian (Bahasa Indonesia). All codebase files, skill runbooks, subagent definitions, hooks, documentation, and artifacts must be authored strictly in English.
3. **Autonomous State Tracking**:
   The agent must proactively update `PROJECT_STATE.md` whenever a skill, subagent, or hook is added, modified, or completed without requiring user reminders.

---

## 3. High-Level System Architecture

```mermaid
flowchart TD
    subgraph PluginBundle["Antigravity Plugin Bundle (agy-matt)"]
        PJ["plugin.json (Manifest & Quick Prompts)"]
        RULES["rules/*.md (Model Guardrails & Standards)"]
        HOOKS["hooks.json (TDD & Compiler Quality Gates)"]
        
        subgraph Subagents["Bundled Subagents (agents/ — 8 Subagents)"]
            SA1["spec-implementer.md<br/>(Git Worktree TDD Swarm)"]
            SA2["code-reviewer.md<br/>(2-Axis Reviewer)"]
            SA3["bug-diagnoser.md<br/>(Feedback Loop Finder)"]
            SA4["primary-researcher.md<br/>(Tier 1/2 Fact-Finder)"]
            SA5["design-explorer.md<br/>(Design It Twice Explorer)"]
            SA6["prototype-builder.md<br/>(Logic & UI Spike Builder)"]
            SA7["issue-triager.md<br/>(Empirical Issue Triager)"]
            SA8["security-auditor.md<br/>(Semantic Security Auditor)"]
        end

        subgraph SkillsSuite["Skills Ecosystem (skills/ — 22 Skills)"]
            S_GETTING["Getting Started (2)<br/>setup-matt-pocock-skills, ask-matt"]
            S_MAIN["Main Flow (6)<br/>grill-with-docs, to-spec, to-tickets, implement, code-review, retro"]
            S_SHAPING["Shaping (3)<br/>wayfinder, prototype, research"]
            S_ENG["Engineering (5)<br/>improve-codebase-architecture, diagnosing-bugs, triage, wizard, implement-spec"]
            S_REF["Reference Skills (5)<br/>pr, codebase-design, domain-modeling, grilling, tdd"]
            S_PROD["Productivity Skills (1)<br/>writing-for-agents"]
        end
    end

    PJ --> RULES
    PJ --> HOOKS
    PJ --> Subagents
    PJ --> SkillsSuite
```

---

## 4. Deep Integration with Antigravity Primitives

### 4.1 Subagent Swarms & Git Worktrees
In Matt Pocock's original design, `/implement-spec` attempts to manage tickets sequentially in one context or assumes abstract background processes.
- **Antigravity Upgrade**:
  - `implement-spec` spawns parallel instances of the dedicated subagent [`agents/spec-implementer.md`](./agents/spec-implementer.md).
  - Uses `Workspace: "share"` (Git Worktree). Each subagent implements its ticket on an isolated worktree branch without file collisions or merge contention.
  - Subagents communicate completion via the native message bus (`send_message`).

### 4.2 Mechanical Lifecycle Hooks (`hooks.json`)
Matt Pocock emphasizes *Verification as Proof* (TDD red-green-refactor, `tsc --noEmit`, never trusting assumptions).
- **Antigravity Upgrade**:
  - **`Stop` Hook**: Prevents the agent from concluding the turn (`decision: "continue"`) if `tsc --noEmit` fails or if unit tests are failing. Quality is guaranteed mechanically, not politely requested in prompts.
  - **`PostToolUse` Hook**: Automatically executes compiler check commands or linters after file modifications to provide instant compiler feedback.

### 4.3 Interactive Grilling & Decision Gates
Matt Pocock's `/grilling` defines *The Frontier* and numbered question rounds (`❓ Q1`, `➡️ Recommended`).
- **Antigravity Upgrade**:
  - Utilizes Antigravity's native `ask_question` tool modal with selectable options and default recommendations, enabling frictionless one-click user sign-off.
  - Renders decision trees and domain glossary maps visually using GitHub-flavored Mermaid diagrams in Antigravity Artifacts.

### 4.4 Cognitive Boost Mode for Foggy Architecture
Matt Pocock's `/wayfinder` navigates massive greenfield uncertainty (*Fog of War*).
- **Antigravity Upgrade**:
  - Activates `/boost` mode (deep multi-perspective reasoning and deliberate planning) to systematically evaluate architectural trade-offs before generating decision tickets.

---

## 5. Plugin Directory Layout

```text
/srv/agy-workspaces/booster/agy-matt/
├── plugin.json               # Plugin manifest (name, displayName, suggestedPrompts)
├── README.md                 # Public documentation and usage instructions
├── ARCHITECTURE.md           # Authoritative architectural design (this file)
├── PROJECT_STATE.md          # Real-time progress and active roadmap
├── hooks.json                # Bundled lifecycle quality gates (Stop & PostToolUse)
├── rules/                    # 6 Modular rules governing model behavior and standards
│   ├── AGENTS.md             # Canonical Master Composer entrypoint (Antigravity @[label](path))
│   ├── gemini-behavior-guardrails.md # Anti-truncation, read-before-write, anti-sycophancy
│   ├── subagent-orchestration.md     # Swarm orchestrator rules & 8 automated triggers (Triggers A-H)
│   ├── prompt-engineering-discipline.md # XML delimiters, prompt patterns & context budgeting
│   ├── typescript-standards.md       # Total TypeScript standards (zero any, Zod boundaries)
│   ├── tdd-and-verification.md       # Red-green-refactor loop & empirical proofs
│   └── architectural-principles.md   # Deep modules, deletion test, ADR gates
├── evals/                    # 25 Declarative routing evaluation test cases
│   └── cases/*.json          # Positive prompts & negative pairwise owner assertions
├── hooks/                    # Mechanical lifecycle hook scripts
│   └── research-cache.sh     # PreToolUse HTTP 304 conditional cache revalidator
├── agents/                   # 8 Dedicated specialized subagents
│   ├── spec-implementer.md   # Autonomous ticket builder on Git worktrees
│   ├── code-reviewer.md      # Standards & Spec 2-axis diff reviewer
│   ├── bug-diagnoser.md      # Tight feedback loop explorer
│   ├── primary-researcher.md # Tier 1/2 primary sources fact-finder
│   ├── design-explorer.md    # Design It Twice interface explorer
│   ├── prototype-builder.md  # Throwaway logic & UI spike builder
│   ├── issue-triager.md      # Inbound issue & PR empirical triager
│   └── security-auditor.md   # Semantic security auditor (5 vectors & severity gate)
└── skills/                   # 25 Modular, standalone skill runbooks across 6 categories
    ├── getting-started/      # setup-matt-pocock-skills, ask-matt
    │   ├── setup-matt-pocock-skills/
    │   └── ask-matt/
    ├── main-flow/            # grill-with-docs, to-spec, to-tickets, implement, code-review, retro
    │   ├── grill-with-docs/
    │   ├── to-spec/
    │   ├── to-tickets/
    │   ├── implement/
    │   ├── code-review/
    │   └── retro/
    ├── shaping/              # wayfinder, prototype, research
    │   ├── wayfinder/
    │   ├── prototype/
    │   └── research/
    ├── engineering/          # improve-codebase-architecture, diagnosing-bugs, triage, wizard, implement-spec
    │   ├── improve-codebase-architecture/
    │   ├── diagnosing-bugs/
    │   ├── triage/
    │   ├── wizard/
    │   └── implement-spec/
    ├── reference-skills/     # pr, codebase-design, domain-modeling, grilling, tdd
    │   ├── pr/
    │   ├── codebase-design/
    │   ├── domain-modeling/
    │   ├── grilling/
    │   └── tdd/
    └── productivity-skills/  # writing-for-agents
        └── writing-for-agents/
```

---

## 6. Guidelines for Sagas & New Agent Sessions

When a fresh agent session starts in this workspace:
1. **Immediate Inspection**: Read `PROJECT_STATE.md` to identify completed skills and the immediate next task.
2. **Architectural Alignment**: Reference `ARCHITECTURE.md` (this document) to maintain high-level design principles, subagent patterns, and hook contracts.
3. **Continuous State Reflection**: Update `PROJECT_STATE.md` immediately upon completing any milestone.
