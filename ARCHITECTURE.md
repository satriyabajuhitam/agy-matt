# Architecture Blueprint: Matt Pocock Engineering Suite for Antigravity (`agy-matt`)

## 1. Executive Summary & Vision

This repository builds the authoritative, production-ready **Google Antigravity Plugin** port of Matt Pocock's complete 25-skill engineering methodology (Total TypeScript & AI Hero).

Rather than merely copying markdown prompts designed for single-turn chat interfaces, `agy-matt` transforms this suite into an **autonomous agentic operating system** powered natively by Google Antigravity 2.0 / CLI primitives:
- **8 Dedicated Subagents** operating on isolated Git Worktrees (`Workspace: "share"`) and branched clones (`Workspace: "branch"`), orchestrated via 8 autonomous triggers (Triggers A through H) and the 6-field Structured Subagent Brief contract.
- **Mechanical Adaptive Lifecycle Hooks (`hooks.json`)** featuring a 4-tier cascade quality gate ([`scripts/adaptive-gate.sh`](./scripts/adaptive-gate.sh) with [`templates/CONSTRAINTS.md`](./templates/CONSTRAINTS.md)) and PreToolUse HTTP 304 conditional cache revalidation ([`hooks/research-cache.sh`](./hooks/research-cache.sh)).
- **Interactive Decision Modals (`ask_question`), Generative UI & Visual Report Preview Server ([`scripts/serve-report.sh`](./scripts/serve-report.sh))**, and dynamic prototype switcher bar ([`templates/prototype-switcher.html`](./templates/prototype-switcher.html)).
- **Macro-Refactoring Engine ([`skills/codemod/`](./skills/codemod/))** with a 3-step auto-rollback gate and **Dual-Mode Fixtures Engine ([`skills/scenario/`](./skills/scenario/))** supporting in-memory mocks (`--memory`) and relational databases (`--db`).
- **Semantic Pre-PR Security Gate ([`skills/security-audit/`](./skills/security-audit/))** evaluating 5 attack surface threat vectors and **Pre-Release Fan-Out Gate (`/ship`)** synthesizing code review and security audits into unified GO/NO-GO releases.
- **Zero-Dependency Lexical Routing Evaluator ([`scripts/internal/verify_routing.py`](./scripts/internal/verify_routing.py))** with 25 declarative evaluation cases ([`evals/cases/`](./evals/cases/)) and a 300-pair collision matrix gate.
- **Cognitive Boost Mode (`/boost`)** for high-fog architectural exploration ([`skills/wayfinder/`](./skills/wayfinder/)).

---

## 2. Structural Invariants

1. **Decoupled & Standalone Plugin**:
   The entire suite under this repository is 100% independent of any local machine memory engines or non-standard background daemons. It installs and runs as an official Antigravity Plugin ([`plugin.json`](./plugin.json)) across any project or team workspace.
2. **Language Policy**:
   Conversations with the developer (Bang Ben) are conducted in Indonesian (Bahasa Indonesia). All codebase files, skill runbooks, subagent definitions, hooks, documentation, and artifacts must be authored strictly in English.
3. **Autonomous State Tracking**:
   The agent must proactively update [`PROJECT_STATE.md`](./PROJECT_STATE.md) whenever a skill, subagent, hook, rule, or architectural milestone is added, modified, or completed without requiring user reminders.
4. **Host Environment Execution Protocol**:
   On host environments with wildcard sandbox constraints (`sandbox configuration error: readonly /etc/*: globs not supported`), execute terminal commands with `BypassSandbox: true`. Avoid redundant failing sandboxed round-trips.
5. **Anti-Truncation & Read-Before-Write Discipline**:
   NEVER output lazy placeholder comments (`// ... existing code ...`) or perform blind file edits. Every file written or chunk replaced must contain complete, runnable code verified by prior inspection.

---

## 3. High-Level System Architecture

