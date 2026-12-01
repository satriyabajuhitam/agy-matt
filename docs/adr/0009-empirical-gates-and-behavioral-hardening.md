# ADR 0009: Empirical Decision Gates, Anti-Slop Discipline & Adversarial Interrogation

## Status
Accepted

## Context
Following a comparative architectural study of `cursor/plugins/pstack` (created by Lauren Tan / @poteto), five structural behavioral vulnerabilities common to LLM coding agents were evaluated within the `agy-matt` ecosystem:

1. **Premature User Interrogation on Observable Technical Facts**:
   When faced with architectural forks or API design choices, agents frequently invoke `ask_question` to query the human, even when the choice can be determined empirically through rapid prototyping, test execution, or runtime benchmarking.
2. **Looping Bug Fixes on Invalid Shared Premises**:
   During bug diagnosis, agents frequently attempt consecutive patches that fail on the same regression test because all attempts share an underlying, unexamined false premise.
3. **Syntax-Repeating AI Comment Slop (Fowler Smell #13)**:
   Generative models persistently inject redundant "What-comments" (e.g., `// return user`, `// iterate over items`) that clutter pull request diffs, distract human reviewers, and dilute token context windows, while failing to document non-obvious "Why-comments".
4. **Accretion of New Abstractions Over Unpruned Dead Code**:
   When implementing large feature specs or refactoring modules, agents naturally pile new layers and wrappers on top of obsolete legacy structures without first deleting dead code.
5. **Unchallenged Architectural Biases in Design Swarms**:
   While the "Design It Twice" pattern (`design-explorer`) produces competing variants, proposals were historically presented directly to the user without adversarial cross-examination where competing models actively critique rival trade-offs.

## Decision
We establish five high-leverage behavioral heuristics and empirical gates packaged cohesively into Track 10:

1. **Empirical Question Classification Invariant**:
   - Codified in `rules/gemini-behavior-guardrails.md` and `rules/AGENTS.md`.
   - Prohibits invoking `ask_question` for any technical, behavioral, performance, or styling question whose answer can be observed empirically by executing code.
   - Mandates running an autonomous spike via `/prototype` (`playbooks/prototype.md`), benchmarking, or reading source files.
   - Restricts `ask_question` strictly to genuine product, branding, or business preference forks that no empirical experiment can settle.

2. **Attack the Premise Circuit Breaker**:
   - Codified in `skills/diagnosing-bugs/SKILL.md` and `agents/bug-diagnoser.md`.
   - Enforces an automated circuit breaker: if two consecutive fix attempts fail against the same deterministic regression test command (`exit code != 0`), the agent is strictly prohibited from writing a third patch.
   - Mandates writing down the explicit `<shared_premise>` behind both failed attempts and executing a targeted `<falsification_test>` probe to validate or falsify that premise before resuming diagnosis.

3. **Clean Comment Discipline (Fowler Smell #13)**:
   - Codified in `rules/typescript-standards.md`, `skills/code-review/resources/fowler-smells.md`, and enforced by `agents/code-reviewer.md` (Axis A).
   - Classifies syntax-repeating comments ("What-comments", e.g. `// return user`) as review-blocking code smells.
   - Requires comments to be restricted strictly to non-obvious justifications ("Why-comments": architectural invariants, external protocol/RFC requirements, or upstream bug workarounds).

4. **Subtract-Before-Add Step in Task Graph Slicing**:
   - Codified in `skills/to-tickets/SKILL.md` and `skills/implement/SKILL.md`.
   - Mandates that any refactor or module replacement task graph must designate Ticket 01 with a `[PRUNE]` or `[SUBTRACT]` prefix, removing obsolete wrappers, unreferenced exports, and dead imports before layering new abstractions.
   - Verification gate for Ticket 01: `tsc --noEmit` and existing test suite remain clean on the leaner base.

5. **Adversarial Interrogation Protocol**:
   - Codified in `skills/codebase-design/SKILL.md` and `rules/subagent-orchestration.md` (Trigger E).
   - Enforces a two-pass cross-examination phase between competing `design-explorer` subagents (e.g. Minimalist vs Extensible):
     - *Pass 1*: Parallel generation of independent architectural variants.
     - *Pass 2*: Adversarial cross-critique where each subagent analyzes the rival proposal and highlights 2–3 edge-case vulnerabilities, cognitive load overheads, or abstraction leakages.
   - The compiled debate matrix is synthesized and presented to the operator via `ask_question`.

## Consequences
- **Elimination of User Fatigue**: The user is shielded from trivial technical queries that the agent can answer empirically.
- **Immediate Breakage of Debugging Loops**: Non-productive bug patching loops are terminated at attempt #2, forcing root-cause falsification.
- **Surgically Clean Diffs**: AI comment clutter is eradicated from pull requests, keeping reviewer attention focused on executable logic.
- **Architectural Lean Base**: Codebases resist bloat during migrations through mandatory dead-code removal prior to feature construction.
- **High-Rigor Architecture Proposals**: User decision-making is elevated through pre-interrogated, stress-tested design trade-offs.
