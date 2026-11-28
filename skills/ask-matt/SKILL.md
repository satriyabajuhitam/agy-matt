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
        MF1["/grill-with-docs<br/>(Sharpen idea + Glossary/ADR)"] -->|New domain| MF2_A["/to-spec<br/>(Greenfield living spec)"]
        MF1 -->|Existing domain| MF2_B["/to-spec --delta &lt;domain&gt;<br/>(Brownfield delta spec)"]
        MF2_A --> MF3["/to-tickets<br/>(Tracer-bullet DAG task graph)"]
        MF2_B --> MF3
        MF3 -->|Single ticket| E_SINGLE["/implement<br/>(Two-Stage Micro-Swarm:<br/>Builder + Improvement Worker)"]
        MF3 -->|Multi-ticket graph| E_SWARM["/implement-spawn or native /swarm<br/>(Command Center tabs / parallel swarm)"]
        E_SINGLE --> MF4["/code-review<br/>(Two-Axis Standards & Spec)"]
        E_SWARM --> MF4
        MF4 -->|Attack surfaces modified| MF5["/security-audit<br/>(Trigger H: 5 Vectors & Domain B)"]
        MF4 -->|Bypassed| MF6["/pr<br/>(Evidence-based PR description)"]
        MF5 --> MF6
    end

    subgraph S_ENG["4. Engineering Operations"]
        ROUTER -- "Inbound issues / PRs piling up" --> ENG1["/triage<br/>(5-state FSM, claim verify)"]
        ROUTER -- "Hard bug / flaky regression" --> ENG2["/diagnosing-bugs<br/>(Tight loop + probe tags)"]
        ROUTER -- "Human secret / cloud cutover" --> ENG3["/wizard<br/>(Interactive bash wizard)"]
        ROUTER -- "Untangle module coupling" --> ENG4["/improve-codebase-architecture<br/>(Deepen modules, HTML report)"]
        ROUTER -- "Wide AST symbol refactor" --> ENG5["/codemod<br/>(AST transforms, <2s rollback)"]
        ROUTER -- "Relational test fixtures & seeds" --> ENG6["/scenario<br/>(Type-safe factories, memory/db)"]
        ROUTER -- "Attack surface / security audit" --> ENG7["/security-audit<br/>(5 threat vectors, AST audit)"]
        ROUTER -- "Repeat friction / env audit" --> ENG8["/retro<br/>(On-demand env audit & hooks)"]
        ENG1 --> MF1
        ENG7 --> MF6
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
2. **Specification Phase (`/to-spec`)**:
   - **Greenfield Mode $\to$ `/to-spec`**:
     - Brand-new capabilities or unchartered domains. Synthesizes settled discussion into a baseline Living System Specification (`docs/specs/<domain>/spec.md`) with comprehensive Given/When/Then scenarios defining permanent public seam contracts.
   - **Brownfield Delta Mode $\to$ `/to-spec --delta <domain>`**:
     - Modifying, extending, or deprecating existing capabilities. Synthesizes changes into a Delta Specification (`.scratch/<slug>/spec.md`) with explicit `## ADDED Requirements`, `## MODIFIED Requirements` (protected by Additive Scenario Merging; unmentioned baseline scenarios are preserved), and `## REMOVED Requirements`.
3. **`/to-tickets`**:
   - Deconstructs the specification into a Directed Acyclic Graph (DAG) of tracer-bullet tickets with explicit blocking edges. Automatically schedules Ticket 01 `[PRUNE]` if `## REMOVED Requirements` are present in a delta specification.
