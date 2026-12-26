# Project State & Engineering Roadmap (`agy-matt`)

> **Crucial Invariant**: `agy-matt` is packaged as a standalone, workspace-scoped **Google Antigravity Plugin ([`plugin.json`](./plugin.json))** with zero external dependencies (Python 3 stdlib + POSIX Bash) and zero machine-local coupling.
> **Full History**: Tracks 1–65 detailed ticket logs are archived in [`docs/archive/PROJECT_STATE_HISTORY.md`](./docs/archive/PROJECT_STATE_HISTORY.md).

---

## Current State

- **Plugin Manifest**: [`plugin.json`](./plugin.json) (`agy-matt` v0.1.0, `9` canonical runtime assets)
- **Architectural Blueprint**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Coding Standards & Glossary**: [`CODING_STANDARDS.md`](./CODING_STANDARDS.md) · [`GLOSSARY.md`](./GLOSSARY.md)
- **Primary Living Specification**: [`docs/specs/agy-matt/spec.md`](./docs/specs/agy-matt/spec.md)
- **ADRs (`69` records: `0001`–`0068`, incl. `0050-A`/`0050-B`)**: [`docs/adr/`](./docs/adr/)
- **Verification Gate**: `./scripts/verify-plugin-integrity.sh --run-tests` (`verify_integrity.py`, `agy plugin validate --json`, `verify_routing.py`, `verify_research.py`, `mypy --strict`, `unittest discover`, behavioral shell suites)

