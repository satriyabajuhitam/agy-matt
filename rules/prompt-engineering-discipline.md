# Prompt Engineering Discipline & Context Architecture

These standards govern prompt authoring across the `agy-matt` ecosystem, including developer handoff starter prompts, inter-agent briefs, and subagent task delegations. They ensure high-signal attention steering, eliminate prompt bloat, and prevent boundary confusion.

---

## 1. Semantic XML Tagging & Boundary Separation

- **The Failure Mode**: Foundation models suffer from attention bleeding when executable instructions, contextual background, and reference code are interleaved in unstructured markdown. Downstream agents confuse examples for rules and treat context files as instructions.
- **The Hard Rule**:
  - Partition prompt components using explicit semantic XML tags:
    - `<objective>` / `<role_and_objective>`: Single-responsibility mission and deliverables.
    - `<context>` / `<context_pointers>`: File references with exact line anchors (`#Lxx-Lyy`), branch names, and environmental state.
    - `<constraints>` / `<strict_guardrails>`: Non-negotiable invariants (zero `any`, no internal mocking, anti-truncation).
    - `<instruction>` / `<architectural_seam>`: Step-by-step actions and target public API seam.
    - `<verification>` / `<verification_gate>`: Deterministic terminal commands proving correctness (`tsc --noEmit && npm test`).
    - `<completion_protocol>`: Exact reporting schema via `send_message`, git commit format, and exit payloads.
  - **Zero Raw Context Dumping**: NEVER dump full file contents or large specs into prompt tags. Point subagents to files via `<context_pointers>` and let them inspect their slice via `view_file`.

---

## 2. Positive Behavioral Steering & Avoiding The Negation Trap

- **The Failure Mode**: Steering an agent primarily through negative prohibitions ("Do NOT do X", "Never do Y") activates the forbidden tokens directly in attention heads ("the pink elephant problem"), paradoxically increasing the probability of error.
- **The Hard Rule**:
  - **Prompt the Positive**: State the target behavior and preferred pattern directly (*"Use `unknown` with runtime narrowing and type guards"*).
  - **The Paired Guardrail Invariant**: If a negative constraint is strictly necessary for safety or anti-patterns, **always pair it immediately with the concrete positive alternative**:
    - ❌ *"Do not use blind type assertions."*
    - ✅ *"NEVER use blind type assertions (`as TargetType`); validate data at runtime boundaries using Zod schemas or narrow unions with discriminant properties."*
  - Direct the agent's attention forward to the target destination, not backward to the hazard.

---

## 3. Context-Load Budgeting & Eliminating No-Ops

- **The Failure Mode**: Inflating prompt size with generic platitudes, redundant file listings, or self-evident boilerplate thins attention heads across bloated tokens, degrading the model's ability to follow critical edge-case rules.
- **The Hard Rule**:
  - **High-Signal Context Pointers**: Express pointers as `path/to/file.ts#L10-L40 (Target interface or seam definition)`.
  - **The No-Op Test**: Audit every prompt sentence: *"Does this sentence alter agent behavior compared to its default pretraining?"* If the agent already does it by default, delete the sentence.
  - **Front-Load Leading Words**: Anchor critical concepts with compact, high-leverage terms (*tight*, *red-capable*, *tracer bullet*, *seam*, *load-bearing*) to recruit rich pretrained priors at minimal token cost.
  - **Single Source of Truth**: Point to existing project files (`GLOSSARY.md`, `rules/`, `package.json`) rather than copy-pasting their contents into prompt text.

---

## 4. Chain-of-Thought (CoT) Elicitation & Deliberate Sequencing

- **The Failure Mode**: Premature action bias. When given a complex ticket, models impulsively jump to modifying files before confirming seams, understanding edge cases, or establishing verification baselines.
- **The Hard Rule**:
  - Enforce explicit reasoning order in execution prompts:
    1. **Seam Confirmation**: Identify and state the public boundary before editing code.
    2. **Falsifiable Prediction / Red Signal**: Run a failing test demonstrating the gap or bug before modifying production code.
    3. **Minimal Implementation**: Write only enough code to pass the test.
    4. **Compiler Verification**: Run `tsc --noEmit` and the focused test suite.
  - For diagnostic or architectural tasks, mandate structured thinking steps prior to tool execution.
  - Forbid declarations of completion without empirical terminal output showing zero exit codes.

---

## 5. Session Architecture: Command Center vs. Worker Hygiene

- **Command Center Session (`/to-tickets`, `/implement-spawn`)**:
  - Holds authoritative inception context, architectural rationale, and complete task graph state.
  - **Clean Visual Task Dashboards [DASH-01]**: Synthesizes clean visual task graph artifacts containing only the interactive Mermaid dependency DAG (`graph TD`) and Markdown status progress table. Strictly prohibits raw starter prompt code blocks in artifacts.
  - **Single-Line Chat Stream Recommendations [DASH-02] [LEAN-CMD-01]**: Delivers minimal, copy-pasteable 1-line execution commands in chat using explicit paths for implementation (e.g., `/implement .scratch/<feature-slug>/issues/01-<slug>.md`, with `/implement 01` shorthand fallback) and standardized 1-line commands in 4-backtick bash blocks for evaluation and delivery phases (`/code-review --fix`, `/security-audit --fix`, `/pr`). Strictly bars printing multi-line prompt blocks, narrative conversational templates, Context/Seam boilerplate, verification summary transcript echoes, or structured schema dumps (`SECURITY_AUDIT_RESULT`, `PR_RESULT`) into chat streams.
- **Worker Session (`/implement`)**:
  - Ephemeral, single-ticket focus.
  - Ingests first-class execution metadata directly from ticket files autonomously without operator prompting.
  - Concludes cleanly with verified test and compiler output, git commit, and report-back instructions to the Command Center.
  - **Strict Ban on Downstream Drift**: Worker sessions must NEVER generate downstream prompts or review handoffs; all follow-on prompts originate from the Command Center holding global context.
  - **Multi-Turn Worker Termination Hygiene ([EDGE-BIFUR-01])**: Even when a worker session spans multiple conversational or diagnostic turns, upon successful verification and slice commit, the agent must never synthesize retroactive or predictive summaries of subsequent tickets, and must conclude strictly with the 2-line status confirmation and Command Center return instruction.
