# ADR 0007: Agent Prompting Discipline & Swarm UX Ergonomics

## Status
Accepted

## Context
When developers use `agy-matt` to build complex software, two major ergonomic friction points and one capability gap emerge across multi-session workflows and subagent swarms:
1. **Multi-Session Ticket Handoff Friction**:
   In Matt Pocock's methodology, developers preserve clean context windows by executing tickets in fresh sessions (`/implement <ticket-path>`). However, when `/to-tickets` outputs a task graph, developers are forced to manually draft the initial prompt, re-typing file pointers, seam contracts, and TDD constraints. This adds mental friction and invites inconsistent instruction quality across sessions.
2. **Subagent Context Blindness vs. Prompt Bloat**:
   Under `rules/subagent-orchestration.md`, the "Sparse Communication" invariant strictly bans dumping raw markdown specs into subagent prompts. However, without a standardized brief format, primary agents frequently over-prune instructions—providing only a ticket file path without explicit architectural seams, exact line anchors, testing commands, or completion contracts. This causes subagents to hallucinate file searches, test wrong boundaries, or report incomplete results.
3. **Absence of Codified Prompt Engineering Discipline**:
   While `skills/writing-for-agents/` covers authoring documentation for agents, the primary agent itself lacked an explicit, operational rulebook governing its prompt-crafting architecture (semantic XML tagging, chain-of-thought elicitation, positive steering, and anti-truncation rigor) when constructing prompts for humans and autonomous subagents.

## Decision
We establish an integrated prompt engineering and UX ergonomics framework consisting of three core pillars:

1. **Command Center & Report-Back Prompt Architecture (The Zero-Click Push Invariant)**:
   - **Command Center as Single Source of Inception Context**: The primary conversation session originating from `/grill-with-docs`, `/to-spec`, and `/to-tickets` holds the complete, unpolluted domain context, architectural rationale, and task graph state. It serves as the authoritative Command Center.
   - **Upfront Full-Graph Ticket Prompts**: When `/to-tickets` concludes in the Command Center, the agent automatically outputs ready-to-run starter prompts for **ALL tickets (01 through N)** in both the conversation response and the DAG task graph artifact, without requiring opt-in confirmation round-trips.
   - **Worker Session Hygiene (`/implement`)**: Ephemeral worker sessions created for single tickets focus exclusively on test-driven implementation, compiler verification (`tsc --noEmit`), and git commits. Worker sessions do NOT generate downstream ticket prompts or review prompts, avoiding context drift and token exhaustion. Upon completion, the worker simply outputs a completion summary instructing the developer to report back to the Command Center session.
   - **The Report-Back Loop**: Developers return to the Command Center session to report ticket progress (e.g. *"tickets 01 and 02 completed"*). The Command Center evaluates the updated DAG state, confirms unblocked frontier tickets, and when all tickets are completed, automatically outputs the dedicated, fenced starter prompt for `/code-review <base-ref> --spec <spec-path>` in a fresh session, followed by `/pr` and `/security-audit --staged` once review passes.




2. **Standardized "Structured Subagent Brief" Contract**:
   - We codify a strict 6-field operational prompt schema in `rules/subagent-orchestration.md` and `skills/implement-spec/`:
     1. `Role & Objective`: Clear, single-responsibility operational goal.
     2. `Exact Context Pointers`: Exact file paths with line range anchors (`#Lxx-Lyy`) and git branch.
     3. `Architectural Seam`: The specific public interface/seam where behavior must be verified.
     4. `Verification Command`: The deterministic pass/fail command string (e.g. `npm test -- ... && tsc --noEmit`).
     5. `Strict Guardrails`: Non-negotiable invariants (zero `any`, no internal mocking, preserve settled architecture).
     6. `Completion Protocol`: Exact reporting contract via `send_message` with commit SHA, diff stats, and verification status.
   - Primary agents MUST populate this structured brief whenever invoking subagents via `invoke_subagent`.

3. **Codified Prompt Engineering Discipline (`rules/prompt-engineering-discipline.md`)**:
   - We author a dedicated rule file `rules/prompt-engineering-discipline.md` and include it dynamically via Antigravity `@[prompt-engineering-discipline](rules/prompt-engineering-discipline.md)` under `rules/AGENTS.md`.
   - The rule establishes:
     - Semantic XML delimitations (`<objective>`, `<context>`, `<constraints>`, `<instruction>`, `<verification>`).
     - High-signal context pointer discipline (file + line anchor + semantic role).
     - Chain-of-thought elicitation and reasoning order.
     - Positive behavioral steering (avoiding the negation trap).
     - Context-load budgeting and no-op pruning.

## Consequences
- **Frictionless Ticket Execution**: Developers transition seamlessly between `/to-tickets` and `/implement` across fresh sessions with one-click copy-paste starter prompts.
- **High-Signal Subagent Execution**: Subagents receive 100% of the necessary operational context and verification contracts upfront without bloated context dumps, virtually eliminating file hallucination and boundary confusion.
- **Deterministic Multi-Agent Coordination**: Orchestrator-to-worker communication adheres to a predictable, mechanically verifiable contract.
- **Plugin Integrity Guaranteed**: All new assets, templates, and rules are validated by `./scripts/verify-plugin-integrity.sh` with zero external dependencies.
