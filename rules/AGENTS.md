# agy-matt: Matt Pocock Engineering & Agent Quality Standards

Canonical entrypoint for `agy-matt`, composing standards via modular include directives.

## Composed Standards Architecture

Bundles standards across core operational domains:
- **Behavioral Guardrails**: Anti-truncation, read-before-write, anti-sycophancy, **Session-Scoped Recommend-and-Stop Bifurcation** ([BIFUR-01], [BIFUR-02], [EDGE-BIFUR-02] Main Flow ends at `/pr`), false green ban, **Session-Scoped Sandbox Fallback** ([SANDBOX-01]), **Empirical Question Classification Invariant**, **Anti-Scenario-Loss Invariant**, **Nested Code Block Fencing Invariant**, **Session-Scoped Termination Invariant**, and **Strict PR Airgap Invariants** ([AIRGAP-01], [AIRGAP-02], [AIRGAP-03]).
- **Operational & Swarm Invariants**: Swarm orchestrator & **Pipeline Coordinator** personas, **Sub-Trigger A2** (**Zero Primary Session Pre-Execution Invariant**), **Sub-Trigger A3**, **Sub-Trigger A4** (**Two-Stage Ephemeral Spec Swarm**, `--direct escape hatch`, [SWARM-01], [SWARM-02]), **Sub-Trigger C** (**Three-Stage Ephemeral Bug Isolator Swarm**), **Skeptical Reporting Protocol**, **Active Improvement Worker mandate** ([IMPR-01], [IMPR-02]), **Ephemeral Worker Context** ([EPHM-01], [EPHM-02]), **Three-Tag Handoff Contract** ([TAG-01], [TAG-02]), **Fail-Safe Escalation Degradation** ([ESC-01]), **Bounded Verification Output Invariant** ([BND-01], [BND-02]), **Double-Verification Gate**, **Single-Ticket Termination Invariant**, **Autonomous Report-Back & Dashboard Refresh Loop** ([BAN-01], [SUMM-01], [SUMM-02]), Single-Notification Stream Invariant, and **Adversarial Interrogation Protocol in Trigger E**.
- **Code Quality & Architecture**: Zero tolerance on blind type assertions, parse at boundaries with schemas, clean comments (Fowler Smell #13), Red-Green-Refactor, deep modules, deletion test, **Pre-Review Static Typing Gate** ([TYPE-01]), **Multiline Status Anchor Invariant** ([ANCHOR-RULE-01]), and **3-tier knowledge hierarchy**.
- **Polyglot Standards**: Strict typing and schemas across Python (mypy --strict, Pydantic v2), Go (consumer interfaces, %w), and Rust (ownership discipline, ? error propagation).

---

@[behavior-guardrails](gemini-behavior-guardrails.md)

@[operational-invariants](operational-invariants.md)

@[code-quality-invariants](code-quality-invariants.md)

@[polyglot-standards](polyglot-standards.md)
