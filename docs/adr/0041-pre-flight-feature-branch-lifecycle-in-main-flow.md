# ADR 0041: Pre-Flight Feature Branch Lifecycle & Inception Protocol in Main Flow

## Status
Accepted

## Context
In the Matt Pocock engineering methodology and the `agy-matt` autonomous operating system, feature development traverses an 8-phase lifecycle:
1. Shaping & Architecture Interview (`/grill-with-docs`)
2. Specification Synthesis (`/to-spec`)
3. Tracer-Bullet Ticket Deconstruction (`/to-tickets`)
4. Autonomous TDD Implementation (`/implement` / `/implement-spec`)
5. Two-Axis Code Review (`/code-review`)
6. Semantic Defense-in-Depth Security Audit (`/security-audit`)
7. Evidence-Driven Pull Request (`/pr`)
8. Retrospective & Environment Tuning (`/retro`)

However, an empirical audit of the main flow revealed three structural discrepancies regarding Git branch lifecycle management:

1. **Deferred "Lazy Branching" & Base Branch Pollution**:
   The creation of a dedicated Git branch was historically deferred to Phase 4 (Implementation). Phases 1 through 3 were treated as "artifact-only" planning phases operating inside `.scratch/<feature-slug>/`. As a result, agents routinely executed `/to-spec` and `/to-tickets` directly while checked out on `main`. When living system specifications (`docs/specs/<domain>/spec.md`) or domain fixtures were created or updated during specification synthesis, these changes directly polluted the base development branch (`main`) before any code or tests were implemented.

2. **Passive Chat Advice vs Deterministic Pre-Flight Gate in `/to-tickets`**:
   In [`skills/to-tickets/SKILL.md`](../../skills/to-tickets/SKILL.md), branch verification was relegated to Step 5 (Handoff to Implementation) as conversational prose (`[DISK-01]`). Because this was positioned at the very end of ticket deconstruction alongside handoff prompt generation, LLM agents consistently skipped executing the terminal command `git checkout -b`, outputting text-only `/implement` recommendations while leaving the workspace checked out on `main`.

3. **Divergent Branch Naming Conventions**:
   A nomenclature split existed between single-ticket execution (`feat/<feature-slug>` in `skills/implement/`) and multi-ticket autonomous pipelines (`feat/spec-<feature-slug>` in `skills/implement-spec/` and `docs/adr/0026-autonomous-cross-conversation-main-flow-engine.md`). This naming divergence complicated git tracking, automated CI checks, and branch diffing during `/code-review` and `/pr`.

---

## Decision

We formally establish the **Pre-Flight Feature Branch Lifecycle & Inception Protocol** across the `agy-matt` Main Flow:

```mermaid
flowchart TD
    subgraph Phase1["Phase 1: /grill-with-docs (Shaping)"]
        GRILL["Architecture Grilling & Domain Modeling<br/>Updates GLOSSARY.md & docs/adr/<br/>Active on main"]
    end

    subgraph Phase2["Phase 2: /to-spec (Feature Inception)"]
        GRILL -->|Recommend /to-spec| PRE_GATE["Step 1: Pre-Flight Feature Branch Gate<br/>1. Check working tree: git status --porcelain<br/>2. Assert base alignment (main/master)<br/>3. Execute: git checkout -b feat/<slug>"]
        PRE_GATE -->|Dirty or Wrong Base| HALT["🛑 Strict Rejection Halt Gate<br/>Prevent nested branching & pollution"]
        PRE_GATE -->|Clean Alignment| SPEC_SWARM["Two-Stage Ephemeral Spec Swarm<br/>Drafter & Auditor run on feat/<slug><br/>Living / Delta Spec (.scratch/<slug>/spec.md)"]
    end

    subgraph Phase3["Phase 3: /to-tickets (DAG Deconstruction)"]
        SPEC_SWARM -->|Recommend /to-tickets| TICKETS_ASSERT["Step 1: Pre-Flight Branch Assertion Gate<br/>Assert git branch == feat/<slug>"]
        TICKETS_ASSERT --> DECONSTRUCT["CLI Task Graph Scaffolding<br/>issues/*.md & task-graph.md<br/>Rendered on feat/<slug>"]
    end

    subgraph Phase4Plus["Phases 4-7: Implementation through PR"]
        DECONSTRUCT --> IMPLEMENT["/implement & /implement-spec<br/>Executes TDD commits directly on feat/<slug> HEAD"]
        IMPLEMENT --> REVIEW["/code-review & /security-audit<br/>Audits diff against base (main...feat/<slug>)"]
        REVIEW --> PR["/pr<br/>Opens PR from feat/<slug> into main"]
    end
```

