# ADR 0054: JSON-First Unidirectional State Store and Modular Plugin-Private Runtime

## Status
Accepted — Supersedes in-place Markdown table patching in [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md), [ADR 0040](./0040-deterministic-task-graph-initialization-and-clustered-subgraphs.md), and [ADR 0042](./0042-installer-asset-parity-and-dual-manifest-contract.md) legacy flat-table recovery.

## Context

Empirical end-to-end execution of a 14-ticket production feature (`vault-authoritative-sync`) exposed systemic state corruption and maintainability debt caused by treating `.scratch/<feature-slug>/task-graph.md` as mutable bidirectional state patched by regexes across three massive monolithic scripts (~44.4k LOC in `scripts/internal/`):

1. **Markdown Regex Corruption**:
   - Three separate patchers (`update_task_graph_progress` in `resolve_ticket.py`, `_update_task_graph_phase_status` in `report_phase.py`, and `render_task_dashboard` in `verify_integrity.py`) mutated table rows by regex/column indices and then reverse-parsed `task-graph.md` back into `phaseOverrides` and deliverables.
   - Observed failures: `Title` column overwritten with `🟡 in-progress` during spawn claims; Phase 7 (`Pull Request & Sync`) mangled into 9 columns after `report-phase.sh`; `phaseOverrides` inverted or reset when `--render-dashboard` re-ran; `_scan_resolved_ticket_ids()` misparsing numeric prefixes of Git commit SHAs (`95ac9ed` -> `'95'`, `204a1ac` -> `'204'`) as ticket IDs; naive comma-splitting of `Blocked by:` triggering false `[ERR-DAG-ORPHAN]` warnings whenever a referenced ticket title contained a comma; mixed 7-char and 40-char commit SHAs and missing `Verified Commit` values for resolved tickets.
2. **Workspace Module Shadowing & Monolith Debt**:
   - `scripts/internal/verify_integrity.py` (14,370 LOC) coupled plugin manifest integrity checks with runtime task-graph rendering; `resolve_ticket.py` (9,556 LOC) and `implement_spawn.py` (4,836 LOC) accumulated 61 tracks of legacy compatibility shims (flat-table migrators, dead ConnectRPC remnants).
   - Because `implement_spawn.py` imported `from scripts.internal.resolve_ticket import ...`, consumer workspaces containing their own `scripts/internal/` directory shadowed the plugin's newer modules and silently executed stale code.
   - Skills and handoff briefs hardcoded workspace-root paths (`./scripts/implement-spawn.sh`, `python3 scripts/internal/resolve_ticket.py`) that do not exist in consumer projects where `agy-matt` lives under `.agents/plugins/agy-matt/`.

## Decision

1. **JSON Single Source of Truth (Feature State Store)**:
   - Consolidate all mutable feature orchestration metadata (feature slug, lifecycle phase states, deliverables, fix-loop counters, normalized commit SHAs, active worker claims, and ticket runtime projections) into a single schema-validated JSON store (`.scratch/<feature-slug>/state.json`), alongside individual ticket frontmatter under `.scratch/<feature-slug>/issues/*.md`.
   - Normalize commit SHAs deterministically (canonical storage and consistent short-SHA display) and parse `Blocked by:` strictly as ticket IDs decoupled from human-readable titles so commas in titles can never corrupt DAG edges.
2. **Unidirectional Pure Dashboard Renderer**:
   - Demote `.scratch/<feature-slug>/task-graph.md` to a **100% pure, unidirectional, idempotent rendered projection** generated exclusively from `state.json` and ticket frontmatter.
   - Permanently ban in-place Markdown table regex patching, reverse-parsing of `task-graph.md` back into state, and regex scraping of `task-graph.md` by watchers. Watchers and reconcilers read strictly from structured JSON state/events and ticket frontmatter.
3. **Plugin-Private Modular Runtime (`scripts/agy_matt/`) & Legacy Pruning**:
   - Decompose the Main Flow runtime into cohesive, single-responsibility modules under a plugin-private package namespace (`scripts/agy_matt/`: e.g., `state.py`, `dag.py`, `renderer.py`, `spawner.py`, `phase.py`, `cli.py`), resolving imports strictly relative to `__file__` (plugin root) so consumer workspace directories can never shadow plugin modules.
   - Separate plugin authoring/manifest integrity validation (`verify_integrity.py`) completely from consumer runtime state/rendering logic.
   - Standardize a single canonical plugin-root-aware CLI invocation contract across all skills and briefs, eliminating broken `./scripts/...` assumptions in consumer workspaces.
   - Apply *Subtract-Before-Add*: prune obsolete legacy compatibility layers (in-place Markdown table patchers, pre-clustered flat-table legacy upgraders, dead ConnectRPC paths) and their legacy-only tests rather than preserving 40k+ LOC of historical accretion.

## Considered Options

- **Incremental Patch-in-Place (Rejected)**: Patching the 6 reported regex bugs and reordering `sys.path` inside the existing 44.4k-LOC files would leave bidirectional Markdown mutation intact, guaranteeing future column-shift regressions and keeping maintenance cost prohibitively high.

## Consequences

### Positive
- Eliminates an entire class of Markdown table corruption, column-swap, and regex false-positive bugs structurally.
- Eliminates consumer-workspace Python import shadowing permanently.
- Reduces Main Flow runtime complexity dramatically into deep, readable, testable modules.

### Negative
- Manual human edits to `.scratch/<feature-slug>/task-graph.md` are overwritten on the next render; edits must target ticket frontmatter or go through CLI commands.
- Pruning obsolete legacy compatibility layers requires migrating or retiring historical tests tied specifically to legacy Markdown patchers and flat-table upgrades.