4. **Implementation Phase**:
   - **Single Ticket / Linear Flow (Frontier Size `1`) $\to$ `/implement`**:
     - Operates as a lean **Pipeline Coordinator** driving the **Two-Stage Micro-Swarm** loop (`Workspace: "inherit"`): Milestone 1 dispatches Stage 1 background builder (`spec-implementer`) with the Skeptical Reporting Protocol (3-tier verification record: Deep, Shallow, Unverified), Milestone 2 dispatches Stage 2 adversarial improvement worker (`code-reviewer` in break-and-fix mode), Milestone 3 locks completion behind the physical **Double-Verification Gate** (`./scripts/verify-build.sh` or `tsc --noEmit && npm test` with exit code 0), and enforces the **Single-Notification Stream Invariant** (silent pre-call dispatch, single post-dispatch milestone blockquote, conversational preamble ban). Includes the `--direct` escape hatch for trivial 1-line maintenance.
   - **Dual-Engine Multi-Ticket Orchestration ([DUAL-ENG-01], [DUAL-ENG-02], [EDGE-DUAL-ENG-01], [SWARM-COMP-01])**:
     - **Primary Parallel Engine (`>= 2` orthogonal tickets) $\to$ Native `/swarm` (`workspace: "share"`)**: Designated as the primary engine for parallel multi-ticket waves, executing `@author` workers in isolated Git worktrees via `workspace: "share"` with explicit `Owns` (`**Seam:**`) and `Must Not Touch` boundaries, live Swarm UI observability, dynamic model switching, and sibling fault isolation.
     - **Verifier Scaling Ratio & Routing ([EDGE-SWARM-COMP-01])**: Enforces a verifier scaling ratio of 1 `@verifier` per 2–4 `@author` workers, validating completed author worktree branches sequentially via zero-copy `#seq` board pointers before integration. For a single unblocked ticket (frontier size `1`), the router directs execution to `/implement` (1-turn `invoke_subagent` micro-swarm) rather than incurring multi-agent `/swarm` board overhead.
     - **Lazy Verifier Activation Invariant ([ERR-SWARM-COMP-01])**: Strictly prohibits calling `swarm{action: "add"}` for `@verifier` simultaneously with `@author` on Turn 1 (which wakes `@verifier` immediately on an empty state and wastes ~16,000 input tokens). The `@verifier` worker is added or awakened ONLY after at least one `@author` has committed code to its worktree branch and posted task completion on the swarm board.
     - **Standalone Sidebar-Tab Engine $\to$ Hardened `/implement-spawn` (`.agents/plugins/agy-matt/scripts/agy-matt spawn --feature <slug>`)**: Designated for persistent top-level sidebar tabs via `agentapi new-conversation` (omitting `--model` by default to inherit the session model) or standalone shared-tree execution (`/implement-spawn --feature <slug> --frontier --auto` at safe default `concurrency=1`; `--allow-shared-tree` opt-in for `> 1`; `--native-watch` multi-wave auto-chaining with `--single-wave` opt-in; `[PROGRESS]` inactivity observability with `stall_timeout=600s`).
     - **`run_workflow` — Strictly Read-Only Discovery & Evaluation Fan-Outs**: Scoped exclusively to read-only parallel fan-outs (e.g., parallel codebase research, 2-axis code review + security audit aggregation). Explicitly enforces both Antigravity 2.x runtime constraints: (a) workflow agents cannot prompt users for ungranted approvals (calls are denied), and (b) any single failure inside `parallel()` cancels all sibling agents. Mutable multi-ticket implementation waves MUST NOT be routed to `run_workflow`.
5. **`/code-review`**:
   - Audits the staged branch along two independent axes via parallel subagents (`agents/code-reviewer.md`):
     - *Standards Axis*: Enforces TypeScript rigor, anti-`any`, and checks against the 13 Fowler code smells.
     - *Spec Axis*: Verifies 100% conformance against user stories, testing seams, and tripartite delta specification requirements (`ADDED`, `MODIFIED`, `REMOVED`).
   - Persists detailed findings exclusively to `.scratch/<feature-slug>/code-review.md` on disk with zero Brain UI card mirroring.
6. **`/security-audit`**:
   - Pre-PR Semantic Defense-in-Depth Gate (Trigger H): Evaluates the staged diff against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, boundary input validation, mass assignment, client secret exposure) and Domain B tooling/platform surfaces (CLI scripts, subprocess execution, SQLite queries, hooks).
   - If public attack surfaces were touched, execution blocks on Critical/High vulnerabilities with copy-paste remediation patch diffs; non-security diffs bypass Trigger H with zero latency.
   - Persists detailed findings exclusively to `.scratch/<feature-slug>/security-audit.md` on disk.
