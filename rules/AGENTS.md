# agy-matt: Matt Pocock Engineering & Agent Quality Standards

Canonical entrypoint for `agy-matt`, composing standards via include directives (`@[label](path)`).

## Composed Standards Architecture

Bundles standards across core operational domains:
- **Behavioral Guardrails**: Anti-truncation, read-before-write, anti-sycophancy, **Session-Scoped Recommend-and-Stop Bifurcation** ([BIFUR-01], [BIFUR-02], [EDGE-BIFUR-01], [EDGE-BIFUR-02]), false green ban, host sandbox protocol, **Empirical Question Classification Invariant**, **Anti-Scenario-Loss Invariant**, **Nested Code Block Fencing Invariant**, **Session-Scoped Termination Invariant**, **Worker Tab Coaxing Rejection**, and **Strict PR Airgap Invariants** ([AIRGAP-01], [AIRGAP-02], [AIRGAP-03]).
- **Operational & Swarm Invariants**: Swarm orchestrator & **Pipeline Coordinator** personas, **Sub-Trigger A2** (**Zero Primary Session Pre-Execution Invariant**), **Sub-Trigger A3**, **Sub-Trigger A4** (Two-Stage Ephemeral Spec Swarm on `feat/<feature-slug>`, `--direct`, circuit breaker ([SWARM-01], [SWARM-02])), **Sub-Trigger C** (Three-Stage Ephemeral Bug Isolator Swarm), **Skeptical Reporting Protocol**, **Active Improvement Worker** mandate ([IMPR-01], [IMPR-02]), **Mandatory Ephemeral Worker Context & Clean Conversation Isolation** ([EPHM-01], [EPHM-02]), **Standardized Three-Tag Worker Handoff Contract** ([TAG-01], [TAG-02]), **Bounded Verification Output Invariant** ([BND-01], [BND-02]), **Fail-Safe Escalation Degradation** ([ESC-01]), **Double-Verification Gate**, **Single-Ticket Termination Invariant**, **Phase 4 Completion Stop Gate** ([STOP-01]), **Command Center Dynamic Frontier Filtering** ([DASH-03]), **Autonomous Report-Back & Dashboard Refresh Loop** ([REACT-01], [REACT-02], [REFRESH-01], [REFRESH-02], [BAN-01], [SUMM-01], [SUMM-02]), **`--direct`** escape hatch, Single-Notification Stream Invariant, **Adversarial Interrogation Protocol** in Trigger E, and **Downstream Phase Routing & Airgap Preservation** ([ROUT-01], [ROUT-02], [AIRGAP-03]).
- **Code Quality & Architecture**: Zero tolerance on blind type assertions, parse at boundaries with schemas, clean comment discipline (Fowler Smell #13), Red-Green-Refactor loop at highest architectural seams, terminal output as ground truth, deep modules over shallow sprawl, deletion test, **Pre-Review Static Typing Gate** ([TYPE-01]), and the **3-Tier Knowledge Hierarchy** (Glossary, ADR, Living Specs).
- **Polyglot Standards**: Strict typing and runtime schema boundaries across Python (mypy --strict, Pydantic v2, no unchecked Any, no bare # type: ignore), Go (minimal consumer interfaces, %w error wrapping, comma-ok assertions, table-driven tests with t.Parallel()), and Rust (ownership/borrow discipline, ban unneeded .clone(), exhaustive Result/Option with ?, ban blind .unwrap() in library code, Serde boundaries).

---

@[behavior-guardrails](gemini-behavior-guardrails.md)

@[operational-invariants](operational-invariants.md)

@[code-quality-invariants](code-quality-invariants.md)

@[polyglot-standards](polyglot-standards.md)
