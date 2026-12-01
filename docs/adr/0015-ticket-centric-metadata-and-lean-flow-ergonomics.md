# ADR 0015: Ticket-Centric Metadata & Lean Flow Ergonomics

## Status
Accepted

## Context
In ADR 0007, we established the "Zero-Click Push Invariant" to eliminate ticket handoff friction by having `/to-tickets` output ready-to-run starter prompts across multiple sessions. While this improved handoff predictability, real-world development highlighted significant metadata sediment and quadruple redundancy:
1. **Multi-Layer Prompt Duplication**: The identical multi-line prompt block (`/implement ... Context: ... Seam: ... Verification: ... Guardrails: ...`) was simultaneously duplicated in:
   - The ticket file itself (`## Ready-to-Run Starter Prompt`).
   - The Antigravity Task Graph artifact (`task-graph.md`).
   - The conversational Chat response.
   - The developer's input clipboard (forcing the human operator to manually copy-paste 5 lines of technical metadata).
2. **Underutilization of Tickets as Contracts**: Tickets stored acceptance criteria and titles, but relegated crucial execution metadata (`Context`, `Seam`, `Verification`, `Guardrails`) to an embedded prompt block designed to invoke the ticket itself, rather than treating them as first-class domain attributes of the ticket.
3. **Artifact Purpose Pollution**: Task graph artifacts became bloated catalogs of raw prompt code blocks, obscuring their primary purpose as visual roadmap dashboards (interactive Mermaid DAGs and status progress tracking).
4. **Operator Ergonomic Friction**: Requiring the operator to act as a copy-paste courier for file paths, line anchors, and test commands that already exist on disk created unnecessary cognitive and operational friction.

## Decision
We supersede the verbose multi-layer prompt distribution model from ADR 0007 with a **Ticket-Centric Metadata & Lean Flow Architecture**:

1. **Ticket-Centric Metadata (SSOT in Ticket Files)**:
   - Every ticket file (`.scratch/<feature>/issues/<NN>-<slug>.md` or `docs/tickets/`) promotes technical execution contracts into first-class Markdown key-values directly below the ticket header:
     ```markdown
     # 01: Prune Legacy Monolithic Instructions

     **Status:** ready-for-agent
     **Blocked by:** None (Frontier)
     **Context:** .scratch/<feature>/spec.md#L18-L38
     **Seam:** skills/implement/SKILL.md and rules/subagent-orchestration.md
     **Verification:** ./scripts/verify-plugin-integrity.sh
     **Guardrails:** Follow Subtract-Before-Add discipline, no new abstractions yet.

     ## Acceptance Criteria
     - [ ] ...
     ```
   - The redundant `## Ready-to-Run Starter Prompt` section is **completely excised** from ticket templates and generated ticket files. A ticket does not contain prompt instructions to call itself.

2. **Strict Separation of Concerns: Visual Artifact vs. Chat Handoff**:
   - **Visual Task Dashboard Artifact**: Dedicated exclusively to visual progress tracking. Contains only the interactive Mermaid DAG and a Markdown progress table (Ticket, Title, Blockers, Status). All raw prompt code blocks are eliminated from the artifact.
   - **Command Center Chat Stream**: Delivers conversational context, frontier progress updates, and a minimal **one-line execution command** for the active frontier ticket (e.g., `/implement 01` or `/implement .scratch/<feature>/issues/01-<slug>.md`).

3. **Intelligent Ingestion in `/implement`**:
   - The `/implement` skill is enhanced to support minimal invocations:
     - Shorthand syntax: `/implement <NN>` (resolves the matching ticket in the active feature directory).
     - Explicit path syntax: `/implement <ticket-path>`.
   - The primary agent autonomously reads the ticket file, parses `Context`, `Seam`, `Verification`, and `Guardrails`, inspects the referenced spec lines, and synthesizes internal subagent briefs without requiring the human operator to pass metadata manually.

## Consequences
- **Zero Token & Prompt Redundancy**: Eliminates repetitive multi-line prompt blocks across tickets, artifacts, and chat history.
- **Maximum Ergonomics for Operators**: Operators trigger ticket execution with a clean 1-line command (`/implement 01`) instead of multi-line copy-pasting.
- **Robust Single Source of Truth**: All behavioral, architectural, and verification requirements for a ticket reside in one place—the ticket markdown file.
- **Clean Artifact Panels**: The Task Graph artifact serves as an uncluttered visual dashboard in the IDE side-pane.