7. **`/pr`**:
   - Pre-PR Living Spec Reconciliation: runs `.agents/plugins/agy-matt/scripts/agy-matt spec --reconcile .scratch/<slug>/spec.md` to merge delta specifications into living specifications (`docs/specs/<domain>/spec.md`) and stages them alongside code.
   - Autonomous Report Ingestion: harvests existing on-disk evaluation reports (`.scratch/<slug>/code-review.md` and `security-audit.md`) directly into `## Ship Decision` with zero subagent latency.
   - Synthesizes an evidence-driven PR body: injects the `## Specification Delta` audit section directly into the pull request description alongside visual summaries (pseudocode, call trees, diffs), empirical test verification, and merge danger assessments (Door & Blast Radius).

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
- **On-Demand Session Friction Audit & Hook Synthesis $\to$ `/retro`**:
  - Invoked on demand when sessions encounter repeat friction (never triggered automatically on smooth Main Flow runs). Audits friction across 7 categories, proposes workspace-native automated checks or Antigravity hooks (`.agents/hooks.json` in consumer workspaces), and isolates upstream plugin defects without mutating vendored plugin bundles.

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

## 7. Ready-to-Run Starter Prompt Templates (Zero-Click Routing)

When `/ask-matt` identifies the target skill, it equips the user with a **Ready-to-Run Starter Prompt** containing precise context pointers and execution guardrails under the **Zero-Click Push Invariant**.

### A. Brownfield Delta Specification (`/to-spec --delta`)
When modifying, extending, or deprecating existing capabilities within an established domain, provide this fenced prompt with explicit line anchors to the target Living System Specification:

````markdown
```markdown
/to-spec --delta <domain>
Context: docs/specs/<domain>/spec.md#L1-L120
Target Domain: <domain>
Output: .scratch/<feature-slug>/spec.md
Instructions:
1. Inspect existing living specification at docs/specs/<domain>/spec.md.
2. Synthesize delta requirements into ## ADDED Requirements, ## MODIFIED Requirements, and ## REMOVED Requirements.
3. Enforce Additive Scenario Merging: preserve all unmentioned baseline Given/When/Then scenarios.
4. Verify highest architectural seams and define explicit [TAG-ID] scenario tags.
5. Publish to issue tracker with ready-for-agent label.
```
````

### B. Greenfield Specification (`/to-spec`)
When establishing a brand-new domain or system capability without existing living specifications:

````markdown
```markdown
/to-spec <domain>
Context: Settled conversation decisions, GLOSSARY.md, docs/adr/
Output: docs/specs/<domain>/spec.md
Instructions:
1. Verify highest architectural seams for the new domain.
2. Author comprehensive Given/When/Then scenarios for all baseline requirements.
3. Establish Tier 3 Living System Specification and publish with ready-for-agent label.
```
````

### C. Single-Ticket Micro-Swarm Execution (`/implement`)
When executing an assigned ticket from the task graph, provide this fenced prompt with precise context pointers, seam contracts, and verification commands under the **Zero-Click Push Invariant**:

````markdown
```markdown
/implement <ticket-path>
Context: <spec-path>#Lxx-Lyy, docs/adr/<adr-num>-<slug>.md
Seam: <target-seam-file> and <target-test-file>
Verification: ./scripts/verify-build.sh (or tsc --noEmit && npm test)
Guardrails: Transition to Pipeline Coordinator, dispatch spec-implementer (Stage 1) with Skeptical Reporting, dispatch code-reviewer (Stage 2) with break-and-fix mandate, enforce Double-Verification Gate exit code 0.
```
````

---

## Routing Quick-Reference Matrix (25 Skills)

| Situation / User Goal | Recommended Category | Primary Command / Action |
| :--- | :--- | :--- |
| First time configuring a repo for agent workflows | `getting-started` | Run `/setup-matt-pocock-skills` |
| Unsure which engineering flow fits current work | `getting-started` | Run `/ask-matt` |
| Have a fresh feature idea, need to flesh it out | `main-flow` | Run `/grill-with-docs` |
| Discussion is complete, need formal spec | `main-flow` | Run `/to-spec` |
| Modifying or extending existing capabilities | `main-flow` | Run `/to-spec --delta <domain>` |
| Inspecting current system guarantees | `main-flow` | Consult `docs/specs/<domain>/spec.md` (Tier 3) |
| Spec is ready, need task breakdown & DAG | `main-flow` | Run `/to-tickets` |
| Assigned a single ticket to build test-first | `main-flow` | Run `/implement <ticket>` (Two-Stage Micro-Swarm) |
| Ready to build multi-ticket spec in parallel | `engineering` | Run `/implement-spawn` (or opt-in native `/swarm`) |
| Code written, need strict 2-axis quality audit | `main-flow` | Run `/code-review` |
| Feature ready to ship, need visual PR body | `reference-skills` | Run `/pr` |
| Repeat workflow friction, want automated checks or hooks | `engineering` | Run `/retro` |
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