```mermaid
flowchart TD
    subgraph PluginBundle["Antigravity Plugin Bundle (agy-matt)"]
        PJ["plugin.json (Manifest: 25 Skills, 8 Agents, Prompts)"]
        RULES["rules/*.md (7 Rules: Master Composer AGENTS.md)"]
        HOOKS["hooks.json (Adaptive Stop Gate & PreToolUse Web Cache)"]
        EVALS["evals/ (25 Routing Cases & Collision Gate)"]
        SCRIPTS["scripts/ (Integrity, Adaptive Gate, Report Server, Swarm)"]
        TEMPLATES["templates/ (CONSTRAINTS.md, DoD, HTML Reports, Factories)"]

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

        subgraph SkillsSuite["Skills Ecosystem (skills/ — 25 Skills)"]
            S_GETTING["Getting Started (2)<br/>setup-matt-pocock-skills, ask-matt"]
            S_MAIN["Main Flow (5)<br/>grill-with-docs, to-spec, to-tickets, implement, code-review"]
            S_SHAPING["Shaping (3)<br/>wayfinder, prototype, research"]
            S_ENG["Engineering (9)<br/>improve-codebase-architecture, diagnosing-bugs, triage, wizard, implement-spawn, codemod, scenario, security-audit, retro"]
            S_REF["Reference Skills (5)<br/>pr, codebase-design, domain-modeling, grilling, tdd"]
            S_PROD["Productivity Skills (1)<br/>writing-for-agents"]
        end
    end

    PJ --> RULES
    PJ --> HOOKS
    PJ --> EVALS
    PJ --> SCRIPTS
    PJ --> TEMPLATES
    PJ --> Subagents
    PJ --> SkillsSuite
```

---

## 4. Deep Integration with Antigravity Primitives

### 4.1 Subagent Swarms & Git Worktrees
In Matt Pocock's original design, multi-ticket implementation attempts to manage tickets sequentially in one context or assumes abstract background processes.
- **Antigravity Upgrade**:
  - Multi-ticket DAG orchestration uses [`/implement-spawn`](./skills/implement-spawn/SKILL.md) (spawning isolated worker conversation tabs) or opt-in native `/swarm`, while single-ticket execution via [`/implement`](./skills/implement/SKILL.md) dispatches [`agents/spec-implementer.md`](./agents/spec-implementer.md).
  - Uses `Workspace: "share"` (Git Worktree). Each subagent implements its ticket on an isolated worktree branch without file collisions or merge contention.
  - Subagents communicate completion via the native message bus (`send_message`).
  - **Swarm Hygiene & Environment Provisioning**: Supported by [`scripts/prune-worktrees.sh`](./scripts/prune-worktrees.sh) (removes dead worktree registrations and merged branches) and [`scripts/setup-worktree-env.sh`](./scripts/setup-worktree-env.sh) (replicates test environments and isolated worktree databases).
  - **8 Autonomous Delegation Triggers**: Codified in [`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md) (Triggers A through H covering the complete 8-subagent suite).
  - **6-Field Structured Subagent Brief Contract**: Enforces strict semantic XML delimiters (`<role_and_objective>`, `<context_pointers>`, `<architectural_seam>`, `<verification_gate>`, `<strict_guardrails>`, `<completion_protocol>`) with sparse context pointers rather than raw context dumps.

### 4.2 Mechanical Lifecycle Hooks & Adaptive Quality Gates
Matt Pocock emphasizes *Verification as Proof* (TDD red-green-refactor, `tsc --noEmit`, never trusting assumptions).
- **Antigravity Upgrade**:
  - **Adaptive `Stop` Gate**: [`hooks.json`](./hooks.json) routes termination through [`scripts/adaptive-gate.sh`](./scripts/adaptive-gate.sh) and `scripts/internal/adaptive_gate.py`. Implements a 4-tier cascade:
    1. *Tier 1*: Project-specific verification script (`scripts/verify-build.sh` or npm/pnpm `test`).
    2. *Tier 2*: Declarative quality thresholds in [`templates/CONSTRAINTS.md`](./templates/CONSTRAINTS.md) and expiring exceptions with ISO-8601 validity dates.
    3. *Tier 3*: Monorepo detection (`pnpm-workspace.yaml`, `turbo.json`, `lerna.json`), Prisma schema generation pre-checks, and test runner chaining.
    4. *Tier 4*: Fallback typecheck (`tsc --noEmit`).
  - **WebFetch Research Cache Hook**: [`hooks/research-cache.sh`](./hooks/research-cache.sh) runs as a `PreToolUse` hook on web calls. Computes SHA-256 URL hashes, performs HTTP 304 conditional revalidation with ETags, and exits with code 2 to stream cached bodies with zero network latency.
  - **Declarative Presets**: Opt-in lifecycle hooks in [`templates/hooks/feedback-hooks.json`](./templates/hooks/feedback-hooks.json) providing PreInvocation hints and PostToolUse formatters.

### 4.3 Generative UI & Visual Architecture Reports
Architectural refactoring requires intuitive visual communication beyond plain terminal text.
- **Antigravity Upgrade**:
  - **Local Preview Server**: [`scripts/serve-report.sh`](./scripts/serve-report.sh) and `scripts/internal/report_server.py` provide a zero-dependency Python 3 HTTP server with dynamic port fallback (default 4173), WSL2/LAN binding (`0.0.0.0`), 10-minute idle auto-shutdown, and cross-platform browser opening.
  - **Design Token System**: [`templates/report-tokens.css`](./templates/report-tokens.css) defines light/dark design tokens and typography for visual architecture reports.
  - **Visual Architecture Reports**: [`templates/report-template.html`](./templates/report-template.html) renders side-by-side Before/After Mermaid diagrams with Ousterhout depth criteria badges.
  - **Floating Prototype Switcher Bar**: [`templates/prototype-switcher.html`](./templates/prototype-switcher.html) provides an isolated variant switcher bar with URL query parameter synchronization (`?variant=A|B|C`) and keyboard hotkeys (`1`, `2`, `3`).

### 4.4 Macro-Refactoring & Fixtures Engine
Large-scale structural refactoring and TDD fixture setup require automated tooling and isolated data models.
- **Antigravity Upgrade**:
  - **Deterministic AST Codemods**: [`skills/codemod/`](./skills/codemod/) and [`scripts/codemod.sh`](./scripts/codemod.sh) execute TypeScript AST transformations in <2 seconds, protected by a deterministic 3-step auto-rollback gate (clean git check, AST transform, auto-rollback on compiler errors).
  - **Dual-Mode Scenario Engine**: [`skills/scenario/`](./skills/scenario/) and [`skills/scenario/resources/factory-template.ts`](./skills/scenario/resources/factory-template.ts) generate type-safe domain factories derived directly from ORM schemas. Supports Mode `--memory` for unit TDD and Mode `--db` with foreign-key topological ordering for isolated worktree databases.

### 4.5 Semantic Defense-in-Depth & Pre-PR Security Gate
Security must be enforced deterministically before code merges into protected branches.
- **Antigravity Upgrade**:
  - **Dedicated Security Auditor**: [`agents/security-auditor.md`](./agents/security-auditor.md) and [`skills/security-audit/`](./skills/security-audit/) audit server attack surfaces against 5 full-stack threat vectors:
    1. Broken Object-Level Authorization (BOLA/IDOR) & multi-tenancy leaks.
    2. Unauthenticated Server Actions & missing session checks.
    3. Boundary schema validation gaps (Zod/Valibot).
    4. Mass assignment vulnerabilities on database writes.
    5. Client secret and private credential leakage.
  - **Pre-PR Trigger H Gate**: Automatically dispatches security audits when staged diffs modify attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`).
  - **Pre-Release Fan-Out Gate (`/ship`)**: [`skills/pr/`](./skills/pr/) synthesizes parallel 1-turn dispatches (`code-reviewer` + `security-auditor`) into a unified `## Ship Decision: GO | NO-GO` with a mandatory Rollback Plan.

