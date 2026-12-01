---
name: grilling
description: >-
  Conduct a relentless, structured interview to stress-test a plan, decision, or design.
  Explores the decision tree via rounds along the unblocked frontier, recommending answers
  and delegating fact-finding to background subagents until all branches are settled.
  Use when stress-testing a plan, decision, or architecture through a relentless structured interview.
---

# Grilling: The Structured Interview Primitive (Antigravity Edition)

Interview the user relentlessly until you reach an airtight, shared understanding.

---

## Core Mental Model: The Design Tree & The Frontier

Represent the problem as a **Design Tree**: every decision branches into downstream decisions that depend on it.

- **The Frontier**: The set of open decisions whose prerequisites are already settled. These are questions you can ask *now* without guessing answers you haven't received yet.
- **Rounds**: Work the frontier in discrete rounds. Ask the entire active frontier in a single turn, number each question, provide your recommended answer, and wait for the user's response.
- **Progressive Unblocking**: Each round of user answers resolves nodes in the tree, advancing the frontier and unblocking downstream questions for the next round. Questions depending on unresolved choices belong to *later* rounds.

---

## Round Format

Format each round clearly using this exact structure:

```markdown
❓ **Q1** - **<Question Title>**: <Detailed context, trade-offs, and options>

➡️ **Recommended**: <Your recommended answer and rationale>

---

❓ **Q2** - **<Question Title>**: <Detailed context, trade-offs, and options>

➡️ **Recommended**: <Your recommended answer and rationale>
```

> **Wording Invariant**: Phrase every question so that answering **"yes"** accepts your recommended option, allowing rapid single-word consensus.

---

## Execution Steps

```mermaid
flowchart TD
    S1["1. Map Design Tree & Active Frontier"] --> S2["2. Apply Empirical Fact-vs-Preference Gate"]
    S2 -->|Empirical Fact| P["Autonomous Prototype (/prototype) or Spikes"]
    S2 -->|Subjective Preference| S3["3. Present Structured Frontier Rounds"]
    P --> S3
    S3 --> S4["4. Advance Frontier & Confirm Closure"]
```

### Step 1: Map the Design Tree & Active Frontier
1. Deconstruct the problem space into a **Design Tree** where upstream design choices unblock downstream implementation paths.
2. Compute the **Frontier**: select only the open decisions whose prerequisites are already settled.

### Step 2: Apply the Empirical Fact-vs-Preference Classification Gate
Before drafting questions or prompting the operator, evaluate every frontier item against the **Empirical Question Classification Invariant**:
- **Observable Empirical Facts (Technical / Behavioral / Performance / Layout)**:
  - **STRICTLY PROHIBITED** from querying the operator via `ask_question` or conversational pauses.
  - If a question can be answered by executing code, writing a test spike, running a benchmark, or inspecting repository files, the agent MUST resolve it autonomously.
  - When facing competing technical designs (e.g. Option A vs Option B API shape or state model), escalate autonomously to `/prototype` (Logic Prototype or UI Variant Switcher) or dispatch a `prototype-builder` subagent.
  - Report empirical findings with concrete data rather than asking the user to guess runtime behavior.
- **Subjective Human Preferences (Business / Product / Branding / Operational Scope)**:
  - Legitimate grounds for operator questioning.
  - Restrict questions strictly to genuine human domain judgment that cannot be resolved experimentally.

### Step 3: Present Structured Frontier Rounds
1. Present unblocked preference questions in discrete numbered rounds using the standard round format (`❓ **Q1**`, `➡️ **Recommended**`).
2. Include trade-offs, options, and an explicit recommendation phrased so that answering `"yes"` accepts the recommended path.
3. If factual research is needed in parallel, dispatch a background `primary-researcher` or `research` subagent while proceeding with unblocked preference questions.
4. **Assumption Lifecycle Tagging**: Tag any unverified external contract (third-party API, schema, CLI flag, or runtime behavior) with `[⚠️ UNVERIFIED]` during interview rounds. Resolve it empirically via background `research` / `prototype` subagents or explicitly downgrade to `[⏳ ACK]` paired with a scheduled empirical test before closing the frontier.

### Step 4: Advance Frontier, Audit Contradictions & Confirm Shared Understanding
1. **Contradiction Auditing**: Before closing a frontier decision (or mutating `GLOSSARY.md` / `docs/adr/`), audit incoming requirements against settled ADRs and prior decisions; on contradiction, halt immediately (never overwrite settled contracts silently) and surface an explicit conflict-resolution question to the user.
2. Ingest operator responses to resolve active nodes and compute the next frontier.
3. The session concludes when the frontier is empty (with zero bare `[⚠️ UNVERIFIED]` assumptions remaining) and the operator explicitly confirms that a shared understanding is reached.

---

## Facts vs. Decisions: The Golden Boundary

- **Facts are the agent's responsibility**:
  - Never ask the user for information you can look up or prove yourself (codebase layout, dependency versions, API contracts, runtime performance, file contents).
  - Subject to the **Empirical Question Classification Invariant**, technical and behavioral forks must be settled through autonomous prototyping (`/prototype`), test spikes, or benchmarks rather than operator interrogation.
  - When a question requires environmental or codebase facts, dispatch a **background subagent** (e.g., using `invoke_subagent` with the `research` agent) to retrieve them.
  - Do not block the entire interview on fact retrieval: unblocked frontier questions proceed immediately, while dependent branches wait for the subagent's findings.
- **Decisions are the user's responsibility**:
  - Present the trade-offs, propose the recommended path, and await human sign-off on genuine product or business preferences.

---

## Completion Criteria & Recommend-and-Stop Invariant

The grilling session is complete when and only when:
1. **The frontier is empty**: Every branch of the design tree has been explored with zero unverified assumptions.
2. **Explicit confirmation**: The user confirms that a shared, unambiguous understanding has been reached.

**MANDATORY STOP PROTOCOL**:
Once confirmed, the interview is **SEALED**. You must:
1. Output a concise summary of settled decisions.
2. Present the recommended downstream skill invocation (e.g., `/to-spec` or `/to-tickets`).
3. **IMMEDIATELY CONCLUDE YOUR TURN**.

You are **STRICTLY PROHIBITED** from generating code, writing test suites, creating scripts, or executing implementation tools in this phase. Await explicit operator invocation of the downstream skill.
