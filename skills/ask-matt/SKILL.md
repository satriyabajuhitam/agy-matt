---
name: ask-matt
description: >-
  Determine which engineering skill or flow fits your current situation.
  Acts as the master router over Matt Pocock's complete 25-skill engineering ecosystem,
  mapping your starting point across the 6 official categories and phase boundary decision gates.
  Use when determining which engineering skill or flow fits your current situation.
---

# Ask Matt: Master Flow Router (Antigravity Edition)

Determine which engineering skill, sequence of skills, or subagent flow fits your current engineering context.

> **Operational Principle: Recommend and Stop**
> This skill acts as a navigator, not an executor. When invoked, analyze the user's situation, map it to the corresponding flow across the 6 categories, identify the next immediate command to run, and stop. Do not start grilling, generating tickets, or writing code inside this invocation.

---

## The Complete 6-Category Navigation Map

```mermaid
flowchart TD
    subgraph S_GETTING["1. Getting Started"]
        G1["New repo / first-time setup"] -->|/setup-matt-pocock-skills| G2["Repo Scaffolding<br/>(Issues, Labels, Domain Docs)"]
        G2 --> ROUTER{"Where is your work at?"}
    end

    subgraph S_SHAPING["2. Shaping (High Fog & Spikes)"]
        ROUTER -- "Foggy greenfield idea" --> SH1["/wayfinder<br/>(Fog DAG, 1 ticket/session)"]
        ROUTER -- "Need runnable proof" --> SH2["/prototype<br/>(Logic HTML / 3 UI variants)"]
        ROUTER -- "Need external truth" --> SH3["/research<br/>(Primary sources, cited notes)"]
        SH1 --> MF1
        SH2 --> MF1
        SH3 --> MF1
    end

    subgraph S_MAIN["3. The Main Flow (Idea -> Ship)"]
        MF1["/grill-with-docs<br/>(Sharpen idea + Glossary/ADR)"] --> MF2["/to-spec<br/>(Testing seams & stories)"]
        MF2 --> MF3["/to-tickets<br/>(Tracer-bullet DAG task graph)"]
        MF3 -->|Single ticket| E_SINGLE["/implement<br/>(Driven by /tdd)"]
        MF3 -->|Multi-ticket graph| E_SWARM["/implement-spec<br/>(Git worktree swarm)"]
        E_SINGLE --> MF4["/code-review<br/>(Standards & Spec subagents)"]
        E_SWARM --> MF4
        MF4 --> MF5["/pr<br/>(Evidence-based PR description)"]
        MF5 --> MF6["/retro<br/>(Environment audit & hooks.json)"]
    end

    subgraph S_ENG["4. Engineering Operations"]
        ROUTER -- "Inbound issues / PRs piling up" --> ENG1["/triage<br/>(5-state FSM, claim verify)"]
        ROUTER -- "Hard bug / flaky regression" --> ENG2["/diagnosing-bugs<br/>(Tight loop + probe tags)"]
        ROUTER -- "Human secret / cloud cutover" --> ENG3["/wizard<br/>(Interactive bash wizard)"]
        ROUTER -- "Untangle module coupling" --> ENG4["/improve-codebase-architecture<br/>(Deepen modules, HTML report)"]
        ROUTER -- "Wide AST symbol refactor" --> ENG5["/codemod<br/>(AST transforms, <2s rollback)"]
        ROUTER -- "Relational test fixtures & seeds" --> ENG6["/scenario<br/>(Type-safe factories, memory/db)"]
        ROUTER -- "Attack surface / security audit" --> ENG7["/security-audit<br/>(5 threat vectors, AST audit)"]
        ENG1 --> MF1
        ENG2 --> MF6
        ENG7 --> MF5
    end

    subgraph S_REF["5. Reference Skills"]
        REF1["/codebase-design (Deep modules, deletion test)"]
        REF2["/domain-modeling (Active glossary, 3-gate ADR)"]
        REF3["/tdd (Red-green-refactor at public seams)"]
        REF4["/grilling (Design tree interview primitive)"]
    end

    subgraph S_PROD["6. Productivity Skills"]
        PROD1["/writing-for-agents (Authoring skills & rules)"]
    end

    E_SINGLE -.->|Underpinned by| REF3
    MF1 -.->|Underpinned by| REF2
    MF1 -.->|Underpinned by| REF4
    ENG4 -.->|Underpinned by| REF1
```

---