### 4.6 Lexical Routing Evaluator & Collision Gate
Multi-skill agent systems suffer from description overlap and routing confusion.
- **Antigravity Upgrade**:
  - **Zero-Dependency Evaluator**: [`scripts/internal/verify_routing.py`](./scripts/internal/verify_routing.py) evaluates 25 declarative test cases in [`evals/cases/`](./evals/cases/).
  - **Stemmed Lexical Tokenizer**: Employs suffix stemming and 2x name token weighting for exact skill matching.
  - **Collision Matrix Gate**: Audits all 300 pairwise description combinations to guarantee zero semantic ambiguity (warnings at $\ge 0.50$, errors at $\ge 0.75$).
  - **Pairwise Owner Assertions**: Enforces negative assertions ensuring similar skills (e.g., `tdd` vs `implement`, `grilling` vs `grill-with-docs`) never cross-trigger.

### 4.7 Interactive Grilling & Cognitive Boost Mode
Complex architecture demands active stress-testing and deep exploratory planning.
- **Antigravity Upgrade**:
  - **Native Decision Modals**: Utilizes Antigravity's native `ask_question` tool with selectable options and default recommendations, enabling frictionless one-click user sign-off.
  - **Mermaid Task DAGs**: Renders decision trees, domain glossary maps, and tracer-bullet DAGs visually in Antigravity Markdown Artifacts.
  - **Cognitive Boost Mode**: Activates `/boost` mode (deep multi-perspective reasoning) during `/wayfinder` to systematically map greenfield uncertainty.

