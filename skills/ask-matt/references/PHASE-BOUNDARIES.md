# Phase Boundaries & Context Hygiene Guide

A **phase** is a cohesive block of work inside a development session: grilling, implementation, or QA. A phase boundary occurs when a milestone is completed.

> **Golden Rule**: Never make context boundary decisions mid-phase. Mid-phase, either continue or spawn subagents. Make boundary decisions exclusively at the transition between phases.

---

## The 5 Phase Boundary Options

| Option | Operation | Primary Use Case |
| :--- | :--- | :--- |
| **Continue** | Stay in current session | When the next phase requires verbatim context as a primary source. |
| **`/clear`** | Reset context window | When previous exploration is fully disposable. |
| **`/handoff`** | Generate portable markdown | When transferring work across different directories, machines, or people. |
| **Subagent** | Delegate to background agent | When a task is tightly scoped and executable completely AFK. |
| **`/compact`** | Compress transcript into summary | The fallback option when staying in the thread is necessary but window is crowded. |

---

## Ordered Decision Tree

Evaluate these five questions in strict top-to-bottom sequence at every phase boundary. The first **yes** wins:

```mermaid
flowchart TD
    Q1{"1. Can you continue in this session?<br/>(Needs primary source verbatim & <150k tokens)"}
    Q1 -- Yes --> A1["CONTINUE<br/>(Zero loss, zero cost)"]
    Q1 -- No --> Q2{"2. Is the context irrelevant to what comes next?"}
    
    Q2 -- Yes --> A2["/clear<br/>(Cheapest reset, disposable context)"]
    Q2 -- No --> Q3{"3. Do you need to hand off?<br/>(New directory, harness, or colleague)"}
    
    Q3 -- Yes --> A3["/handoff<br/>(Portable structured markdown)"]
    Q3 -- No --> Q4{"4. Can the task be done AFK?<br/>(Self-contained automated execution)"}
    
    Q4 -- Yes --> A4["SUBAGENT<br/>(Spawn background subagent, keep session clean)"]
    Q4 -- No --> A5["/compact<br/>(Lossy summary, use instruction prompt)"]
```

### 1. Can you continue in this session?
- **Condition**: The next phase requires previous discussion as a **primary source** (e.g., Spec Synthesis $\to$ Ticket Deconstruction: `/to-spec` $\to$ `/to-tickets`), AND token usage is safely within the model's **smart zone** (~150k tokens).
- **Outcome**: **Continue**. It costs zero time and loses zero fidelity.

### 2. Is the context irrelevant to what comes next?
- **Condition**: All prior exploration, prototypes, or tickets are settled, and the next task starts from a clean slate.
- **Outcome**: **`/clear`**. Resets context completely. Note: Clearing a relevant context is a one-way mistake—only clear when prior context is truly disposable.

### 3. Do you need to hand off?
- **Condition**: Specifically when switching harnesses, moving to a new directory/workspace, or handing off to another engineer.
- **Outcome**: **`/handoff`**. Generates a self-contained markdown handoff artifact.

### 4. Can the task be done AFK?
- **Condition**: The task is well-bounded and requires zero steering (e.g., test suite execution, automated code review, deep background research).
- **Outcome**: **Subagent** (`invoke_subagent`). Launches a isolated agent (`share` or `branch` workspace) and keeps the parent session focused.

### 5. Otherwise, `/compact`
- **Condition**: Context is relevant, you remain in the same workspace, but tokens are nearing limits.
- **Outcome**: **`/compact`**. Provide a clear instruction with the compaction prompt (e.g., `/compact prioritize the authentication architecture decisions`) to ensure critical details are not flattened.

---

## Primary vs Secondary Sources

Every move other than **Continue** transitions your context from a **primary source** to a **secondary source**:

| Source Type | Information Density | Noise Ratio | Remaining Token Capacity |
| :--- | :--- | :--- | :--- |
| **Primary (Continue)** | 100% Unfiltered | Higher | Lower |
| **Secondary (`/compact`, `/handoff`)** | Summarized / Lossy | Minimal | High |

Always rule out **Continue** first before paying the lossiness penalty of summarization.

---

## Specialized Engineering Phase Transitions

When engineering workflows require wide mechanical refactoring or complex domain fixtures, adhere strictly to the **Recommend and Stop** boundary invariant:

| Trigger / Context Need | Recommended Skill | Operational Boundary Behavior |
| :--- | :--- | :--- |
| **Architecture or feature planning interview settled with domain decisions** | **[`/grill-with-docs`](../../grill-with-docs/SKILL.md)** / **[`/grilling`](../../grilling/SKILL.md)** | **Recommend and Stop**. Present settled domain models and ADRs. For domains with active living specifications (`docs/specs/<domain>/spec.md`), strictly recommend **`/to-spec --delta <domain>`** (prohibiting direct shortcuts to `/implement` or `/to-tickets` without reconciliation); for greenfield domains, recommend `/to-spec` followed by `/to-tickets`. Strictly prohibited from generating code or scripts in the same turn. |
| **Wide AST symbol refactoring or caller migration across dozens of files** | **[`/codemod`](../../codemod/SKILL.md)** | **Recommend and Stop**. Present the recommended AST transformer approach and stop. Do not manually edit dozens of files in the current conversation thread. |
| **Type-safe relational test fixtures, seed data, or mock state models** | **[`/scenario`](../../scenario/SKILL.md)** | **Recommend and Stop**. Present the recommended factory / scenario setup (`--memory` or `--db`) and stop. Do not hand-craft repetitive, brittle object literals inline. |
| **Modifying existing domain capabilities with a Delta Specification before PR** | **[`/to-spec --delta`](../../to-spec/SKILL.md)** / **[`/pr`](../../pr/SKILL.md)** | **Recommend and Stop**. Reconcile delta specifications into living specifications via `.agents/plugins/agy-matt/scripts/agy-matt spec --reconcile .scratch/<slug>/spec.md`, verify additive scenario preservation, and stage updated living specs before `/pr`. Strictly prohibited from unverified manual spec block replacements. |
| **Public attack surface or auth/server actions modified before PR** | **[`/security-audit`](../../security-audit/SKILL.md)** | **Recommend and Stop** (or Trigger H dispatch). Execute semantic security audit before opening PR. Block on Critical/High findings with remediation diffs; advise on Medium/Low. |
