# Project State & Skill Porting Roadmap

> **Crucial Invariant**: The Matt Pocock skill suite developed in this repository is packaged as the official **Antigravity Plugin (`plugin.json`)** named `agy-matt`. It is **100% standalone and decoupled** from the local machine memory engine, conforming strictly to the official Google Antigravity Customization Specification and fully portable across any Antigravity environment.

---

## 1. Project Overview & Context Anchors

- **Workspace / Plugin Root**: `/srv/agy-workspaces/booster/agy-matt`
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
- **Architectural Blueprint**: [`ARCHITECTURE.md`](./ARCHITECTURE.md) *(Mandatory reading for all agent sessions)*
- **User**: Bang Ben (Conversation in Indonesian, all code/files/artifacts in English)
- **Mission**: Transform Matt Pocock's complete 22-skill suite into an autonomous agentic development operating system featuring native subagents, TDD lifecycle hooks, interactive decision gates, and Git worktree orchestration.

---

## 2. Completed Skills (22 / 22) — 100% Core Milestone Reached! 🎉

The 22 engineering skills are organized into 6 distinct, cohesive architectural categories:

### 🚀 Getting Started (2 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`setup-matt-pocock-skills`** | [`skills/setup-matt-pocock-skills/`](./skills/setup-matt-pocock-skills/) | `getting-started` | Repository scaffolding: issue tracker (`gh`, `glab`, `.scratch/`), triage labels, and domain doc layout. Includes executable `setup-gh-labels.sh`. |
| **`ask-matt`** | [`skills/ask-matt/`](./skills/ask-matt/) | `getting-started` | Master Flow Router: "Recommend and Stop". Includes Mermaid flowchart visualizer and [PHASE-BOUNDARIES.md](./skills/ask-matt/references/PHASE-BOUNDARIES.md). |

### 🔄 Main Flow (6 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`grill-with-docs`** | [`skills/grill-with-docs/`](./skills/grill-with-docs/) | `main-flow` | Stateful orchestrator uniting `grilling` and `domain-modeling` inside a repository workspace. |
| **`to-spec`** | [`skills/to-spec/`](./skills/to-spec/) | `main-flow` | Technical specification synthesizer: verifies highest testing seams, drafts exhaustive user stories, and publishes to issue tracker with `ready-for-agent` label. |
| **`to-tickets`** | [`skills/to-tickets/`](./skills/to-tickets/) | `main-flow` | Tracer-bullet DAG deconstructor: maps blocking edges, enforces expand-contract for wide refactors, renders Mermaid DAG artifacts, and tags tickets `ready-for-agent`. |
| **`implement`** | [`skills/implement/`](./skills/implement/) | `main-flow` | Single-ticket execution engine: enforces "never reopen plan", drives TDD at verified seams, continuous `tsc` checks, `verify-build.sh`, `/code-review`, and completion artifacts. |
| **`code-review`** | [`skills/code-review/`](./skills/code-review/) | `main-flow` | Strict two-axis review engine: audits Standards (12 Fowler smells) and Spec conformance via parallel isolated subagents (`agents/code-reviewer.md`) and side-by-side artifacts. |
| **`retro`** | [`skills/retro/`](./skills/retro/) | `main-flow` | Agent environment auditor: investigates session friction across 7 categories, synthesizes deterministic Antigravity Hooks (`hooks.json`), and reserves prose rules for the reviewer. |

### 🧭 Shaping (3 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`wayfinder`** | [`skills/wayfinder/`](./skills/wayfinder/) | `shaping` | Decision-mapping engine for massive greenfield / foggy efforts. Renders interactive Mermaid fog DAG artifacts, enforces 1 ticket/session budget, and dispatches parallel research subagents and prototype branches. |
| **`prototype`** | [`skills/prototype/`](./skills/prototype/) | `shaping` | Throwaway spike engine settling design questions. Routes to Logic Prototypes (single-file HTML demo pushing state models) or UI Prototypes (3 radically different variants with floating switcher). |
| **`research`** | [`skills/research/`](./skills/research/) | `shaping` | Delegated background fact-finding engine. Traces claims to high-trust primary sources (Tier 1/2), generates cited Markdown notes, and enforces bounded subagents to prevent recursive loops. |