## 1. Getting Started: Repository Scaffolding

Before running any engineering flows in a fresh repository:
- **Run `/setup-matt-pocock-skills`**:
  - Scaffolds the repository's issue tracker (`gh`, `glab`, or local `.scratch/`).
  - Sets up canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`).
  - Configures domain documentation layout (`GLOSSARY.md`, `docs/adr/`, `docs/agents/`).
  - Updates the repository's `AGENTS.md` with the `## Agent skills` section.

---

## 2. Shaping: Navigating Uncertainty

When requirements are foggy, unproven, or depend on external APIs:
- **Massive, Foggy Greenfield Effort $\to$ `/wayfinder`**:
  - Builds an interactive Mermaid Fog DAG on the issue tracker.
  - Enforces a 1-decision-ticket per session budget, pushing back fog until clear enough for `/to-spec`.
- **Need Quick Runnable Proof $\to$ `/prototype`**:
  - Settles design questions with throwaway spikes:
    - *Logic Prototype*: Single-file runnable HTML demo pushing state models.
    - *UI Prototype*: 3 structurally distinct variants with an inline floating switcher.
- **External APIs or Unfamiliar Library $\to$ `/research`**:
  - Dispatches isolated research subagents to trace primary documentation (Tier 1/2 sources) and synthesize cited markdown notes without polluting the main session.

---

## 3. The Main Flow: Inception to Shipped Code

The canonical highway for delivering verified features into production:
1. **`/grill-with-docs`**:
   - Structured, stateful interview that sharpens product ideas while actively updating `GLOSSARY.md` and logging ADRs (`docs/adr/`).
2. **`/to-spec`**:
   - Synthesizes the settled discussion into a formal specification: validates the highest architectural seams, defines user stories, and tags `ready-for-agent`.
3. **`/to-tickets`**:
   - Deconstructs the specification into a Directed Acyclic Graph (DAG) of tracer-bullet tickets with explicit blocking edges.
4. **Implementation Phase**:
   - **Single Ticket / Linear Flow $\to$ `/implement`**:
     - Executes a single ticket, strictly honoring "never reopen the plan", driving TDD at verified seams, and verifying with `tsc --noEmit`.
   - **Multi-Ticket Graph $\to$ `/implement-spec`**:
     - Operates as a swarm orchestrator: computes the unblocked **Frontier**, spawns parallel worker subagents on Git Worktrees (`Workspace: "share"`), and continuously integrates completed slices into `feat/spec-*`.
5. **`/code-review`**:
   - Audits the staged branch along two independent axes via parallel subagents (`agents/code-reviewer.md`):
     - *Standards Axis*: Enforces TypeScript rigor, anti-`any`, and checks against the 12 Fowler code smells.
     - *Spec Axis*: Verifies 100% conformance against user stories and requirements.
6. **`/pr`**:
   - Synthesizes an evidence-driven PR body: includes visual summaries (pseudocode, call trees, diffs), empirical test verification, and merge danger assessments (Door & Blast Radius).
7. **`/retro`**:
   - Closes the development loop by auditing session friction and synthesizing deterministic Antigravity hooks (`hooks.json`).

---

## 4. Engineering Operations: Specialized Multipliers

- **Inbound Issues & External PRs Piling Up $\to$ `/triage`**:
  - Evaluates incoming issues against a 5-state finite state machine, checks prior rejections in `.out-of-scope/`, and prepares actionable agent briefs.
- **Tough Bugs, Flakiness, or Regressions $\to$ `/diagnosing-bugs`**:
  - Enforces a red-capable pass/fail signal before hypothesizing, tests 3-5 ranked predictions with tagged debug probes (`[DEBUG-xxxx]`), and seals the fix with a regression test.
- **Human-Only Cutover Steps (Secrets, OAuth, Cloud) $\to$ `/wizard`**:
  - Generates an interactive, idempotent bash wizard script with automatic browser launching and GitHub secret synchronization.
- **Untangle Module Coupling & Deepen Architecture $\to$ `/improve-codebase-architecture`**:
  - Surveys the codebase for shallow modules, models deepening opportunities, and presents Before/After visual HTML reports.
- **Wide AST Refactoring or Caller Migration $\to$ `/codemod`**:
  - Executes targeted TypeScript Abstract Syntax Tree (AST) transformations across dozens or hundreds of files in $<2$ seconds, protected by a deterministic 3-step auto-rollback gate.
