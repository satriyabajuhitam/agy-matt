---
name: to-spec
description: >-
  Synthesize the current conversation and architectural decisions into an exhaustive,
  publishable technical specification. Validates testing seams, generates extensive user
  stories, and publishes to the configured issue tracker with the ready-for-agent label.
  Use when synthesizing conversation requirements into an exhaustive, publishable technical specification.
---

# To-Spec: Technical Specification Synthesizer (Antigravity Edition)

Condense the current conversation, architectural decisions, and codebase context into an unambiguous technical specification ready for multi-session execution.

> **Operational Invariant: No Interview, Just Synthesis**
> When `/to-spec` is invoked, the questioning phase is finished. Do not initiate new rounds of interviewing. Synthesize decisions already established in the conversation, `GLOSSARY.md`, `docs/adr/`, and codebase structure.

---

## When to Reach for `/to-spec`

| Context State | Correct Action |
| :--- | :--- |
| Decisions are still unresolved | Run `/grill-with-docs` first |
| Decided, but implementation fits a single session | Skip `/to-spec`, proceed directly to `/implement` |
| **Decided, and implementation spans multiple sessions** | **Run `/to-spec`, then proceed to `/to-tickets`** |
| A `/wayfinder` decision map has cleared | Run `/to-spec #<map_issue>` |

---

## Execution Runbook

### Step 1: Pre-Flight Context Verification
1. Verify that issue tracker conventions exist in `docs/agents/issue-tracker.md`. If missing, advise running `/setup-matt-pocock-skills`.
2. Inspect existing domain vocabulary (`GLOSSARY.md`) and relevant ADRs (`docs/adr/`). Strictly use canonical domain terms and respect architectural constraints.

### Step 2: Establish the Testing Seams
Before drafting the full specification, identify the **seams** at which the feature will be verified:
- **Prefer Existing Seams**: Utilize established architectural boundaries rather than creating artificial ones.
- **Highest Seam Possible**: Test external behavior at the highest boundary (e.g., public API, service boundary, end-to-end integration) rather than private internals.
- **Minimal Seams**: The fewer seams across the codebase, the cleaner the architecture—ideally **one primary seam** for the feature.
- *Verify with the user that the proposed seam matches architectural expectations.*

### Step 3: Draft the Specification
Generate the specification following the canonical structure in [Spec Template](./resources/spec-template.md):
- **Problem Statement**: The problem from the end user's perspective.
- **Solution**: The proposed solution from the end user's perspective.
- **User Stories**: An exhaustive, numbered list using strict format:  
  `As an <actor>, I want <feature>, so that <benefit>`.
- **Implementation Decisions**:
  - Modules built or modified, and their public interfaces.
  - Architectural contracts, schema changes, and API payloads.
  - **CRITICAL RULE**: Do NOT include raw file paths or brittle code snippets (they rot quickly).  
    *Exception*: Inlined schema/type/state-machine fragments that originated from a `/prototype` spike are permitted if they define core architecture.
- **Testing Decisions**: What constitutes a valid test, modules covered, and references to prior test art in the repo.
- **Out of Scope**: Explicitly documented non-goals.

### Step 4: Publish to the Issue Tracker
Retrieve the configured issue tracker from `docs/agents/issue-tracker.md`:

1. **GitHub Issues**:
   - Create the issue using the `gh` CLI:
     ```bash
     gh issue create --title "Spec: <Feature Name>" --body-file <spec-file> --label "ready-for-agent"
     ```
2. **Local Markdown Tracker (`.scratch/`)**:
   - Ensure `.scratch/<feature-slug>/` exists.
   - Save the specification to `.scratch/<feature-slug>/spec.md`.
   - Set metadata header: `Status: ready-for-agent`.

3. **Hand-Off**:
   - Direct the user to the immediate next step in the Main Flow: **`/to-tickets`** (deconstructing the spec into tracer-bullet tickets).