### ⚙️ Engineering (5 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`improve-codebase-architecture`** | [`skills/improve-codebase-architecture/`](./skills/improve-codebase-architecture/) | `engineering` | Architectural survey engine proposing deepening opportunities (turning shallow modules into deep modules). Generates standalone visual HTML reports with side-by-side Before/After diagrams and runs grilling loops. |
| **`diagnosing-bugs`** | [`skills/diagnosing-bugs/`](./skills/diagnosing-bugs/) | `engineering` | Tight feedback loop for hard bugs, flakiness, and regressions. Enforces red-capable pass/fail signal before hypothesizing, 3-5 ranked falsifiable predictions, tagged debug probes (`[DEBUG-xxxx]`), and regression tests at verified seams. |
| **`triage`** | [`skills/triage/`](./skills/triage/) | `engineering` | Inbound issue and external PR triage engine. Manages 5-state FSM (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), verifies claims empirically, detects redundancy and `.out-of-scope/` prior rejections, and writes durable agent briefs. |
| **`wizard`** | [`skills/wizard/`](./skills/wizard/) | `engineering` | Interactive bash wizard generator for human-only steps (secrets, cloud infra, OAuth, cutovers). Features cross-platform browser opening, idempotent `.env` writes, and GitHub Actions secret synchronization. |
| **`implement-spec`** | [`skills/implement-spec/`](./skills/implement-spec/) | `engineering` | Multi-ticket task graph orchestrator: computes unblocked frontiers, runs concurrent worker subagents on Git worktrees (`Workspace: "share"`), integrates continuously, and closes specs. |

### 📚 Reference Skills (5 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`pr`** | [`skills/pr/`](./skills/pr/) | `reference-skills` | Evidence-driven pull request generator. Synthesizes visual architecture summaries (pseudocode, call trees, component trees, file trees, Mermaid, semantic diffs), empirical before/after evidence, and merge danger assessments (Door & Blast Radius). |
| **`codebase-design`** | [`skills/codebase-design/`](./skills/codebase-design/) | `reference-skills` | Canonical vocabulary for deep modules (module, interface, depth, seam, adapter, leverage, locality), deletion test, 4 dependency categories, and the "Design It Twice" parallel subagent swarm pattern. |
| **`domain-modeling`** | [`skills/domain-modeling/`](./skills/domain-modeling/) | `reference-skills` | Active domain terminology modeling. Enforces inline updates to `GLOSSARY.md` and evaluates decisions against the 3 mandatory ADR gates (`docs/adr/`). |
| **`grilling`** | [`skills/grilling/`](./skills/grilling/) | `reference-skills` | Structured interview engine: Design Tree, active Frontier, numbered rounds with recommended answers, and background fact-finding via subagents. |
| **`tdd`** | [`skills/tdd/`](./skills/tdd/) | `reference-skills` | Test-driven development engine driving the red-green-refactor loop. Enforces vertical slicing, testing strictly at public seams, empirical test failure verification, and lifecycle hooks integration. |

### ⚡ Productivity Skills (1 Skill)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`writing-for-agents`** | [`skills/writing-for-agents/`](./skills/writing-for-agents/) | `productivity-skills` | Reference and meta-engineering discipline for authoring agent-consumed markdown (skills, AGENTS.md, runbooks, context pointers). Governs the two loads (context vs cognitive), progressive disclosure, completion criteria, leading words, and no-op pruning. |

---

## 3. Bundled Dedicated Subagents (`agents/` — 7 Subagents)

