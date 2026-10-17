# ADR 0007: Agent Prompting Discipline & Swarm UX Ergonomics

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

1. **Ready-to-Run Starter Prompts (The Zero-Click Push Invariant)**:
   - **Zero-Click Invariant**: At each major lifecycle junction, the primary agent automatically writes ready-to-run starter prompts into the conversation and markdown artifacts without asking for opt-in confirmation round-trips, eliminating unnecessary conversational friction.
   - **Junction 1 & 2 (Ticket Execution)**: Both local ticket templates (`.scratch/<feature>/issues/<NN>-<slug>.md`) and GitHub issue templates include a standardized `## Ready-to-Run Starter Prompt` section containing a fenced code block (`/implement <ticket-path>`). Unblocked frontier tickets print these blocks in chat and DAG artifacts for instant copy-paste into fresh sessions.
   - **Junction 3 (Post-Implementation Review)**: When the final ticket of a spec is completed (in `/implement` or `/implement-spec`), the agent automatically outputs a dedicated, fenced starter prompt for `/code-review <base-ref> --spec <spec-path>` with dual-axis instructions for an unpolluted review session.
   - **Junction 4 (Pre-PR Delivery)**: Upon receiving `PASS` / `CONFORMANT` review verdicts, the reviewer automatically outputs a fenced starter prompt for `/pr` and `/security-audit --staged` to expedite branch shipping.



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
