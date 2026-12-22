---
name: to-spec
description: >-
  Synthesize the current conversation and architectural decisions into an exhaustive,
  publishable technical specification. Validates testing seams, generates extensive user
  stories, and publishes to the configured issue tracker with the ready-for-agent label.
  Use when synthesizing conversation requirements into an exhaustive, publishable technical specification.
---

# To-Spec: Technical Specification Synthesizer (Antigravity Edition)

Condense settled conversation decisions, architectural constraints, and codebase context into an unambiguous technical specification ready for multi-session execution.

`/to-spec` transitions the primary session into a **Pipeline Coordinator** (Two-Stage Ephemeral Spec Swarm): dispatching Stage 1 Spec Drafter (`TypeName: "self"`, `Role: "Spec Drafter"`, `Workspace: "inherit"`) to write `.scratch/<feature-slug>/spec.md`, dispatching Stage 2 Adversarial Spec Auditor with a pristine context window (Three-Tag Contract) to stress-test physical seams and inject adversarial scenarios in-place, and enforcing a physical Double-Verification Gate before handoff to `/to-tickets`.

> **Operational Invariant: No Interview, Just Synthesis**
> Questioning is finished. Do not initiate new interview rounds; synthesize established decisions, `GLOSSARY.md`, `docs/adr/`, existing living specs (`docs/specs/<domain>/spec.md`), and codebase structure.

> **Operational Invariant: Pipeline Coordinator Exclusivity**
> Monolithic in-session spec authoring is prohibited (**Anti-Monolithic Invariant**) unless `--direct` is explicitly passed. Keep the primary context lean (`< 15,000` tokens).

---

## When to Reach for `/to-spec`

| Context State | Correct Action |
| :--- | :--- |
| Decisions are still unresolved | Run `/grill-with-docs` first |
| Decided, fits a single session | Skip `/to-spec`, proceed directly to `/implement` |
| **Decided, spans multiple sessions** | **Run `/to-spec`, then proceed to `/to-tickets`** |
| A `/wayfinder` decision map has cleared | Run `/to-spec #<map_issue>` |

---

## The Two-Stage Ephemeral Spec Swarm Topology

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Monolithic Authoring Invariant"] -->|Stage 1: invoke_subagent| Drafter["Stage 1: Spec Drafter (TypeName: 'self')<br/>- Workspace: 'inherit' -> .scratch/<feature-slug>/spec.md"]
    Drafter -->|Draft Spec & Summary| Coord
    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| Auditor["Stage 2: Adversarial Spec Auditor<br/>- Physical Seam Inspection + Quota Injection<br/>- Mechanical Baseline Diff Check (--delta)"]
    Auditor -->|Enriched Spec & Audit Report| Coord
    Coord --> Gate["Double-Verification Gate<br/>- agy-matt spec validate & verify-seams<br/>- Bounded Output (<= 15 lines)"]
    Gate --> Sync["Task Graph Cockpit Sync -> Recommend /to-tickets & Stop"]
```

---

## 3-Tier Knowledge Context & Dual-Mode Detection

Every spec aligns with Tier 1 (`GLOSSARY.md`), Tier 2 (`docs/adr/`), and Tier 3 (`docs/specs/<domain>/spec.md`):

| Detected State | Execution Mode | Output Artifact | Canonical Template |
| :--- | :--- | :--- | :--- |
| `docs/specs/<domain>/spec.md` missing | **Greenfield Mode** | Baseline Living System Spec | [Living System Spec Template](./resources/living-spec-template.md) |
| `docs/specs/<domain>/spec.md` exists | **Brownfield Delta Mode** | Delta Spec (`--delta`) | [Delta Spec Template](./resources/delta-spec-template.md) |

- **Greenfield Mode**: Establishes a new domain behavioral baseline with Given/When/Then scenarios.
- **Brownfield Delta Mode**: Enforces explicit `## ADDED Requirements`, `## MODIFIED Requirements`, and `## REMOVED Requirements` while preserving all unmentioned baseline scenarios (**Additive Scenario Invariant**).

---

## Execution Runbook

### Step 1: Pre-Flight Branch Gate, Context Verification & Mode Routing