### 4.8 Command Center Tab Spawner & Filesystem Background Watcher (`/implement-spawn`)
Multi-ticket execution across complex DAGs suffers from manual clipboard fatigue and inter-session communication bottlenecks.
- **Antigravity Upgrade**:
  - **Programmatic Tab Spawning**: Spawns isolated worker tabs via `agentapi new-conversation` with an ultra-lean starter prompt (`/implement .scratch/<slug>/issues/<NN>-<name>.md`).
  - **Filesystem Background Watcher (`--watch`)**: Command Center runs `.agents/plugins/agy-matt/scripts/agy-matt spawn --watch` as a background task (`WaitMsBeforeAsync: 500`) and sleeps peacefully. Avoids fragile network ConnectRPC IPC (`PermissionDenied`). When workers complete tickets (`.pending_signal_<tid>.json` or `task-graph.md`), the watcher exits 0, and Antigravity delivers a native `<SYSTEM_MESSAGE>` to reactively wake the Command Center.
  - **Claim Authorization Tokens (`.spawn_claim_<tid>`)**: Atomically writes authorization tokens on pre-claim, redeemed by worker sessions at Step 1 to eliminate false-positive self-collision rejections (`[ERR-EXCL-03]`).
  - **Command Center Stop Hook Disarm**: Exempts the Command Center session from the Adaptive Quality Gate Stop hook (`adaptive-gate.sh`) via `commandCenterConvId` matching and dirty source code inspection, preventing infinite termination blocks.

---

## 5. Plugin Directory Layout