- [`agents/spec-implementer.md`](./agents/spec-implementer.md): Autonomous ticket builder executing single tickets in isolated Git worktrees (`Workspace: "share"`), enforcing vertical slice TDD and zero-forgiveness compiler checks.
- [`agents/code-reviewer.md`](./agents/code-reviewer.md): Dedicated subagent for parallel, unpolluted Standards and Spec diff audits.
- [`agents/bug-diagnoser.md`](./agents/bug-diagnoser.md): Dedicated subagent for isolated bug reproduction, feedback loop tightening, and minimal scenario extraction.
- [`agents/primary-researcher.md`](./agents/primary-researcher.md): Bounded fact-finding researcher tracing technical claims to high-trust Tier 1/2 primary sources and synthesizing cited markdown notes.
- [`agents/design-explorer.md`](./agents/design-explorer.md): Architectural interface designer exploring deep module abstractions and contrasting trade-offs for the Design It Twice pattern.
- [`agents/prototype-builder.md`](./agents/prototype-builder.md): Rapid throwaway spike builder constructing Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher) on isolated spike branches.
- [`agents/issue-triager.md`](./agents/issue-triager.md): Inbound issue and external PR triage auditor evaluating claims empirically, querying `.out-of-scope/` prior art, and producing actionable agent briefs.

---

## 4. Bundled Rules Architecture (`rules/`)

Specially architected to counter Gemini 3.8 / Argon negative behaviors and enforce Total TypeScript rigor. In accordance with the Antigravity Plugin Specification, all standards are consolidated into **`rules/AGENTS.md`** for automatic engine ingestion whenever `agy-matt` is active, while retaining modular reference docs:
- [`rules/AGENTS.md`](./rules/AGENTS.md): **Authoritative consolidated plugin rule** ingested automatically by Antigravity in workspaces declaring `agy-matt` in `.agents/plugins.json`.
- [`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md): Enforces anti-truncation (no ellipsis/placeholders), read-before-write inspection, anti-sycophancy, recommend-and-stop discipline, and prohibits premature victory declarations.
- [`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md): Enforces autonomous transition to Swarm Orchestrator with 7 automated triggers (A through G covering the complete 7-subagent suite), anti-monolithic bias, sparse context pointers, concurrency caps (2-4 workers), reactive wakeup, and Git worktree lifecycle management.
- [`rules/typescript-standards.md`](./rules/typescript-standards.md): Total TypeScript standards: strict ban on `any`, native inference over clutter, parse at boundaries with schemas, and ban on blind casts (`as`).
- [`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md): Enforces the Red-Green-Refactor invariant, highest architectural seams, ban on mocking internals, and terminal output as ground truth.
- [`rules/architectural-principles.md`](./rules/architectural-principles.md): Deep modules over shallow sprawl (Ousterhout principles), deletion test verification, domain glossary integrity (`GLOSSARY.md`), and "never reopen settled plans".

---

## 5. Deployment & Declarative Enablement Architecture

- **Project-Scoped Declarative Activation (`.agents/plugins.json`)**: In line with user requirements, `agy-matt` is NOT installed globally across all projects. Instead, it is enabled selectively in target workspaces (`agy-memory`, `agy-switcher`, `agy-telemote`) using standard Antigravity declared configurations (`.agents/plugins.json`).
- **Turnkey Activator**: Includes executable helper [`scripts/enable-in-project.sh`](./scripts/enable-in-project.sh) and template [`templates/plugins.json`](./templates/plugins.json).


---

## 6. Architectural Milestone & Next Capabilities

With all **22 core engineering skills** ported and classified into the 6 official categories (`getting-started`, `main-flow`, `shaping`, `engineering`, `reference-skills`, `productivity-skills`), plus dedicated subagents, hooks, model guardrails, and declarative project-level activation, the plugin represents a complete, autonomous development operating system.

### Potential Future Extensions (Phase 2):
- [ ] **`to-questionnaire`**: Targeted questionnaires when blocked on external human knowledge.
- [ ] **`wait-what`**: Mid-conversation jargon and mental model decoder.
- [ ] **`teach`**: Multi-session pedagogical workspace guide.