### Active Component Inventory
| Component | Count | Notes |
| :--- | :---: | :--- |
| **Skills** | `27` | `2` Getting Started, `6` Main Flow (incl. `/lite`; `/retro` in Engineering), `3` Shaping, `10` Engineering (incl. `/spec-drift`), `5` Reference, `1` Productivity |
| **Subagents** | `8` | `spec-implementer`, `code-reviewer`, `bug-diagnoser`, `primary-researcher`, `design-explorer`, `prototype-builder`, `issue-triager`, `security-auditor` |
| **Native Rules** | `5` | 1-level `rules/AGENTS.md` + `4` `trigger: glob` language rules (`typescript`, `python`, `go`, `rust`) |
| **Runtime Bundle Assets** | `9` | `plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `templates` |
| **CLI Runtime (`scripts/agy_matt/`)** | `10` cmds | `claim`, `resolve`, `report`, `render`, `reconcile`, `status`, `update`, `spec`, `research`, `spawn` |
| **Routing Evals** | `27` suites | `evals/cases/*.json` (`95/95` positive, `36/36` negative, `0` collisions) |

---

## Active Track

*No active track — Track 73 completed and merged to `main` via [PR #71](https://github.com/satriyabajuhitam/agy-matt/pull/71) (`5ba77b9`).*

---

## Recent Completed Milestones (Tracks 47–73)

| Track | Scope | Governing ADR / PR | Status |
| :--- | :--- | :--- | :--- |
| **47–49** | Main Flow, Router & Shaping Swarm Harmonization | [ADR 0037](./docs/adr/0037-operator-command-center-and-contextual-fresh-session-prompts.md), [ADR 0038](./docs/adr/0038-three-stage-ephemeral-bug-isolator-and-falsification-engine.md), [ADR 0039](./docs/adr/0039-multi-perspective-design-it-twice-architecture-swarm.md) | Completed |
| **50** | Installer Parity, Dual Manifest & Polyglot Verification | [ADR 0042](./docs/adr/0042-installer-asset-parity-and-dual-manifest-contract.md) | Completed |
| **51** | Token Hygiene & Progressive Disclosure Ceiling | [ADR 0043](./docs/adr/0043-rules-modularization-and-skill-resource-harmonization.md) | Completed |
| **52** | Command Center Prompt Exclusivity | [ADR 0044](./docs/adr/0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md) | Completed |
| **53** | Polyglot Quality Standards & AST Automation | [ADR 0045](./docs/adr/0045-polyglot-quality-standards-and-ast-fixture-automation.md) | Completed |
| **54** | Thesis-Antithesis Fact Verification Engine | [ADR 0046](./docs/adr/0046-thesis-antithesis-fact-verification-and-bounded-citation-engine.md) | Completed |
| **55** | Ultra-Lean Command Center Handoff | [ADR 0047](./docs/adr/0047-ultra-lean-command-center-handoff-and-sediment-elimination.md) | Completed |
| **56** | Explicit Evaluation Readiness States | [ADR 0048](./docs/adr/0048-explicit-evaluation-phase-readiness-and-lifecycle-states.md) | Completed |
| **57** | Tab Spawner & Filesystem Watcher | [ADR 0049](./docs/adr/0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md), [ADR 0050-B](./docs/adr/0050-filesystem-background-watcher-and-reactive-auto-chaining.md) | Completed |
| **58** | Hybrid Watcher & Strict Commit Reconciliation | [ADR 0051](./docs/adr/0051-hybrid-watcher-strict-reconciliation-and-unified-spawner.md) | Completed |
| **59** | Decommission `/implement-spec` & Native `/swarm` | [ADR 0050-A](./docs/adr/0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md) | Completed |
| **60** | Install Safety & Ephemeral `.scratch` Link Exemption | [ADR 0052](./docs/adr/0052-global-github-install-safety-and-fresh-clone-integrity.md) | Completed |
| **61** | Workspace Boundary Guards for Lifecycle Hooks | [ADR 0053](./docs/adr/0053-workspace-boundary-guards-for-lifecycle-hooks.md) | Completed |
| **62** | JSON-First State Engine (`scripts/agy_matt/`) | [ADR 0054](./docs/adr/0054-json-first-unidirectional-state-and-modular-runtime.md) (PR #60) | Completed |
| **63** | Antigravity 2.x Multi-Engine & Gemini 4 Calibration | [ADR 0055](./docs/adr/0055-antigravity-2x-multi-engine-orchestration-and-gemini-4-calibration.md), [ADR 0056](./docs/adr/0056-unified-plugin-cli-multi-wave-observability-and-flow-hygiene.md) (PR #61) | Completed |
| **64** | `/retro` Consumer Guard & Three-Stage Main Flow | [ADR 0057](./docs/adr/0057-retro-consumer-boundary-guard-and-three-stage-main-flow.md) (PR #62) | Completed |
| **65** | Workspace-Scoped GitHub Distribution & `agy-matt update` | [ADR 0058](./docs/adr/0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md) (PR #63) | Completed |
| **66** | Repository Audit & Remediation (`333` files, 9-asset parity, native rules/hooks, anti-bloat, polyglot `/codemod` & `/scenario`, root docs compaction) | [ADR 0059](./docs/adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md) ([PR #64](https://github.com/satriyabajuhitam/agy-matt/pull/64), `8/8` tickets) | Completed |
| **67** | EGM Adversarial Hardening, Hybrid Spec Drift (`agy-matt spec drift` + `/spec-drift`), `/lite` Fast-Track, `NOT_RUN` & `[⚠️ UNVERIFIED]` Gates, Opt-In TRIZ Lens (`27` skills) | [ADR 0060](./docs/adr/0060-egm-adversarial-hardening-spec-drift-and-lite-mode.md) ([PR #65](https://github.com/satriyabajuhitam/agy-matt/pull/65), `6/6` tickets) | Completed |
| **68** | Post-Track-67 Hardening: Living Spec Drift Reconciliation (`CLEAN` exit `0`), `<!-- drift-ignore -->` & `SEC-01` Bounded Reads, Spawner Production Parity & Unified `--auto` Watch, `SEC-02` Signal Hygiene, Sandbox-Native Test Transport (`0 skipped`) | [ADR 0061](./docs/adr/0061-spec-drift-hygiene-spawner-parity-and-sandbox-test-transport.md) ([PR #66](https://github.com/satriyabajuhitam/agy-matt/pull/66), `4/4` tickets) | Completed |
| **69** | Security Gate Bypass & PR Clearance (`phase.py` + `cli.py` + Stale-Bypass Trigger H Guard), Native Progress Telemetry (retiring manual milestone blockquotes), `TicketState.conversationId`, Per-Wave CC Sync (`--single-wave`), & 3-Bullet Canonical Progress Card | [ADR 0062](./docs/adr/0062-explicit-security-gate-bypass-and-pr-clearance-contract.md), [ADR 0063](./docs/adr/0063-native-antigravity-progress-telemetry-and-milestone-retirement.md), [ADR 0064](./docs/adr/0064-per-wave-command-center-sync-and-canonical-progress-card.md) ([PR #67](https://github.com/satriyabajuhitam/agy-matt/pull/67), `6/6` tickets) | Completed |
| **70** | DAG-Aware Native `/swarm` Playbook (`swarm-dag-playbook.md`, Worktree-Commit-Then-Land, Multi-Wave Auto-Chaining, Risk-Gated Lazy `@verifier` Fast Path), Centralized Antigravity Model Mode Guidance & Multi-Phase `/swarm` Fit Matrix, Dual Handoff Output in `/to-tickets`, & Maintenance-Only Spawner Fallback Freeze | [ADR 0065](./docs/adr/0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md) ([PR #68](https://github.com/satriyabajuhitam/agy-matt/pull/68), `3/3` tickets) | Completed |
| **71** | Work-Type Dynamic Model Tiering & In-Place Escalation for Native `/swarm` (`{Neon, Hydrogen}` allowlist excluding `Carbon`/`Sonnet`/`Opus`, `Hydrogen` -> `Neon` via `swarm{action: "model"}`, High-Risk Floor precedence, optional `**Model Tier:**` ticket hints, fresh-tab `Neon` tip, Strict CC Hub `DAG_COMPLETE` report-back, & sharpened `ask-matt` Section 6 contrast) | [ADR 0066](./docs/adr/0066-work-type-dynamic-model-tiering-for-native-swarm.md) ([PR #69](https://github.com/satriyabajuhitam/agy-matt/pull/69), `3/3` tickets) | Completed |
| **72** | Brownfield Workflow Resilience, Multi-Context Preflight & CC Ergonomics (`GitLockError` transient `.git/index.lock` deferral + idempotent `--watch --single-wave` re-attach in `spawner.py`, Multi-Context Inception Whitelist with `<placeholder>` expansion & excluded subtrees in `spec.py`, CLI-exclusive `state.json` v2 bootstrapping & missing-field recovery hint, Single-File Serial Coalescing + Intermediate Serial Fast Path, & caller-scoped `agy-matt report --from-cc`) | [ADR 0067](./docs/adr/0067-brownfield-workflow-resilience-multi-context-preflight-and-cc-ergonomics.md) ([PR #70](https://github.com/satriyabajuhitam/agy-matt/pull/70), `4/4` tickets) | Completed |
| **73** | Lock-Free Read-Only Git Probing, Subagent-Aware Stall Observability & WSL Resilience (`--no-optional-locks` + `GIT_OPTIONAL_LOCKS=0` across all read-only Git calls in `scripts/agy_matt/` & `adaptive_gate.py`, NUL-delimited `10s`-timeout `15s`-throttled Git activity probe suppressed during `GitLockError`, non-destructive `collect_git_lock_forensics()`, depth-`<= 2` confined child subagent transcript & O(1) seam/sibling probing in `probe_worker_activity()`, opt-in 1-call hands-off serial doc in `implement-spawn/SKILL.md`, & sandbox-native Python verification guidance in `/to-tickets`) | [ADR 0068](./docs/adr/0068-lock-free-git-probing-subagent-observability-and-wsl-resilience.md) ([PR #71](https://github.com/satriyabajuhitam/agy-matt/pull/71), `4/4` tickets) | Completed |
