# Three-Stage Ephemeral Architecture Swarm Pipeline Reference

[← Back to improve-codebase-architecture SKILL.md](../SKILL.md)

Detailed execution protocol, workspace locks, and 4-tier verification gate for the `/improve-codebase-architecture` Design It Twice swarm.

---

## 1. Workspace Lifecycle Safety & Concurrency ([ERR-DISK-01], [ERR-DISK-03])

1. **Clean Stale Cache Eviction ([ERR-DISK-01])**:
   - Before Stage 1 dispatch, `init_architecture_workspace` evicts prior aborted or completed artifacts from `.scratch/architecture/<module-slug>/` (stale proposals, critiques, debate matrices, and reports) so old files never leak into current cross-critiques.
2. **Concurrency Lock & Collision Prevention ([ERR-DISK-03])**:
   - Mutual exclusion is enforced via `.scratch/architecture/<module-slug>/.lock` (PID, timestamp, TTL).
   - `validate_workspace_concurrency` rejects concurrent swarm runs on the same `<module-slug>` with exit code `1`; stale locks (dead PID and expired TTL) are safely reclaimed.

---

## 2. Stage Dispatch Contracts ([SWARM-01]–[SWARM-04], [EPHM-02])

### Stage 1: Ephemeral Multi-Archetype Generation ([SWARM-01])
Dispatch 2–3 `design-explorer` subagents concurrently via `invoke_subagent` (`Workspace: "inherit"`; inherit model tier per `model: inherit` without hardcoded model pins):
- **Variant A (Minimalist Deep Module)**: 1–2 entry points, maximum encapsulation of internal state machines behind a simple seam.
- **Variant B (Extensible Builder / Composable Pipeline)**: Fluent builders, composable stages, or ports & adapters open for extension while keeping cohesive depth.
- **Variant C (Common-Path Zero-Config)**: Single-function convenience entry point with opinionated defaults for 90% of callers layered over a deep engine.

Each worker writes its 5-section proposal independently to `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`.

### Stage 2: Adversarial Cross-Examination ([SWARM-01]–[SWARM-03], [EPHM-02], [TRIZ-01], [EDGE-TRIZ-01])
- Dispatch **fresh** `design-explorer` subagent instances (`Workspace: "inherit"`) with 0 prior tokens.
- **Cross-Stage Reuse Ban ([ERR-SWARM-03], [EPHM-02])**: Reusing Stage 1 conversation IDs via `send_message` is strictly prohibited.
- Audit rival proposals against the Deletion Test, Two-Adapter Law, and three vulnerability axes:
  1. *Edge-Case Failure Modes*: Boundary conditions, concurrency, or state conflicts.
  2. *Call-Site Cognitive Friction*: Boilerplate, awkward parameter shapes, or weak IDE ergonomics.
  3. *Leaky Abstractions & Seam Fragility*: Internal state machines leaking across the seam.
- **Opt-In TRIZ False-Compromise Lens (`--triz`, `[TRIZ-01]`, `[EDGE-TRIZ-01]`)**:
  - **Default Skip**: Runs without `--triz` (and without explicit operator selection during grilling/Stage 2) skip the TRIZ lens completely with zero added ceremony.
  - **Opt-In Execution**: When `--triz` is selected, inspect rival trade-offs against [triz-patterns.md](./triz-patterns.md). Either propose a contradiction-resolving seam with a mandatory **Secondary Operational Liabilities** section, or—when the trade-off is genuinely irreducible and balanced—emit `"No false compromise detected"` verbatim and stop without forcing a speculative pattern.
- Persist critiques to `.scratch/architecture/<module-slug>/critiques/`.

### Stage 3: Synthesis & Polyglot Codemod Assessment ([SWARM-04], [MOD-01], [MOD-02])
Dispatch a fresh `design-explorer` worker (`Role: "Architecture Synthesis & Migration Assessor"`, `Workspace: "inherit"`):
1. **Debate Matrix**: Compile `.scratch/architecture/<module-slug>/debate-matrix.md` contrasting surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses.
2. **Optimal Hybrid Design**: Synthesize the winning hybrid seam in the project's primary language (TypeScript, Python, Go, or Rust).
3. **Caller Blast Radius Scoring ([MOD-01])**: Enumerate call sites and distinct caller files via AST query or symbol search; record in `.scratch/architecture/<module-slug>/migration-assessment.md`.
4. **Prescriptive Codemod Recipe ([MOD-02])**: When `>= 3` caller files are impacted, embed a deterministic AST codemod conforming to [`/codemod`](../../codemod/SKILL.md) (`ts-morph` / TypeScript compiler API for TS, `python-ast-transformer.py` for Python, or ecosystem AST tooling) guarded by the 3-step auto-rollback gate:
   - Clean tree pre-check (`git status --porcelain`).
   - Deterministic AST execution.
   - Automatic rollback (`git checkout -- .`) if static verification fails (`tsc --noEmit`, `python3 -m mypy --strict`, `go vet ./...`, or `cargo check`).
5. **Visual Report Output**: Render the Before/After comparison via native `generative_ui` / interactive HTML Artifact, and optionally write standalone `.scratch/architecture/<module-slug>/report.html` using `templates/report-template.html` and `templates/report-tokens.css` as static HTML structure.

---

## 3. Double-Verification Gate ([GATE-01], [GATE-02], [ERR-GATE-01], [ERR-GATE-02], [EDGE-GATE-01])

Execute `python3 scripts/internal/verify_architecture_workspace.py --verify-gate` (or `.agents/plugins/agy-matt/scripts/internal/verify_architecture_workspace.py --verify-gate`) before presenting findings:

1. **Tier 1 — Physical Workspace Artifacts ([GATE-01], [ERR-GATE-02], [EDGE-GATE-01])**: Verify non-zero existence of `proposals/variant-[a|b|c].md`, `critiques/`, `debate-matrix.md`, `migration-assessment.md`, and complete `report.html` (ending with `</html>` when generated on disk).
2. **Tier 2 — Polyglot Interface Integrity ([GATE-01], [ERR-GATE-01])**: Verify proposed interfaces contain valid syntax, explicit boundary schemas, typed error unions/results, and zero unchecked `any`/`Any` or blind casts across TypeScript (`tsc --noEmit`), Python (`mypy --strict`), Go (`go vet`), or Rust (`cargo check`).
3. **Tier 3 — Ousterhout Depth Ratio & Deletion Test ([GATE-01], [ERR-GATE-01])**: Verify explicit depth-ratio comparison and Deletion Test justification proving complexity concentrates behind the seam with zero cascading breakage.
4. **Tier 4 — Native Artifact / Static HTML Confirmation ([GATE-01], [GATE-02])**: Confirm the report renders inline via native `generative_ui` / HTML Artifact (or valid standalone static HTML on disk) without launching any background HTTP server daemon or port binding.
5. **Gate Clearance & Lean Summary**: On exit code `0`, emit a **Lean Chat Summary (`<= 15` lines)** with clickable `file://` artifact links and downstream routing command, then halt under **Recommend-and-Stop**.
