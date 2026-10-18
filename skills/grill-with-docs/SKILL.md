---
name: grill-with-docs
description: >-
  Orchestrate a stateful grilling interview in a repository to sharpen a plan or design,
  actively updating GLOSSARY.md and creating ADRs as decisions crystallize.
  Combines the grilling interview engine with domain-modeling documentation.
  Use when conducting a stateful grilling interview to sharpen designs while crystallizing ADRs and updating domain docs.
---

# Grill With Docs: Stateful Architecture Interview (Antigravity Edition)

Sharpen a feature plan or technical design through a relentless, structured interview while simultaneously committing domain vocabulary (`GLOSSARY.md`) and architectural decisions (`docs/adr/`) to the repository.

> **Stateful Requirement**: This skill MUST be run inside a repository workspace. Unlike `/grill-me` (which leaves decisions solely in conversational memory), `/grill-with-docs` produces durable repository documentation inline during the interview.

---

## The Orchestration Loop

This skill acts as the unified conductor between two specialized engines:

```mermaid
sequenceDiagram
    participant User as Bang Ben
    participant Agent as Antigravity Agent
    participant Repo as Repository Filesystem

    Agent->>User: Round 1 Frontier Questions (Q1, Q2) + Recommendations
    User->>Agent: Answers & Decisions
    critical Inline Documentation
        Agent->>Repo: Update GLOSSARY.md (if new terms established)
        Agent->>Repo: Create docs/adr/NNNN-slug.md (if passes 3 gates)
    end
    opt Fact-Finding Required
        Agent->>Agent: Spawn background subagent (e.g., research codebase)
    end
    Agent->>User: Round 2 Frontier Questions (unblocked downstream)
    User->>Agent: Confirms Shared Understanding
    Agent->>User: Done. Hands off to /to-spec or /implement
```

---

## Execution Runbook

### Step 1: Pre-Flight Verification
1. Verify that the agent is working in a project repository.
2. Read existing domain documentation if present:
   - Check `GLOSSARY.md` (or `GLOSSARY-MAP.md`).
   - Check `docs/adr/` for existing architectural constraints.
   - *If none exist, proceed silently without prompting to create them.*

### Step 2: Drive the Interview via `grilling`
Follow the principles in [Grilling Skill](../grilling/SKILL.md):
- Map the problem as a **Design Tree**.
- Identify the active **Frontier** (unblocked decisions).
- Present questions in numbered rounds with context and recommended answers (`❓ **Q1**`, `➡️ **Recommended**`).
- Phrase questions so that answering `"yes"` accepts the recommended choice.
- **Facts vs Decisions**:
  - Never ask the user for codebase details you can discover yourself.
  - Dispatch a background `research` subagent to inspect the workspace asynchronously while continuing unblocked discussion.

### Step 3: Enforce Domain Modeling Inline
Continuously apply the rules in [Domain Modeling Skill](../domain-modeling/SKILL.md):
- **Challenge Language**: Stop ambiguous or conflicting terms immediately.
- **Update GLOSSARY.md Immediately**: As soon as a domain concept is settled, edit `GLOSSARY.md` inline. Never defer glossary updates to the end of the session.
- **Evaluate ADR Gates**: When a decision is finalized, test against the **3 Gates**:
  1. *Hard to reverse*
  2. *Surprising without context*
  3. *Real trade-off*
  If all 3 pass, write the ADR under `docs/adr/NNNN-slug.md` immediately.

### Step 4: Completion & Handoff
1. The interview concludes when the frontier is empty and the user explicitly confirms that a shared understanding is reached.
2. Direct the next phase:
   - For multi-session builds $\rightarrow$ Recommend running **`/to-spec`** followed by **`/to-tickets`**.
   - For single-session builds $\rightarrow$ Recommend proceeding straight to **`/implement`** (driven by **`/tdd`**).
