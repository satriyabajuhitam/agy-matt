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

## Facts vs. Decisions: The Golden Boundary

- **Facts are the agent's responsibility**:
  - Never ask the user for information you can look up yourself (codebase layout, dependency versions, API contracts, file contents).
  - When a question requires environmental or codebase facts, dispatch a **background subagent** (e.g., using `invoke_subagent` with the `research` agent) to retrieve them.
  - Do not block the entire interview on fact retrieval: unblocked frontier questions proceed immediately, while dependent branches wait for the subagent's findings.
- **Decisions are the user's responsibility**:
  - Present the trade-offs, propose the recommended path, and await human sign-off.

---

## Completion Criteria

The grilling session is complete when and only when:
1. **The frontier is empty**: Every branch of the design tree has been explored with zero unverified assumptions.
2. **Explicit confirmation**: The user confirms that a shared, unambiguous understanding has been reached.

Do not proceed to implementation or specification drafting until this shared understanding is affirmed.
