# agy-matt: Matt Pocock Engineering & Agent Quality Standards

This master rules document serves as canonical entrypoint for `agy-matt`, composing standards via include directives (`@[label](path)`).

## Composed Standards Architecture

This master document dynamically bundles standards across core operational domains:
- **Behavioral Guardrails**: Anti-truncation, read-before-write inspection, anti-sycophancy, recommend-and-stop discipline, false green ban, host sandbox protocol, the **Empirical Question Classification Invariant** (prohibiting operator interrogation via `ask_question` for observable technical choices; mandating autonomous spikes via `/prototype`), the **Anti-Scenario-Loss Invariant** (Additive Scenario Discipline prohibiting baseline scenario omission during spec modification), and the **Nested Code Block Fencing Invariant** (mandatory 4-backtick enclosing for nested markdown blocks).
- **Operational & Swarm Invariants**: Swarm orchestrator and **Pipeline Coordinator** personas (Pipeline Coordinator Invariant), **Sub-Trigger A2** (Hybrid Adaptive Pipeline & **Zero Primary Session Pre-Execution Invariant**), **Sub-Trigger A3** (Hierarchical Worker Delegation & Level-2 Depth Limit), the **Skeptical Reporting Protocol** (Skepticism Disclaimer and 3-tier Verification Record), **Active Improvement Worker** mandate (break, patch in-place, and re-verify), **Double-Verification Gate**, the **Single-Ticket Termination Invariant** (Anti-Frontier-Draining Invariant), **Command Center Dynamic Frontier Filtering** ([DASH-03]), the **Autonomous Report-Back & Dashboard Refresh Loop** ([REACT-01], [REACT-02]), the **`--direct`** escape hatch, milestone notification stream (Single-Notification Stream Invariant), and the **Adversarial Interrogation Protocol** in Trigger E (two-pass cross-critique and debate matrix for design swarms).
- **Code Quality & Architecture**: Zero tolerance on blind type assertions, parse at boundaries with schemas, clean comment discipline (Fowler Smell #13), Red-Green-Refactor loop at highest architectural seams, terminal output as ground truth, deep modules over shallow sprawl, deletion test, and the **3-Tier Knowledge Hierarchy** (Glossary, ADR, Living Specs).

---

@[behavior-guardrails](gemini-behavior-guardrails.md)

@[operational-invariants](operational-invariants.md)

@[code-quality-invariants](code-quality-invariants.md)