1. **Pre-Flight Feature Branch Inception & Integrity Gate ([BRANCH-01], [ERR-BRANCH-DIRTY], [ERR-BRANCH-NESTED], [ERR-BRANCH-SLUG], [ERR-BRANCH-LOCK], [EDGE-BRANCH-EXISTS])**:
   Execute the canonical preflight gate before subagent dispatch or file creation:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt spec --preflight <feature-slug>
   ```
   Mechanically enforces:
   - Lowercase kebab-case slug (`^[a-z0-9]+(-[a-z0-9]+)*$`, `[ERR-BRANCH-SLUG]`).
   - Base branch alignment (`main`, `master`, or `feat/<feature-slug>`, preventing nested feature branches `[ERR-BRANCH-NESTED]`).
   - Working tree cleanliness (`git status --porcelain -uall`), enforcing the **Multi-Context Inception Whitelist**: canonical nested inception docs (`**/GLOSSARY.md`, `**/GLOSSARY-MAP.md`, `**/CONTEXT.md`, `**/docs/adr/*.md`) plus literal and single-segment `<placeholder>` paths/directory templates (containing at least one concrete literal segment and matching only `.md` files) declared in `docs/agents/domain.md`, while excluding `docs/specs/`, `.scratch/`, `.worktrees/`, `.agents/`, `node_modules/`, and `.git/` (`[ERR-BRANCH-DIRTY]`).
   - Lock contention checks (`.git/index.lock`, `HEAD.lock`, ref locks `[ERR-BRANCH-LOCK]`), idempotent `feat/<feature-slug>` checkout (`[EDGE-BRANCH-EXISTS]`), and committing pending inception docs strictly onto `feat/<feature-slug>` (`[BRANCH-01]`).
2. **Context & Mode Detection**:
   - Confirm [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md) exists (advise `/setup-matt-pocock-skills` if missing).
   - Inspect `GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/agents/domain.md`, and `docs/adr/`.
   - Select **Greenfield Mode** ([Living System Spec Template](./resources/living-spec-template.md)) or **Brownfield Delta Mode** ([Delta Spec Template](./resources/delta-spec-template.md)).
3. **Single-Turn `--direct` Escape Hatch ([SWARM-02])**: For trivial single-requirement/docstring updates (`/to-spec --direct` or `--delta <domain> --direct`), draft inline and jump directly to Step 4.

### Step 2: Establish & Verify Testing Seams ([SEAM-01], [SEAM-02], [SEAM-03])
- **Prefer Existing & Highest Seams**: Anchor tests at public APIs, service boundaries, or CLI entrypoints rather than private internals. Keep seams minimal (ideally one primary seam).
- **Parallel Slice Partitioning ([SEAM-03])**: Design distinct file/interface seams across independent user stories (or note serialization constraints) to avoid downstream working tree collisions.
- **Physical Verification Protocol**: Stage 2 Auditor physically inspects source/test files with `read_file` (`[SEAM-01]`), declares public interface contracts for greenfield modules (`[SEAM-02]`), and rejects private helper mocking.

### Step 3: Two-Stage Ephemeral Spec Swarm Execution ([SWARM-01], [SWARM-02], [QUOTA-01], [QUOTA-02], [DIFF-01], [DIFF-02])
1. **Stage 1: Spec Drafter Dispatch**:
   - Dispatch `invoke_subagent` (`TypeName: "self"`, `Role: "Spec Drafter"`, `Model: "inherit"`, `Workspace: "inherit"`) silently with design decisions, domain, glossary/ADRs, template, and `<strict_guardrails>` (`[SANDBOX-01]`, `[EDGE-SANDBOX-01]`), paired with `update_steps` (2–6 word plain imperative titles free of `"Stage 1"`, `"Stage 2"`, or `"Step N:"` prefixes) and `update_focus`, relying exclusively on the native `Started <Role>` card with zero manual progress blockquotes or standalone `"Standing by..."` narration turns.
   - Worker writes `.scratch/<feature-slug>/spec.md` and reports via `send_message`.
2. **Stage 2: Adversarial Spec Auditor Dispatch**:
   - Dispatch a **fresh** `invoke_subagent` (`TypeName: "self"`, `Role: "Adversarial Spec Auditor"`, `Model: "inherit"`, `Workspace: "inherit"`, 0 prior tokens) silently using the Three-Tag Contract (`<original_task>`, `<prior_attempt>` pointing to `.scratch/<feature-slug>/spec.md`, `<instructions>`, `<strict_guardrails>`), paired with `update_steps` and `update_focus` (relying on the native `Started <Role>` card with zero manual progress blockquotes). Detailed checklist in [Spec Swarm & Audit Guide](./references/spec-swarm-and-audit-guide.md).
   - Auditor enforces:
     1. **Paraphrase-First Comprehension Gate**: Before auditing seams or scenarios, Stage 2 (fresh context, zero reliance on prior chat history) MUST emit a 2–5 sentence `## Naive-Reader Paraphrase` covering *What this proposes* and *Current system baseline per spec* derived strictly from `.scratch/<feature-slug>/spec.md`; unparaphrasable requirements MUST be flagged as blockers and clarified in-place.
     2. **Zero-Decision Spec Rule & Codebase Reuse Check (YAGNI)**: Verify all architectural, schema, CLI/API signature, exit code, and error-handling decisions are settled inside `spec.md` (zero unapproved contracts left to `spec-implementer`), and inspect existing repository utilities/helpers to flag duplicate scaffolding before `/to-tickets`.
     3. Physical seam validation (`read_file` & `agy-matt spec verify-seams`).
     4. **Adversarial Scenario Quota ([QUOTA-01], [QUOTA-02])**: Every requirement has `>= 1` `[ERR-xx]` or `[EDGE-xx]` scenario, covering all 3 failure categories (Boundary/Schema, External IO/Network, State Conflicts/Concurrency), injecting missing scenarios in-place.
     5. **Mechanical Baseline Diff Check ([DIFF-01], [DIFF-02])**: For `--delta` specs, runs `.agents/plugins/agy-matt/scripts/agy-matt spec diff-check .scratch/<feature-slug>/spec.md` against `docs/specs/<domain>/spec.md` and restores any silently omitted baseline scenarios in-place with an advisory note.
3. **Failure Circuit Breaker ([SWARM-02])**: On unrecoverable syntax error, timeout, or empty output, halt retries and emit the 4-field lineage alert (`Input`, `Expected`, `Actual`, `Root Cause`).

### Step 4: Double-Verification Gate & Grammar Validation ([GATE-01])
1. **Physical Seam Check ([SEAM-01], [SEAM-02])**: Verify declared existing seam files on disk via `read_file` and run:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt spec verify-seams .scratch/<feature-slug>/spec.md
   ```
2. **Mechanical Strict Grammar & Assumption Lifecycle Gate ([GATE-01])**: Assert exit code 0:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt spec validate .scratch/<feature-slug>/spec.md --strict
   ```
   `--strict` hard-blocks unresolved bare `[⚠️ UNVERIFIED]` assumption tags until empirically verified (tag removed) or explicitly downgraded to `[⏳ ACK]` paired with a scheduled empirical test plan.
3. **Task Graph Cockpit Synchronization ([GATE-01], [DISK-01])**:
   - Never manually synthesize an empty `task-graph.md` on greenfield features (`[ERR-SCAFFOLD-EMPTY]`); `/to-tickets` initializes Stage II and registers Phase 2 completion.
   - If `.scratch/<feature-slug>/task-graph.md` already exists on disk, mark Stage I Phase 2 (`Living / Delta Spec`) as `✅ completed`.

### Step 5: Publish, Bounded Output & Recommend-and-Stop Handoff ([GATE-02])
1. **Persist / Publish** per [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md):
   - **GitHub**: `gh issue create --title "Spec: <Feature Name>" --body-file <spec-file> --label "ready-for-agent"`
   - **Local Markdown**: Save `.scratch/<feature-slug>/spec.md` with metadata `Status: ready-for-agent`.
2. **Bounded Chat Transcript Output ([GATE-02])**: Never dump raw spec prose into chat. Limit summary to `<= 15` lines showing requirements count, happy vs adversarial (`[ERR]`/`[EDGE]`) scenario counts, verified physical seams, cockpit status, and the next command.
3. **Recommend-and-Stop Handoff ([GATE-02])**: Output the exact copy-pasteable command and conclude turn immediately:
   ```bash
   /to-tickets .scratch/<feature-slug>/spec.md
   ```

---

## References
- [Spec Swarm & Audit Guide](./references/spec-swarm-and-audit-guide.md): Stage 2 auditor directives, 3 failure categories, `spec diff-check` restoration, failure lineage format, and Greenfield/Brownfield checklists.
- [Living System Spec Template](./resources/living-spec-template.md): Greenfield baseline specification template.
- [Delta Spec Template](./resources/delta-spec-template.md): Brownfield delta specification template.
