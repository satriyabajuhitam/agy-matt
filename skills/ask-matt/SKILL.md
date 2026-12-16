---
name: ask-matt
description: >-
  Determine which engineering skill or flow fits your current situation.
  Acts as the master router over Matt Pocock's complete engineering skill ecosystem,
  mapping your starting point across the 6 official categories and phase boundary decision gates.
  Use when determining which engineering skill or flow fits your current situation.
---

# Ask Matt: Master Flow Router (Antigravity Edition)

Determine which engineering skill, sequence of skills, or subagent flow fits your current engineering context.

> **Operational Principle: Recommend and Stop**
> This skill acts as a navigator, not an executor. Analyze the user's situation, map it to the corresponding flow across the 6 categories, emit the next immediate 1-line command in a 4-backtick bash block, and stop. Never start grilling, generating tickets, or writing code inside this invocation.

---

## The 6-Category Navigation Map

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
        MF3 -->|Single ticket| E_SINGLE["/implement<br/>(Two-Stage Micro-Swarm)"]
        MF3 -->|Multi-ticket graph| E_SWARM["Native /swarm (primary) or /implement-spawn<br/>(Parallel worktrees / maintenance-only fallback)"]
        ROUTER -- "Scoped 1-3 file quick fix" --> LITE["/lite<br/>(5-phase single-session fast track)"]
        E_SINGLE --> MF4["/code-review<br/>(Two-Axis Standards & Spec)"]
        E_SWARM --> MF4
        LITE --> MF6
        MF4 -->|Attack surfaces modified| MF5["/security-audit<br/>(Trigger H: 5 Vectors & Domain B)"]
        MF4 -->|Bypassed| MF6["/pr<br/>(Evidence-based PR description)"]
        MF5 --> MF6
    end

    subgraph S_ENG["4. Engineering Operations"]
        ROUTER -- "Inbound issues / PRs piling up" --> ENG1["/triage"]
        ROUTER -- "Hard bug / flaky regression" --> ENG2["/diagnosing-bugs"]
        ROUTER -- "Human secret / cloud cutover" --> ENG3["/wizard"]
        ROUTER -- "Untangle module coupling" --> ENG4["/improve-codebase-architecture"]
        ROUTER -- "Wide AST symbol refactor" --> ENG5["/codemod"]
        ROUTER -- "Relational test fixtures & seeds" --> ENG6["/scenario"]
        ROUTER -- "Attack surface / security audit" --> ENG7["/security-audit"]
        ROUTER -- "Repeat friction / env audit" --> ENG8["/retro"]
        ROUTER -- "Living spec vs code drift" --> ENG9["/spec-drift"]
        ENG1 --> MF1
        ENG7 --> MF6
    end

    subgraph S_REF["5. Reference & 6. Productivity"]
        REF1["/codebase-design"]
        REF2["/domain-modeling"]
        REF3["/tdd"]
        REF4["/grilling"]
        PROD1["/writing-for-agents"]
    end
