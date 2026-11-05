### Trigger E: Module Deepening & Alternative Interfaces $\to$ Auto-Dispatch `design-explorer`
- **Detection**: Designing a new architectural module boundary, or executing the "Design It Twice" pattern under `/codebase-design`.
- **Mandatory Actions**:
  1. Do NOT settle on the first obvious interface design.
  2. **Three-Stage Ephemeral Architecture Swarm Pipeline (Two-Pass Adversarial Interrogation Protocol)**:
     - **Stage 1 (Pass 1 (Concurrent Generation) [SWARM-01])**: Dispatch 2 to 3 parallel `design-explorer` subagents (`Workspace: "inherit"`, `Model: "pro"`) with contrasting archetypal briefs:
       - **Variant A**: Minimalist Deep Module (1-2 entry points, maximum leverage, hides all internal machinery).
       - **Variant B**: Extensible Builder / Pipeline (composable pipelines, fluent builders, middleware hooks).
       - **Variant C**: Common-Path Zero-Config (single-function convenience for 90% of callers with sensible defaults).
       - Workers persist complete proposals to `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`.
     - **Stage 2 (Pass 2 (Adversarial Cross-Critique) / Cross-Examination [SWARM-03])**: Cross-dispatch rival proposals to fresh subagents using the standardized **Subagent Critique Brief**:
       ```markdown
       <role_and_objective>
       Adversarially cross-examine rival interface proposal from Designer {Rival_ID}. Articulate concrete technical criticisms across three vulnerability axes:
       1. Edge-Case Failure Modes (Edge-Case Vulnerabilities & Unhandled Failure Modes)
       2. Call-Site Cognitive Friction (Hidden Cognitive Load & Friction at Call Sites)
       3. Leaky Abstractions & Seam Fragility
       Evaluate rival design against the Deletion Test and Two-Adapter Law.
       Persist structured critique markdown file directly to:
       .scratch/architecture/<module-slug>/critiques/critique-[rival-pair].md
       </role_and_objective>

       <context_pointers>
       - Target Module: {Target Module Path or Interface Seam}
       - Rival Archetype: {Minimalist | Extensible | Common-Path}
       - Rival Proposal File: .scratch/architecture/<module-slug>/proposals/variant-[rival].md
       - Target Critique File: .scratch/architecture/<module-slug>/critiques/critique-[rival-pair].md
       </context_pointers>

       <verification_gate>
       Verify criticisms against Total TypeScript standards, the Deletion Test, and Two-Adapter Law.
       Persist critique directly to disk at target critique file.
       </verification_gate>

       <strict_guardrails>
       Zero tolerance on any; disk-only persistence; keep files uncommitted in working tree [PRUNE-01].
       </strict_guardrails>

       <completion_protocol>
       Report structured critique via send_message: list concrete criticisms, 3 vulnerability axes, and 1 counter-defense or potential hybrid synthesis.
       </completion_protocol>
       ```
     - **Stage 3 (Pass 3: Optimal Hybrid Synthesis & Debate Matrix Compilation [SWARM-04])**:
       - Dispatch fresh Stage 3 subagent instance (`Role: "Architecture Synthesis & Migration Assessor"`, `Model: "pro"`, `Workspace: "inherit"`).
       - Compile the proposals and cross-critiques into the unified **Cross-Examination Debate Matrix** contrasting variants across interface surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses into `.scratch/architecture/<module-slug>/debate-matrix.md`:
         | Dimension / Criterion | Variant A (Minimalist) | Variant B (Extensible) | Variant C (Common-Path) |
         | :--- | :--- | :--- | :--- |
         | **Interface Surface Width** | 1-2 functions | Builder / Pipeline | 1 function + opts |
         | **Hidden Complexity** | Maximum | Moderate (configurable) | High (opinionated defaults) |
         | **Adversarial Vulnerabilities** | Rigid for edge cases | Steep cognitive friction | Leaks if defaults fail |
         | **Counter-Defenses** | Plugin callback hook | Factory presets | Foundation for Variant A |
       - Synthesize an opinionated optimal hybrid design capturing the strengths of multiple archetypes (such as a Common-Path convenience entry point layered over a Minimalist deep core engine).
       - Audit caller blast radius ([MOD-01]) and produce automated prescriptive `/codemod` recipe in `.scratch/architecture/<module-slug>/migration-assessment.md` with 3-step auto-rollback safety gate if $\ge 3$ callers affected ([MOD-02]).
       - Render the visual Before/After HTML report (`report.html`) utilizing `templates/report-template.html` and `templates/report-tokens.css` into `.scratch/architecture/<module-slug>/report.html`.
     - **Stage 4 (Double-Verification Gate & Presentation)**:
       - Independently verify all workspace artifacts on disk via `scripts/internal/verify_architecture_workspace.py --verify-gate`.
       - Present synthesized decision to operator via `ask_question` with a lean chat summary $\le 15$ lines and Recommend-and-Stop.
     - **Stage 5 (Downstream Phase Routing & Recommend-and-Stop [ROUT-01], [ROUT-02], [ERR-ROUT-01], [EDGE-ROUT-01], [ERR-ROUT-02], [AIRGAP-03])**:
       - **Phase Boundary Routing ([ROUT-01])**: Formulate downstream handoff recommendation:
         - Brownfield living spec domain modification: Recommend `/to-spec --delta <domain>` with starter prompt.
         - Greenfield new capability / domain: Recommend `/to-spec` followed by `/to-tickets` with starter prompt.
         - Standalone ticket / bug refactor: Recommend `/implement <ticket-path>` with starter prompt.
       - **Unclassified Domain & Glossary Fallback ([EDGE-ROUT-01])**: Recommend greenfield `/to-spec` with prompt to define domain slug, querying `GLOSSARY.md` for matching domain vocabulary.
       - **Gate Pre-Condition Enforcement ([ERR-ROUT-02])**: Intercept premature downstream phase transition attempts prior to 4-tier gate clearance with exit code 1, enumerating failed tiers.
       - **Recommend-and-Stop & Airgap Preservation ([ROUT-02], [ERR-ROUT-01], [AIRGAP-03])**: Upon gate clearance and lean summary emission, the coordinator terminates execution immediately without making code edits, modifying production source files, or executing tickets. Strictly prohibited from autonomously crossing into `/to-spec`, `/to-tickets`, or `/implement` in the same turn without an explicit operator command ([AIRGAP-03]).
