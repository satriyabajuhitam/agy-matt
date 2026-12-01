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

> **Operational Invariant: The Inception Airgap & Recommend-and-Stop**
> This skill operates strictly in the Inception & Shaping phase. The agent's file modification authority is strictly whitelisted to `GLOSSARY.md` and `docs/adr/NNNN-*.md`.
> Under NO circumstances may the agent edit, create, or delete application source files, execution scripts, test suites, or configuration files (`scripts/*`, `tests/*`, `.gitignore`, `PROJECT_STATE.md`).

---

## The Orchestration Loop

This skill acts as the unified conductor between two specialized engines:

```mermaid
sequenceDiagram
    participant User as User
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
    Agent->>User: Done. Recommends downstream skill (/to-spec or /to-tickets) and STOPS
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
- **Frontier Question Invariant**:
  - Frontier questions must strictly evaluate requirements, domain models, and architectural trade-offs.
  - Frontier questions must NEVER ask for permission to implement, modify, or update code in the current turn.
- **Facts vs Decisions & Assumption Lifecycle Tagging**:
  - Never ask the user for codebase details you can discover yourself.
  - Dispatch a background `research` or `prototype` subagent to inspect the workspace asynchronously while continuing unblocked discussion.
  - Tag unverified external contracts with `[⚠️ UNVERIFIED]` during interview rounds; resolve empirically via background `research` / `prototype` subagents or explicitly downgrade to `[⏳ ACK]` paired with a scheduled empirical test before closing the frontier.

### Step 3: Enforce Domain Modeling & Contradiction Auditing Inline
Continuously apply the rules in [Domain Modeling Skill](../domain-modeling/SKILL.md):
- **Contradiction Auditing**: Before mutating `GLOSSARY.md` or `docs/adr/` (or closing a frontier decision), audit incoming requirements against settled ADRs and prior decisions. On contradiction, **halt `GLOSSARY.md` and `docs/adr/` file mutations immediately** and surface an explicit conflict-resolution question to the user until resolved explicitly.
- **Challenge Language**: Stop ambiguous or conflicting terms immediately.
- **Update GLOSSARY.md Immediately**: As soon as a domain concept is settled (and contradiction-free), edit `GLOSSARY.md` inline. Never defer glossary updates to the end of the session.
- **Evaluate ADR Gates**: When a decision is finalized, test against the **3 Gates**:
  1. *Hard to reverse*
  2. *Surprising without context*
  3. *Real trade-off*
  If all 3 pass (and no unresolved contradiction exists), write the ADR under `docs/adr/NNNN-slug.md` immediately.

### Step 4: Completion & Handoff (Recommend and Stop)
1. The interview concludes when the frontier is empty AND the user explicitly affirms consensus.
2. Present a concise architectural summary of settled decisions.
3. Direct the next phase by presenting the exact downstream invocation according to the **Phase Boundary Specification Routing** protocol ([ROUT-01]):
   - **Brownfield Domains with Active Living Specifications (`docs/specs/<domain>/spec.md`) ([ROUT-01])**:
     - The agent strictly mandates recommending **`/to-spec --delta <domain>`**.
     - **Prohibition of Direct Implementation Shortcuts**: The agent is **strictly prohibited** from recommending jumping directly to `/implement` or `/to-tickets` without delta specification reconciliation. Settled domain decisions touching an existing living specification MUST produce an additive delta specification first.
   - **Greenfield Domains (New Capabilities with No Prior Living Spec)**:
     - For multi-ticket initiatives $\rightarrow$ Recommend running **`/to-spec`** (greenfield specification) followed by **`/to-tickets`**.
     - For standalone single-ticket tasks without an existing domain spec $\rightarrow$ Recommend creating an issue ticket or invoking **`/implement <ticket-ref>`** (driven by **`/tdd`**).
4. **MANDATORY STOP**: You MUST output the recommended command and **IMMEDIATELY CONCLUDE YOUR TURN**. Do NOT invoke tool calls, do NOT modify code, and do NOT launch implementation. Await explicit operator invocation.