```text
/srv/agy-workspaces/booster/agy-matt/
├── plugin.json               # Plugin manifest (25 skills, 8 agents, suggested prompts)
├── README.md                 # Public documentation and usage instructions
├── ARCHITECTURE.md           # Authoritative architectural blueprint (this document)
├── PROJECT_STATE.md          # Real-time roadmap tracker & completed tracks
├── GLOSSARY.md               # Ubiquitous domain terminology
├── CODING_STANDARDS.md       # Root pointer to standards & shell guidelines
├── hooks.json                # Bundled lifecycle quality gates (Stop & PreToolUse)
├── rules/                    # 7 Rules governing model behavior and standards
│   ├── AGENTS.md             # Master Composer entrypoint (Antigravity @[label](path))
│   ├── gemini-behavior-guardrails.md # Anti-truncation, read-before-write, anti-sycophancy
│   ├── subagent-orchestration.md     # Swarm orchestrator, Triggers A-H, 6-field brief
│   ├── prompt-engineering-discipline.md # XML delimiters, budgeting, chain-of-thought
│   ├── typescript-standards.md       # Total TypeScript standards (zero any, Zod boundaries)
│   ├── tdd-and-verification.md       # Red-green-refactor loop & empirical proofs
│   └── architectural-principles.md   # Deep modules, deletion test, ADR gates
├── evals/                    # 25 Declarative routing evaluation test cases
│   └── cases/                # JSON test suites (e.g., ask-matt.json, tdd.json)
├── hooks/                    # Mechanical lifecycle hook scripts
│   └── research-cache.sh     # PreToolUse HTTP 304 conditional cache revalidator
├── agents/                   # 8 Dedicated specialized subagents
│   ├── bug-diagnoser.md      # Tight feedback loop explorer
│   ├── code-reviewer.md      # Standards & Spec 2-axis diff reviewer
│   ├── design-explorer.md    # Design It Twice interface explorer
│   ├── issue-triager.md      # Inbound issue & PR empirical triager
│   ├── primary-researcher.md # Tier 1/2 primary sources fact-finder
│   ├── prototype-builder.md  # Throwaway logic & UI spike builder
│   ├── security-auditor.md   # Semantic security auditor (5 vectors & severity gate)
│   └── spec-implementer.md   # Autonomous ticket builder on Git worktrees
├── skills/                   # 25 Standalone skill runbooks across 6 categories
│   ├── ask-matt/             # Master flow router & phase boundaries guide
│   ├── code-review/          # 2-Axis reviewer (Standards & Spec)
│   ├── codebase-design/      # Deep modules, seams & Design It Twice
│   ├── codemod/              # AST transformation engine with auto-rollback
│   ├── diagnosing-bugs/      # Pass/fail loop, predictions & probe tags
│   ├── domain-modeling/      # Active GLOSSARY.md & 3-gate ADR modeling
│   ├── grill-with-docs/      # Stateful interview orchestrator
│   ├── grilling/             # Design tree interview primitive
│   ├── implement/            # Single-ticket TDD execution engine
│   ├── implement-spawn/      # Command Center tab spawner & filesystem watcher
│   ├── improve-codebase-architecture/ # Deepening survey & visual HTML report
│   ├── pr/                   # Evidence-driven PR generator & Pre-Release gate
│   ├── prototype/            # Logic & UI prototype spikes with switcher
│   ├── research/             # Background fact-finding & cited notes
│   ├── retro/                # Environment auditor & hooks.json generator
│   ├── scenario/             # Dual-mode state & fixture generator (--memory/--db)
│   ├── security-audit/       # Semantic defense-in-depth attack surface audit
│   ├── setup-matt-pocock-skills/ # Repo scaffolding (issues, labels, domain docs)
│   ├── tdd/                  # Test-driven development engine
│   ├── to-spec/              # Technical specification synthesizer
│   ├── to-tickets/           # Tracer-bullet DAG task deconstructor
│   ├── triage/               # Inbound issue/PR triage 5-state FSM
│   ├── wayfinder/            # Greenfield decision-mapping & fog DAGs
│   ├── wizard/               # Interactive bash wizard for manual steps
│   └── writing-for-agents/   # Meta-engineering for agent-consumed docs
├── templates/                # Declarative quality templates, UI assets & presets
│   ├── CONSTRAINTS.md        # Quality floors, numerical thresholds & expiring exceptions
│   ├── definition-of-done.md # 5-phase completion criteria checklist
│   ├── matt-gate.json        # Declarative adaptive gate overrides
│   ├── plugins.json          # Workspace plugin activation template
│   ├── report-tokens.css     # Light/dark theme design tokens
│   ├── report-template.html  # Responsive visual architecture report
│   ├── prototype-switcher.html # Floating prototype variant switcher bar
│   ├── codemod/              # ts-morph and native TS transformer templates
│   ├── hooks/feedback-hooks.json # PreInvocation hints & PostToolUse formatters
│   └── scenario/factory-template.ts # Type-safe factory function blueprint
├── scripts/                  # Zero-dependency Bash & Python 3 tooling
│   ├── adaptive-gate.sh      # Adaptive quality gate runner
│   ├── codemod.sh            # AST codemod runner with auto-rollback gate
│   ├── enable-in-project.sh  # Project-level plugin activator
│   ├── install-git-hooks.sh  # Git pre-commit hook installer
│   ├── prune-worktrees.sh    # Git worktree swarm cleaner
│   ├── serve-report.sh       # Local visual report preview server
│   ├── setup-worktree-env.sh # Worktree environment & database provisioner
│   ├── verify-plugin-integrity.sh # Mechanical plugin validator & eval runner
│   └── internal/             # Zero-dependency Python 3 engine internals
│       ├── adaptive_gate.py  # 4-tier cascade quality gate engine
│       ├── report_server.py  # Local HTTP preview server with idle timeout
│       ├── verify_integrity.py # Frontmatter, links, manifest & schema validator
│       └── verify_routing.py # Lexical routing evaluator & collision gate
└── docs/adr/                 # 10 Architectural Decision Records
    ├── 0001-zero-dependency-plugin-integrity-validator.md
    ├── 0002-adaptive-lifecycle-hooks-and-swarm-hygiene.md
    ├── 0003-generative-ui-and-visual-report-presets.md
    ├── 0004-fullstack-workflow-adaptations.md
    ├── 0005-macro-refactoring-and-state-fixtures.md
    ├── 0006-semantic-defense-in-depth-and-pre-pr-security-gate.md
    ├── 0007-agent-prompting-discipline-and-swarm-ux-ergonomics.md
    ├── 0008-zero-dependency-lexical-routing-evaluator-and-collision-gate.md
    ├── 0009-empirical-gates-and-behavioral-hardening.md
    └── 0010-workspace-scoped-plugin-distribution.md
```

---

## 6. Guidelines for Sagas & New Agent Sessions

When a fresh agent session starts in this workspace:
1. **Immediate Inspection**: Read [`PROJECT_STATE.md`](./PROJECT_STATE.md) to restore full context, completed tracks, and the active frontier.
2. **Architectural Alignment**: Reference [`ARCHITECTURE.md`](./ARCHITECTURE.md) (this document) to maintain high-level design principles, subagent swarm protocols, adaptive hook contracts, and quality gates.
3. **Continuous State Reflection**: Update [`PROJECT_STATE.md`](./PROJECT_STATE.md) proactively whenever any milestone, skill, subagent, or rule is modified or added.
4. **Mechanical Verification**: Always verify changes via `./scripts/verify-plugin-integrity.sh` before declaring tasks complete.
