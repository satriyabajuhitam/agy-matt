# agy-matt: Matt Pocock Engineering & Agent Quality Standards

This master rules document serves as the canonical entrypoint for the `agy-matt` Antigravity plugin. Conforming to the Google Antigravity Customization Specification, it dynamically composes modular, context-specific engineering standards via native Antigravity Markdown include directives (`@[label](path)`).

## Composed Standards Architecture

This master document dynamically bundles the authoritative standards across six core operational domains:
- **Behavioral Guardrails**: Anti-truncation, read-before-write inspection, anti-sycophancy, recommend-and-stop discipline, false green ban, host sandbox protocol, the **Empirical Question Classification Invariant** (prohibiting operator interrogation via `ask_question` for observable technical choices; mandating autonomous spikes via `/prototype`), and the **Anti-Scenario-Loss Invariant** (Additive Scenario Discipline prohibiting baseline scenario omission during spec modification).
- **TypeScript Rigor**: Zero tolerance on `any`, native inference over clutter, parse at boundaries with schemas, strict ban on blind type assertions, and clean comment discipline.
- **TDD & Verification**: Red-Green-Refactor loop, highest architectural seams, ban on mocking internals, and terminal output as ground truth.
- **Architectural Principles**: Deep modules over shallow sprawl, deletion test, 3-tier knowledge hierarchy (Glossary, ADR, Living Specs), domain glossary integrity, and never reopen settled plans.
- **Subagent Orchestration**: Swarm orchestrator and Pipeline Coordinator personas, 8 automatic delegation triggers (Triggers A-H with Sub-Trigger A1 Multi-Ticket Worktree Swarms and Sub-Trigger A2 Single-Ticket Two-Stage Micro-Swarms), the Pipeline Coordinator Invariant, the Skeptical Reporting Protocol (Skepticism Disclaimer and 3-tier Verification Record), Active Improvement Worker mandate (break, patch in-place, and re-verify), Double-Verification Gate, the `--direct` escape hatch, structured subagent briefs, Git worktree isolation, and the **Adversarial Interrogation Protocol** in Trigger E (two-pass cross-critique and debate matrix for design swarms).
- **Prompt Engineering Discipline**: Semantic XML delimiters, positive steering, context-load budgeting, and chain-of-thought sequencing.

---

@[Gemini & Argon Model Behavior Guardrails](./gemini-behavior-guardrails.md)

@[TypeScript Rigor & Type-Driven Standards](./typescript-standards.md)

@[Test-Driven Development & Empirical Verification](./tdd-and-verification.md)

@[Architectural Principles & Deep Module Standards](./architectural-principles.md)

@[Autonomous Subagent Orchestration & Swarm Triggers](./subagent-orchestration.md)

@[Prompt Engineering Discipline & Context Architecture](./prompt-engineering-discipline.md)