```

---

## 1. Getting Started: Repository Scaffolding

Before running engineering flows in a fresh repository, run `/setup-matt-pocock-skills` to scaffold the issue tracker (`gh`, `glab`, or `.scratch/`), triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), domain docs (`GLOSSARY.md`, `docs/adr/`, `docs/agents/`), and `AGENTS.md`.

---

## 2. Shaping: Navigating Uncertainty

- **`/wayfinder`**: Massive, foggy greenfield efforts; builds a Mermaid Fog DAG with a 1-decision-ticket-per-session budget until clear enough for `/to-spec`.
- **`/prototype`**: Throwaway spikes (*Logic Prototype* single-file HTML or *UI Prototype* 3 variants with switcher).
- **`/research`**: Bounded read-only background subagents tracing Tier 1/2 primary sources into cited Markdown notes.

---

## 3. The Main Flow: Inception to Shipped Code

1. **`/grill-with-docs`**: Stateful grilling interview updating `GLOSSARY.md` and `docs/adr/`.
2. **`/to-spec`**:
   - **Greenfield (`/to-spec`)**: Synthesizes a baseline Living System Specification (`docs/specs/<domain>/spec.md`).
   - **Brownfield (`/to-spec --delta <domain>`)**: Synthesizes a Delta Spec (`.scratch/<slug>/spec.md`) with `ADDED`, `MODIFIED` (Additive Scenario Merging), and `REMOVED` requirements.
3. **`/to-tickets`**: Deconstructs the spec into a tracer-bullet ticket DAG (`[PRUNE]` Ticket 01 if `REMOVED` requirements exist).
4. **Implementation Phase**:
   - **Frontier Size `1` $\to$ `/implement`**: Lean Pipeline Coordinator driving the Two-Stage Micro-Swarm (`Workspace: "inherit"`): Stage 1 `spec-implementer` with Skeptical Reporting, Stage 2 `code-reviewer` active improvement worker, and Stage 3 Double-Verification Gate (`[POLY-01]`, `[TYPE-01]`), enforcing Native Progress Telemetry and `--direct` escape hatch.
   - **Parallel Wave (`>= 2` orthogonal tickets) $\to$ Native `/swarm` (`workspace: "share"`) — Primary Parallel Engine**: Executes the wave-by-wave protocol in `swarm-dag-playbook.md` (`.agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md`) with isolated Git worktrees, `<= 8`-ticket advisory soft cap, `Owns`/`Must Not Touch` boundaries, 1 `@verifier` per 2–4 `@author` workers, and **Lazy Verifier Activation** (never spawn `@verifier` on Turn 1).
   - **Maintenance-Only Fallback $\to$ `/implement-spawn` (`.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>`)**: **Maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features), reserved for `> 8`-ticket sequential sidebar-tab DAGs or unattended standalone terminal runs via `agentapi new-conversation` (safe default `concurrency=1`, `--allow-shared-tree` for `> 1`, `--native-watch` multi-wave loop, `--single-wave` opt-in, `stall_timeout=600s`).
   - **Scoped `1–3` File Single-Session Work $\to$ `/lite`**: Standalone fast-track workflow (*Critique Pause* $\to$ *Checklist* $\to$ *Exec* $\to$ *Fresh Diff Review* $\to$ *Triage & Close*) without `/to-spec`/`/to-tickets` ceremony; escalates automatically at `>= 4` production files or cross-domain migrations.
   - **`run_workflow` — Read-Only Discovery & Evaluation Only**: Scoped to read-only research or 2-axis review + security audit fan-outs. Workflow agents follow the active permission preset and pause in their own conversation for ungranted approvals; any failure inside `parallel()` cancels siblings. Mutable implementation waves are barred.
5. **`/code-review`**: Two-axis diff audit (Axis A Standards + 13 Fowler smells; Axis B Spec conformance) persisted to `.scratch/<feature-slug>/code-review.md`.
6. **`/security-audit`**: Pre-PR Semantic Defense-in-Depth Gate (Trigger H) evaluating 5 full-stack threat vectors + Domain B CLI/tooling surfaces; persisted to `.scratch/<feature-slug>/security-audit.md`.
7. **`/pr`**: Runs `.agents/plugins/agy-matt/scripts/agy-matt spec reconcile .scratch/<slug>/spec.md`, harvests on-disk review/audit reports into `## Ship Decision`, and publishes an evidence-driven PR body.

---

## 4. Engineering Operations & Reference Skills

- **Engineering Operations**: `/triage` (5-state issue/PR triage), `/diagnosing-bugs` (red-green probe loop), `/wizard` (interactive human-only cutovers), `/improve-codebase-architecture` (deepen modules + HTML report), `/codemod` (AST refactors with `<2s` rollback), `/scenario` (`--memory`/`--db` type-safe fixtures), `/security-audit`, `/retro` (on-demand session friction & hook audit), `/spec-drift` (strictly read-only hybrid mechanical + semantic audit of `docs/specs/` vs live code, ideal for `/schedule`).
- **Reference & Productivity**: `/codebase-design` (deep modules, deletion test), `/domain-modeling` (glossary & 3-gate ADR), `/tdd` (Red-Green-Refactor), `/grilling` (Design Trees), `/writing-for-agents` (prompt/skill authoring).

---

## 5. Phase Boundaries & Context Hygiene

Evaluate at phase transitions (details in [Phase Boundaries Guide](./references/PHASE-BOUNDARIES.md)):
1. **Continue**: Next phase needs verbatim transcript and tokens $< 150\text{k}$.
2. **`/clear`**: Prior context is disposable.
3. **`/handoff`**: Moving across workspaces/machines/engineers.
4. **Subagent (`invoke_subagent`)**: Self-contained AFK task (`share` or `branch`).
5. **`/compact`**: Lossy compression fallback when remaining in-thread.

For explicit multi-line starter templates when requested, see [Starter Prompts Reference](./references/STARTER-PROMPTS.md). By default, emit only a 1-line command in a 4-backtick bash block.

---

## 6. Antigravity Model Mode Guidance

