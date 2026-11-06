### Trigger D: External Fact-Finding & API Discovery $\to$ Auto-Dispatch `primary-researcher` (Two-Stage Ephemeral Boost Swarm) {#trigger_d}
<a id="trigger_d"></a>
- **Detection & Autonomous Activation ([ORCH-01])**:
  - GIVEN an active session where an architectural, planning, specification, or implementation decision depends on external library behavior, unfamiliar third-party APIs, or conflicting documentation (e.g., during `/grill-with-docs`, `/wayfinder`, or `/to-spec`).
  - WHEN the ambiguous decision point is encountered.
  - THEN the primary agent automatically triggers Trigger D, pauses discussion, formulates a bounded research question, and dispatches the Two-Stage Ephemeral Boost Swarm.
  - Resumes the parent workflow with cited empirical findings upon swarm completion.
- **The Pipeline Coordinator Invariant & Anti-Monolithic Research**:
  - The primary conversation thread acts strictly as the **Pipeline Coordinator**.
  - Monolithic browsing, reading dozens of web pages, or dumping raw documentation directly into the primary session is strictly barred (**Anti-Monolithic Invariant**, `[ERR-SWARM-01]`).
  - Encapsulating research sweeps across ephemeral subagents preserves a lean primary context window (< 15,000 tokens).
- **Two-Stage Ephemeral Boost Swarm Topology & Handoff Lifecycle ([SWARM-01], [SWARM-02])**:
  1. **Stage 1: Ephemeral Thesis Builder Dispatch (`primary-researcher`)**:
     - Dispatched via `invoke_subagent`:
       - **TypeName**: `"primary-researcher"` (or `"self"`)
       - **Role**: `"Primary Fact-Finder"` / `"Thesis Builder"`
       - **Workspace**: `"inherit"`
       - **Model**: `"flash"` (optimized for high-speed read/search sweeps)
       - **Prompt**: Specific factual question with Tier 1/2 primary source constraint.
     - Traces assertions strictly to Tier 1 / Tier 2 primary sources.
     - Persists initial thesis buffer directly on disk at `.scratch/research/<slug>.stage1.md` before reporting completion.
     - **Buffer Pre-Dispatch Validation Gate ([ERR-SWARM-02])**: Before advancing to Stage 2, the coordinator physically validates `.scratch/research/<slug>.stage1.md` exists and is non-empty (`./scripts/verify-research.sh --validate-stage1 .scratch/research/<slug>.stage1.md`).
  2. **Stage 2: Adversarial Fact-Checker Dispatch & Three-Tag Contract ([SWARM-02])**:
     - Dispatched via `invoke_subagent` as a brand-new subagent:
       - **TypeName**: `"primary-researcher"`
       - **Role**: `"Adversarial Fact-Checker"`
       - **Workspace**: `"inherit"`
       - **Pristine Context Window**: Spawns with 0 prior tokens, insulated from Stage 1 conversation bloat (`[EPHM-01]`, `[EPHM-02]`).
       - **Standardized Three-Tag Worker Handoff Contract ([TAG-01], [TAG-02])**: State is passed strictly using three tags (`<original_task>`, `<prior_attempt>`, `<instructions>`), referencing the `.stage1.md` buffer without dumping raw web scrapes or intermediate tool logs.
       - Adversarially probes, cross-examines Stage 1 findings, checks deprecations, breaking changes, and local repository manifests (`package.json`, `pyproject.toml`, `go.mod`), injects `## Invalidation & Antithesis Audit`, and writes final synthesized note to `.scratch/research/<slug>.md`.
- **Tool Confinement & Strict Anti-Nesting Invariant ([ORCH-02], [DEPTH-01])**:
  - Subagents dispatched under Trigger D (`primary-researcher`) are provisioned strictly with read-only and bounded research tools (`view_file`/`read_file`, `read_url_content`, `search_web`, `write_to_file` strictly confined to `.scratch/research/`, and `send_message`).
  - Subagents are strictly deprived of `invoke_subagent`, `define_subagent`, and general write access to production directories.
  - Recursive subagent spawning loops are physically eliminated by tool configuration.
  - **Violation Detection on Recursive Spawning or Unauthorized Tool Access ([ERR-ORCH-01])**: If a research subagent attempts to invoke a subagent or edit production source files outside `.scratch/research/`, the runtime blocks the invocation with a permission violation; the subagent reports the constraint error and completes its task within its authorized read-only boundaries.
- **Execution Timeout Handling & Clean Teardown ([EDGE-ORCH-01])**:
  - If a research subagent exceeds execution timeout or token limit, the coordinator terminates the subagent task cleanly via task management primitives (`manage_task`).
  - The coordinator checks `.scratch/research/` for any partial findings buffer already persisted to disk.
  - Alerts operator of timeout while preserving gathered citations for human inspection.
- **Double-Verification Gate & Bounded Output ([GATE-01], [BND-01])**:
  - Coordinator independently validates `.scratch/research/<slug>.md` via `scripts/verify-research.sh` (exit code 0).
  - Bounds chat summary to $\le 15$ lines with Recommend-and-Stop before resuming parent workflow with cited empirical findings.

---

### Trigger F: Throwaway Spikes & Runnable Proof $\to$ Auto-Dispatch `prototype-builder`
- **Detection**: A question about complex state transitions, algorithm feasibility, or UI layouts requires runnable proof before specification.
- **Mandatory Actions**:
  1. Do NOT build experimental spikes on the main development branch.
  2. Dispatch the dedicated `prototype-builder` subagent:
     - **TypeName**: `"self"` / `prototype-builder`
     - **Workspace**: `"branch"` (Isolated disposable branch)
     - **Prompt**: Instruct the subagent to produce either a Logic Prototype (single-file HTML demo) or UI Prototype (3 structural variants with floating switcher).
  3. Review the empirical findings to ground the upstream `/to-spec` document.
