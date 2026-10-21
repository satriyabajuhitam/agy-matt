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
> When `/to-spec` is invoked, the questioning phase is finished. Do not initiate new rounds of interviewing. Synthesize decisions already established in the conversation, `GLOSSARY.md`, `docs/adr/`, existing living specifications (`docs/specs/<domain>/spec.md`), and codebase structure.

---

## When to Reach for `/to-spec`

| Context State | Correct Action |
| :--- | :--- |
| Decisions are still unresolved | Run `/grill-with-docs` first |
| Decided, but implementation fits a single session | Skip `/to-spec`, proceed directly to `/implement` |
| **Decided, and implementation spans multiple sessions** | **Run `/to-spec`, then proceed to `/to-tickets`** |
| A `/wayfinder` decision map has cleared | Run `/to-spec #<map_issue>` |

---

## The 3-Tier Knowledge Context & Dual-Mode Detection

Every specification synthesized by `/to-spec` operates within the project's **3-Tier Knowledge Hierarchy**:
1. **Tier 1 (`GLOSSARY.md`)**: Domain terms and ubiquitous language.
2. **Tier 2 (`docs/adr/`)**: High-impact architectural decisions, trade-offs, and invariants.
3. **Tier 3 (`docs/specs/<domain>/spec.md`)**: Living system specifications defining permanent observable behavioral contracts.

### Dual-Mode Execution Gate
Before drafting the specification, `/to-spec` inspects the repository to automatically select the execution mode:

| Detected State | Execution Mode | Output Artifact | Canonical Template |
| :--- | :--- | :--- | :--- |
| `docs/specs/<domain>/spec.md` does **NOT** exist | **Greenfield Mode** | Baseline Living System Specification | [Living System Spec Template](./resources/living-spec-template.md) |
| `docs/specs/<domain>/spec.md` **exists** | **Brownfield Delta Mode** | Delta Specification (`--delta`) | [Delta Spec Template](./resources/delta-spec-template.md) |

- **Greenfield Mode**: Establishes a brand-new domain's behavioral baseline. Generates a comprehensive Living System Specification with Given/When/Then scenarios covering all requirements.
- **Brownfield Delta Mode**: Automatically activated when modifying an existing domain. Mandates explicit `## ADDED Requirements`, `## MODIFIED Requirements`, and `## REMOVED Requirements` sections. Enforces the **Additive Scenario Invariant**: never rewrite or omit unaffected baseline scenarios; changes are strictly isolated to the delta.

---

## Execution Runbook

### Step 1: Pre-Flight Context Verification & Dual-Mode Detection
1. Verify that issue tracker conventions exist in [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md). If missing, advise running `/setup-matt-pocock-skills`.
2. Inspect existing domain vocabulary (`GLOSSARY.md`) and relevant ADRs (`docs/adr/`). Strictly use canonical domain terms and respect architectural constraints.
3. **Execute Dual-Mode Detection**:
   - Check if `docs/specs/<domain>/spec.md` exists for the target domain.
   - If missing $\to$ Proceed in **Greenfield Mode** using [Living System Spec Template](./resources/living-spec-template.md).
   - If present $\to$ Proceed in **Brownfield Delta Mode** using [Delta Spec Template](./resources/delta-spec-template.md).

### Step 2: Establish the Testing Seams
Before drafting the specification, identify the **seams** at which the feature will be verified:
- **Prefer Existing Seams**: Utilize established architectural boundaries rather than creating artificial ones.
- **Highest Seam Possible**: Test external behavior at the highest boundary (e.g., public API, service boundary, end-to-end integration) rather than private internals.
- **Minimal Seams**: The fewer seams across the codebase, the cleaner the architecture—ideally **one primary seam** for the feature.
- *Verify with the user that the proposed seam matches architectural expectations.*

### Step 3: Draft the Specification

#### Mode A: Greenfield Mode (New Domain Baseline)
Follow [Living System Spec Template](./resources/living-spec-template.md) or legacy [Spec Template](./resources/spec-template.md):
- `# Spec: {Domain or System Name}`
- Metadata headers: `Domain: {domain-slug}`, `Status: ready-for-agent`.
- `## Context & Motivation`: Problem statement, business drivers, and domain scope.
- `## Requirements`: Modular requirements (`### Requirement: {Name}`) containing:
  - Exact behavioral guarantee (`The {module} MUST ...`).
  - One or more BDD scenarios (`#### Scenario: [{TAG-ID}] {Scenario Name}`).
  - Step-by-step BDD steps: `- GIVEN ...`, `- WHEN ...`, `- THEN ...`.
- User stories and testing decisions establishing public seams and prior test art.

#### Mode B: Brownfield Delta Mode (Existing Domain Modification)
Follow [Delta Spec Template](./resources/delta-spec-template.md):
- `# Spec Delta: {Feature Title}`
- Metadata headers: `Target Domain: {domain-slug}`, `Target Spec: docs/specs/{domain-slug}/spec.md`, `Status: ready-for-agent`.
- `## Context & Motivation`: Rationale for changing the living specification.
- Delta sections (at least one is required):
  - `## ADDED Requirements`: New requirements introduced by this feature, each with complete Given/When/Then scenarios.
  - `## MODIFIED Requirements`: Requirements whose guarantees or scenarios are changing. Under **Additive Scenario Merging**, unmentioned baseline scenarios are automatically preserved.
  - `## REMOVED Requirements`: Requirements deprecated or removed by this feature. Provides deprecation rationale and triggers downstream Ticket 01 `[PRUNE]`.
- **Prohibition on Omission**: Never silently delete existing scenarios. Deletions must occur explicitly via `## REMOVED Requirements`.

### Step 4: Validate Specification Grammar
Validate the specification mechanically using the zero-dependency spec engine before publishing:

```bash
./scripts/verify-spec.sh --validate <path_to_spec> --strict
```

The validator confirms:
1. Valid title and metadata headers (`Domain` or `Target Domain`).
2. Correct section headings (`ADDED`, `MODIFIED`, `REMOVED`, or `Requirements`).
3. Strict scenario grammar (valid scenario tag `[TAG-ID]`, ordered `GIVEN`, `WHEN`, and `THEN` steps).
4. No empty descriptions or missing scenarios.

### Step 5: Publish to the Issue Tracker
Retrieve the configured issue tracker from [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md):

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
   - Direct the user to the immediate next step in the Main Flow: **`/to-tickets`** (deconstructing the spec or delta spec into tracer-bullet tickets, routing `## REMOVED Requirements` to Ticket 01 `[PRUNE]`).