### 1. Feature Branch Inception at Phase 2 (`/to-spec`)
- The inception point of a feature branch is formally anchored at **Phase 2: `/to-spec` (Step 1 Pre-Flight Gate)**.
- Tepat saat `<feature-slug>` ditentukan dan divalidasi, agent wajib mengeksekusi pembuatan dan perpindahan branch secara deterministik:
  ```bash
  CURRENT_BRANCH=$(git branch --show-current)
  TARGET_BRANCH="feat/<feature-slug>"

  if [ "$CURRENT_BRANCH" != "$TARGET_BRANCH" ]; then
    git checkout -b "$TARGET_BRANCH"
  fi
  ```
- All subsequent specification activities—including Stage 1 Spec Drafter Worker, Stage 2 Adversarial Spec Auditor, living spec modifications (`docs/specs/<domain>/spec.md`), and spec verification (`./scripts/verify-spec.sh`)—run directly within the dedicated feature branch.

### 2. Strict Working Tree Hygiene & Base Alignment Gate
Before creating or switching branches in `/to-spec`, the agent MUST enforce two mechanical pre-flight integrity assertions:
1. **Working Tree Cleanliness**:
   ```bash
   git status --porcelain
   ```
   If uncommitted changes exist, the agent MUST immediately abort with diagnostic `[ERR-BRANCH-DIRTY]` and instruct the operator to commit or stash changes before proceeding.
2. **Base Branch Alignment**:
   The agent verifies that the starting branch is the repository's authoritative base branch (`main` or `master`) or the intended target branch (`feat/<feature-slug>`). If checked out on an unrelated feature or experimental branch, the agent MUST abort with diagnostic `[ERR-BRANCH-NESTED]` to prevent accidental nested feature branching.

### 3. Universal Branch Naming Standard
We standardize universally on the **`feat/<feature-slug>`** naming convention across all Main Flow skills and subagents:
- **Feature Tracks**: `feat/<feature-slug>` (applied identically to single-ticket `/implement` and multi-ticket `/implement-spec`).
- **Bug Remediation**: `fix/<bug-slug>` (governed by `/diagnosing-bugs`).
- **Architectural Refactoring**: `refactor/<module-slug>` (governed by `/improve-codebase-architecture`).
- The legacy prefix `feat/spec-<feature-slug>` is formally deprecated.

### 4. Downstream Assertion Gates
Downstream skills treat the feature branch as an established precondition rather than a deferred action:
- **Phase 3 (`/to-tickets`)**: Step 1 asserts `git branch --show-current` equals `feat/<feature-slug>`. If not, it halts or checks out the branch before decomposing tickets.
- **Phase 4 (`/implement` & `/implement-spec`)**: Asserts `feat/<feature-slug>` is active before claiming tickets or running TDD micro-swarms.
- **Phase 7 (`/pr`)**: Publishes the PR targeting `main` using the unified `feat/<feature-slug>` branch HEAD.

---

## Consequences

### Positive
- **Zero Base Branch Pollution**: `main` remains pristine; living specs, delta specs, and DAG task graphs are tracked strictly within the feature branch history from inception.
- **Deterministic Ergonomics**: Eliminates passive chat advice in `/to-tickets`; branch creation is an automated, mechanical terminal gate at Step 1 of `/to-spec`.
- **Unified Branch Tracking**: Single, universal branch naming (`feat/<feature-slug>`) streamlines CI/CD pipelines, code review diff generation, and GitHub PR creation.

### Negative & Trade-offs
- **Strict Halt Gate Discipline**: Operators cannot run `/to-spec` with uncommitted workspace changes, requiring clean git discipline before specification synthesis begins.
