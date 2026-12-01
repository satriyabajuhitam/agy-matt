# ADR 0059: Native-First Platform Alignment, Anti-Bloat Posture, Flexible Skill Catalog, and Structural Validation

## Status
Accepted — Calibrates governance for the holistic repository audit and downstream delta specifications; anchors on [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md) through [ADR 0058](./0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md) and supersedes the rigid 25-skill count lock in [ADR 0050](./0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md).

## Context

Incremental, track-by-track evolution across Tracks 1–65 accumulated significant structural sediment alongside rapid Google Antigravity platform advances:
1. **Rule & Context Bloat**: `rules/` has grown to ~111 KB across 16 files, accumulating micro-invariants and legacy guardrails originally crafted for older models.
2. **Prose-Regex Coupling**: `scripts/internal/verify_integrity.py` has grown beyond 14,000 lines, locking historical markdown phrasing and enforcing a hard-coded 25-skill count (`[DECOM-01]`), making simplification and refactoring fragile.
3. **Platform Evolution Overlap**: Newer Antigravity native primitives (`swarm`, `run_workflow`, `generative_ui`, `conversations`, `mcp-app-development`, updated `hooks.json` and `rules` triggers, and Gemini 4 models) increasingly overlap with custom `agy-matt` scripts, hooks, and skills.
4. **Dual-Layer Runtime & Legacy Shims**: `scripts/agy_matt/` coexists with legacy `scripts/internal/` modules and compatibility shell wrappers despite consumer workspaces now having deterministic GitHub self-update via `agy-matt update` ([ADR 0058](./0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md)).

## Decision

We establish six binding architectural governance principles for auditing and streamlining `agy-matt`:

1. **Recent Foundation as Baseline Anchors (ADR 0054–0058)**:
   - Treat [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md)–[ADR 0058](./0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md) as stable baseline anchors; flag them only when empirical evidence from newer Google Antigravity releases contradicts their assumptions. Focus pruning and harmonization primarily on legacy artifacts from ADR 0001–0053 and cross-file drift.
2. **Polyglot-First & Aggressive Anti-Bloat Posture**:
   - Treat TypeScript, Python, Go, and Rust as equal first-class ecosystems (extending [ADR 0045](./0045-polyglot-quality-standards-and-ast-fixture-automation.md)).
   - Aggressively prune micro-ceremony, redundant rules, and obsolete model guardrails while keeping the five core pillars intact: deep modules, TDD at public seams, empirical verification, clear phase boundaries, and standalone workspace-scoped distribution.
3. **Native-First Platform Alignment**:
   - Benchmark all custom `agy-matt` components against live official Google Antigravity documentation, changelogs, and built-in primitives.
   - Recommend deprecating or simplifying custom wrappers whenever native platform capabilities match or exceed them; retain custom components strictly where they deliver verifiable unique value.
4. **Flexible Skill Catalog**:
   - Relax the hard-coded 25-skill count invariant (`[DECOM-01]`). Skills may be deprecated, merged, or added strictly on demonstrated engineering utility and low cognitive friction rather than 1-to-1 historical parity with the original 25-skill catalog.
5. **Clean-Cut Migration Posture**:
   - Prefer clean-cut retirement of obsolete shell shims, legacy formats, and dual-layer code in coordinated releases delivered through `.agents/plugins/agy-matt/scripts/agy-matt update` rather than carrying indefinite backward-compatibility layers.
6. **Structural & Behavioral Validation Over Prose Policing**:
   - Shift mechanical integrity validation away from brittle markdown prose-regex policing toward structural and behavioral contracts (manifest schemas, internal link integrity, frontmatter validity, static typing, routing evals, and CLI/state behavior tests).

## Considered Options

- **Zero-Base Reopen of All 59 ADRs (Rejected)**: Re-litigates recently stabilized foundations (JSON-first state, Gemini 4 calibration, 3-stage Main Flow, workspace-scoped distribution) without proportional return.
- **Strict 25-Skill Parity & Permanent Backward-Compatibility Shims (Rejected)**: Locks redundant skills in place and forces perpetual dual-layer maintenance despite unified `agy-matt update` control across consumer workspaces.
- **Retaining Prose-Regex Validators in `verify_integrity.py` (Rejected)**: Couples tests to historical markdown phrasing, obstructing rule and runbook simplification and violating the public-seam testing discipline.

## Consequences

### Positive
- Creates an objective, durable North Star shared across all 7 multi-session audit phases (`.scratch/repo-audit/`) and subsequent delta specifications.
- Unblocks major reductions in permanent context footprint (`rules/`), script duplication (`scripts/`), and validator brittleness (`verify_integrity.py`).
- Keeps `agy-matt` aligned with Google Antigravity's native evolution rather than duplicating platform primitives.

### Negative
- Clean-cut removals require consumer workspaces to run `.agents/plugins/agy-matt/scripts/agy-matt update` and stop invoking retired legacy `.sh` entrypoints directly.
- Relaxing prose-regex checks requires disciplined code review and behavioral tests so essential invariants are still enforced at executable seams.