- **Type-Safe Test Fixtures, Seed Data, or Mock State $\to$ `/scenario`**:
  - Generates TypeScript factory functions directly from ORM/schema domain models in either in-memory mode (`--memory`) for fast TDD or database mode (`--db`) with topological FK insertion.
- **Attack Surface Audit & Semantic Defense-in-Depth $\to$ `/security-audit`**:
  - Evaluates staged changes against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, boundary input validation, mass assignment prevention, client secret exposure) with severity scoring and remediation diffs.

---

## 5. Reference & Productivity Skills

- **`/codebase-design`**: Canonical deep module vocabulary (interface, depth, seam, adapter, leverage, locality), deletion test, 4 dependency categories, and "Design It Twice".
- **`/domain-modeling`**: Ubiquitous domain language modeling, glossary upkeep, and 3-gate ADR management.
- **`/tdd`**: Test-driven development engine driving the red-green-refactor cycle with vertical slicing.
- **`/grilling`**: Interactive interview primitive with Design Trees and unblocked frontier rounds.
- **`/writing-for-agents`**: Meta-engineering guide for writing agent-consumed markdown (context vs cognitive load, progressive disclosure, leading words, no-op pruning).

---

## 6. Phase Boundaries & Context Hygiene

When transitioning between major development phases, evaluate this ordered decision tree:
1. **Continue**: If the next phase requires verbatim transcript context as a primary source and token budget is $<150\text{k}$ tokens.
2. **`/clear`**: If previous exploration is settled and context is disposable.
3. **`/handoff`**: If moving across workspaces, machines, or handing off to another engineer.
4. **Subagent (`invoke_subagent`)**: If the task is self-contained and executable AFK (`Workspace: "share"` or `branch`).
5. **`/compact`**: Compress context when remaining in the same thread is necessary.

*(See [Phase Boundaries Guide](./references/PHASE-BOUNDARIES.md) for complete details).*

---

## Routing Quick-Reference Matrix (25 Skills)

| Situation / User Goal | Recommended Category | Primary Command / Action |
| :--- | :--- | :--- |
| First time configuring a repo for agent workflows | `getting-started` | Run `/setup-matt-pocock-skills` |
| Unsure which engineering flow fits current work | `getting-started` | Run `/ask-matt` |
| Have a fresh feature idea, need to flesh it out | `main-flow` | Run `/grill-with-docs` |
| Discussion is complete, need formal spec | `main-flow` | Run `/to-spec` |
| Spec is ready, need task breakdown & DAG | `main-flow` | Run `/to-tickets` |
| Assigned a single ticket to build test-first | `main-flow` | Run `/implement <ticket>` |
| Ready to build multi-ticket spec across worktrees | `engineering` | Run `/implement-spec` |
| Code written, need strict 2-axis quality audit | `main-flow` | Run `/code-review` |
| Feature ready to ship, need visual PR body | `reference-skills` | Run `/pr` |
| Session finished, want to prevent repeat friction | `main-flow` | Run `/retro` |
| Facing high uncertainty / greenfield fog | `shaping` | Run `/wayfinder` |
| Need quick throwaway proof (logic HTML / 3 UI variants) | `shaping` | Run `/prototype` |
| Need deep fact-finding on external docs or APIs | `shaping` | Run `/research` |
| Incoming GitHub issues / external PRs need triage | `engineering` | Run `/triage` |
| Dealing with hard bug, flaky test, or regression | `engineering` | Run `/diagnosing-bugs` |
| Need human secret setup, OAuth, or cloud cutover | `engineering` | Run `/wizard` |
| Want to refactor shallow modules into deep modules | `engineering` | Run `/improve-codebase-architecture` |
| Need wide AST symbol refactoring or caller migration across dozens of files | `engineering` | Run `/codemod` |
| Need type-safe relational test fixtures, seed data, or mock state models | `engineering` | Run `/scenario` |
| Public attack surface modified, need semantic security audit | `engineering` | Run `/security-audit` |
| Need guidance on deep module design & seams | `reference-skills` | Consult `/codebase-design` |
| Need to clarify domain terms & record ADRs | `reference-skills` | Run `/domain-modeling` |
| Need pure TDD red-green-refactor loop | `reference-skills` | Run `/tdd` |
| Need stateless grilling outside of a repository | `reference-skills` | Run `/grilling` |
| Authoring new skills, AGENTS.md, or agent prompts | `productivity-skills` | Consult `/writing-for-agents` |
