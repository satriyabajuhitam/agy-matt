# ADR 0042: Installer Asset Parity, Dual-Compatibility Manifest Contract, and Identity-Matched Legacy DAG Upgrade

## Status
Calibrated/Superseded in part by [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) (`11 -> 9` runtime assets; `generate_icon.py` retired in favor of static `icon.png` + `agy plugin validate --json`) — Originally amended ADR 0012 and ADR 0040.

## Context
A comprehensive framework benchmark audit (`AUDIT_REPORT.md`, Track 46 Phase 1) combined with empirical codebase verification surfaced three non-obvious architectural tensions across distribution packaging, manifest schema validation, and legacy task graph migration:

1. **Multi-Channel Runtime Bundle Drift**:
   ADR 0012 originally defined a 9-asset `Runtime Plugin Bundle`. Subsequent tracks introduced `schemas/` (`workflow-schema.json`) and Track 46 introduces the visual brand asset `icon.png`. While `scripts/package-bundle.sh` added `schemas/`, `scripts/install.sh` (branch archive fallback) and `scripts/enable-in-project.sh` remained at 9 assets, and root `install.sh` (`--copy` mode) copied only 6 assets without bytecode cache hygiene or executable hook permissions—breaking `hooks.json` (`./scripts/adaptive-gate.sh` and `./hooks/research-cache.sh`) in copied installations.
2. **Native Antigravity Loader vs. Cross-Ecosystem Manifest Audit Schema**:
   Google Antigravity's native plugin loader reads `"logo"` (relative path to a square visual asset with ~10% transparent safe margin) and auto-discovers `<plugin_dir>/hooks.json` at the plugin root, silently discarding unknown top-level keys in `plugin.json`. Conversely, external plugin rubrics and cross-ecosystem manifests check for `"icon": "./icon.png"` and `"hooks": "./hooks.json"`. Declaring only `"icon"` silently fails to render any visual badge in Antigravity UI, whereas omitting `"icon"`/`"hooks"` fails cross-ecosystem manifest audits.
3. **Precedence Ambiguity Between Stale Task Graphs (`[RETRO-C2]`) and Pre-ADR-0040 Upgrades (`[EDGE-UPGRADE-01]`)**:
   Both a stale leftover `task-graph.md` from a prior feature (`[RETRO-C2]`) and a legitimate pre-ADR-0040 legacy flat `task-graph.md` (`[EDGE-UPGRADE-01]`, `[EDGE-UPGRADE-CONFLICT]`) present the exact same structural shape on disk: flat Mermaid `graph TD` nodes, a `resolved` status row with a verified commit SHA in `task-graph.md`, and an issue file in `issues/` still showing `Status: ready-for-agent` without a `Commit:` line. Unconditional disk-frontmatter precedence erases historical commits (`abc1234567`, `c0ffee123456`) during legacy migration, while unconditional table precedence corrupts freshly scaffolded tickets with stale commits.

---

## Decision

We establish three binding architectural contracts enforced mechanically by `scripts/internal/verify_integrity.py`:

### 1. Canonical 11-Asset Runtime Plugin Bundle & Mechanical Parity Gate
- Amending ADR 0012, the canonical **Runtime Plugin Bundle** comprises **11 runtime assets**:
  `plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `hooks`, `templates`, and `schemas`.
- All four distribution channels (`install.sh` `--copy`, `scripts/install.sh`, `scripts/enable-in-project.sh`, and `scripts/package-bundle.sh`) MUST deploy the identical 11-asset set, strip `__pycache__` / `*.pyc` artifacts, exclude authoring directories (`evals/`, `tests/`, `docs/`, `.git/`, `.scratch/`, `.agents/`), and enforce `+x` permissions on `scripts/` and `hooks/`.
- `ManifestValidator` in `scripts/internal/verify_integrity.py` enforces **Installer Asset Parity** statically so future asset additions cannot drift across installers.

### 2. Dual-Compatibility Manifest Schema & Zero-Dependency `icon.png` Binary Gate
- `plugin.json` adopts a **Dual-Compatibility Plugin Manifest** declaring `"logo": "./icon.png"` (powering native Antigravity UI rendering) alongside `"icon": "./icon.png"` and `"hooks": "./hooks.json"` (satisfying cross-ecosystem manifest schemas; safely ignored by Antigravity's native loader).
- `./icon.png` is generated deterministically via a zero-dependency Python 3 stdlib encoder (`scripts/internal/generate_icon.py` using `zlib` and `struct`) as a `256×256` 8-bit RGBA PNG (`< 15 KB`) with a ~10% transparent safe-zone margin for high contrast across light and dark themes.
- `PERMITTED_MANIFEST_KEYS` whitelists `"logo"`, `"icon"`, and `"hooks"`, and `ManifestValidator.validate_manifest()` verifies workspace path confinement, physical file existence, valid 8-byte PNG magic headers, `IHDR` `256×256` dimensions, and `./hooks.json` target integrity.

### 3. Identity-Matched Legacy Upgrade & Non-Fatal Orphan Blocker Invariant
- During `recover_malformed_dashboard()` and `render_task_dashboard()` in `scripts/internal/resolve_ticket.py`, historical `resolved` statuses and verified commit SHAs from a legacy `task-graph.md` override an unresolved on-disk ticket (`ready-for-agent`) **if and only if** `is_legacy_task_graph()` is `True` **and** the ticket's normalized title (stripping optional `NN:` prefixes) or explicit relative issue path in `task-graph.md` matches the on-disk ticket in `issues/`. When ticket identity diverges, on-disk frontmatter strictly wins (`[RETRO-C2]`).
- In `validate_ticket_blockers()`, orphan blocker references remain non-fatal warnings (`is_valid = True`, `[ERR-DAG-ORPHAN]`), while `ManifestValidator._parse_blocker_ids()` accepts single-token alphanumeric/slug identifiers (`^[A-Za-z0-9_-]+$`, excluding empty sentinels such as `none`, `null`, `n/a`, `unblocked`, `frontier`) without requiring digits—ensuring case-insensitive slug self-references (`"CORE"` $\to$ `"core"`) deterministically fail with `is_valid = False` / `DagCycleError` (`[EDGE-DAG-SELF-REF]`).

---

## Considered Options
1. **Strict Native Antigravity Manifest Only (`"logo"` only)**: Rejected because external plugin audit checklists explicitly inspect `"icon"` and `"hooks"`, while Antigravity's loader explicitly tolerates unknown keys without runtime error or performance cost.
2. **Audit-Literal Manifest Only (`"icon"` + `"hooks"` without `"logo"`)**: Rejected because Antigravity's UI loader reads exclusively `"logo"`, causing `"icon"`-only manifests to render blank icons silently.
3. **Unconditional Legacy Table Precedence**: Rejected because stale flat `task-graph.md` files from prior features (`[RETRO-C2]`) also satisfy `is_legacy_task_graph() == True` and would overwrite newly scaffolded tickets.

---

## Consequences
- **Zero Installer Drift**: Adding or removing a runtime asset in one script without updating its sibling installers immediately fails `./scripts/verify-plugin-integrity.sh`.
- **Native UI Visibility + Audit Conformance**: `agy-matt` renders a crisp `256×256` badge in Antigravity's Customizations UI while maintaining 100% schema conformance in automated audits with zero third-party image libraries.
- **Deterministic DAG Upgrade Safety**: Legacy pre-ADR-0040 feature directories upgrade cleanly without losing commit SHAs, while stale task graphs never contaminate fresh tickets.