- **Antigravity Orchestrator Mode** (Planner + Executor dual-model conversation setting; `model: inherit` subagents invoked during execution turns inherit the Executor model without double orchestration): Recommended for single-session execution phases — `/implement`, `/implement --direct`, `/lite`, and `/diagnosing-bugs`. **Never** use Antigravity Orchestrator Mode for `/swarm` Coordinators (it introduces redundant Planner-Executor handoffs on every swarm board message).
- **Single Strong Model + Work-Type Dynamic Model Tiering (`/swarm`)**: Open `/swarm` in a **fresh tab** on a **Single Strong Model (`Neon`)** (never inside Command Center or Orchestrator Mode). At Wave 1 startup, the Coordinator runs `swarm{action: "models"}` once strictly within the **`{Neon, Hydrogen}`** allowlist — explicitly excluding `Carbon`, `Sonnet`, and `Opus` (and with zero hardcoded versioned vendor slugs; all 8 `agents/*.md` manifests stay strictly at `model: inherit` via `FrontmatterValidator.validate_agent()`):
  - **Fast / Executor (`Hydrogen`)**: Standard vertical leaf `@author` slices via `swarm{action: "add"}` (falling back safely to omitting `model` (`inherit`) whenever `Hydrogen` is unavailable in `swarm{action: "models"}`).
  - **Strong / Reasoning (`Neon` / `inherit`)**: Swarm Coordinator (`Neon`), High-Risk / Foundation-First `@author` slices (schema/migrations, Domain A/B attack surfaces, complex concurrency/state seams), and Lazy `@verifier` (never spawned on Turn 1).
  - **In-Place Escalation (`swarm{action: "model"}`)**: Escalate struggling `Hydrogen` `@author` workers in-place (`Hydrogen` -> `Neon`) on non-trivial cycle-1 failures without `swarm{action: "kill"}`, governed by `swarm-dag-playbook.md`.
- **Single Strong Model (Reasoning & Review Phases)**: Recommended for pure reasoning/review phases — `/grill-with-docs`, `/to-spec`, `/to-tickets`, `/code-review`, and `/security-audit`.

---

## 7. Multi-Phase `/swarm` Fit Matrix

| Classification | Applicable Phases & Workloads | Rationale |
| :--- | :--- | :--- |
| **High-Value `/swarm` Fits** | Parallel multi-ticket implementation waves (`>= 2` orthogonal tickets up to `<= 8`-ticket advisory soft cap); large cross-domain review + security + fix sweeps; 3-variant UI `/prototype` exploration; parallel `/diagnosing-bugs` hypothesis falsification; large-repo `/improve-codebase-architecture` module deepening. | Work partitions cleanly across independent branches/worktrees (`workspace: "share"`) or orthogonal targets with high parallel speedup. |
| **Avoid `/swarm` (Prefer Single-Session)** | Sequential conversational/reasoning phases (`/grill-with-docs`, `/to-spec`, `/to-tickets`), single-ticket `/implement` (frontier size `1`), scoped 1–3 file `/lite`, and `/pr` final reconciliation. | High conversational coupling or small scope makes multi-agent board coordination counterproductive. |

---

## Routing Quick-Reference Matrix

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
| Scoped 1–3 file quick fix / local refactor | `main-flow` | Run `/lite` (5-phase fast-track single session) |
| Ready to build multi-ticket spec in parallel | `engineering` | Run Native `/swarm` (`workspace: "share"`, `>= 2` orthogonal tickets) |
| Long `> 8`-ticket sequential sidebar-tab DAG or unattended standalone terminal run | `engineering` | Run `/implement-spawn` (**maintenance-only fallback**, bugfixes only; `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto`) |
| Choosing Antigravity model mode or evaluating `/swarm` fit | `getting-started` | Consult Sections 6 & 7 above (`Antigravity Model Mode Guidance` & `Multi-Phase /swarm Fit Matrix`) |
| Code written, need strict 2-axis quality audit | `main-flow` | Run `/code-review` |
| Feature ready to ship, need visual PR body | `reference-skills` | Run `/pr` |
| Periodic audit of living specs vs live code | `engineering` | Run `/spec-drift` (on-demand or `/schedule`) |
| Repeat workflow friction, want automated checks or hooks | `engineering` | Run `/retro` |
| Facing high uncertainty / greenfield fog | `shaping` | Run `/wayfinder` |
| Need quick throwaway proof (logic HTML / 3 UI variants) | `shaping` | Run `/prototype` |
| Need deep fact-finding on external docs or APIs | `shaping` | Run `/research` |
| Incoming GitHub issues / external PRs need triage | `engineering` | Run `/triage` |
| Dealing with hard bug, flaky test, or regression | `engineering` | Run `/diagnosing-bugs` |
| Need human secret setup, OAuth, or cloud cutover | `engineering` | Run `/wizard` |
| Want to refactor shallow modules into deep modules | `engineering` | Run `/improve-codebase-architecture` |
| Need wide AST symbol refactoring or caller migration | `engineering` | Run `/codemod` |
| Need type-safe relational test fixtures or mock state | `engineering` | Run `/scenario` |
| Public attack surface modified, need semantic security audit | `engineering` | Run `/security-audit` |
| Need guidance on deep module design & seams | `reference-skills` | Consult `/codebase-design` |
| Need to clarify domain terms & record ADRs | `reference-skills` | Run `/domain-modeling` |
| Need pure TDD red-green-refactor loop | `reference-skills` | Run `/tdd` |
| Need stateless grilling outside of a repository | `reference-skills` | Run `/grilling` |
| Authoring new skills, AGENTS.md, or agent prompts | `productivity-skills` | Consult `/writing-for-agents` |
