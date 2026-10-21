# Project State & Skill Porting Roadmap

> **Crucial Invariant**: The Matt Pocock skill suite developed in this repository is packaged as the official **Antigravity Plugin (`plugin.json`)** named `agy-matt`. It is **100% standalone and decoupled** from the local machine memory engine, conforming strictly to the official Google Antigravity Customization Specification and fully portable across any Antigravity environment.

---

## 1. Project Overview & Context Anchors

- **Workspace / Plugin Root**: `/srv/agy-workspaces/booster/agy-matt`
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
- **Architectural Blueprint**: [`ARCHITECTURE.md`](./ARCHITECTURE.md) *(Mandatory reading for all agent sessions)*
- **User**: Bang Ben (Conversation in Indonesian, all code/files/artifacts in English)
- **Mission**: Transform Matt Pocock's complete 25-skill suite into an autonomous agentic development operating system featuring native subagents, TDD lifecycle hooks, interactive decision gates, and Git worktree orchestration.

---

## 2. Completed Skills (25 / 25) — 100% Core Milestone Reached! 🎉

The 25 engineering skills are organized into 6 distinct, cohesive architectural categories:

### 🚀 Getting Started (2 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`setup-matt-pocock-skills`** | [`skills/setup-matt-pocock-skills/`](./skills/setup-matt-pocock-skills/) | `getting-started` | Repository scaffolding: issue tracker (`gh`, `glab`, `.scratch/`), triage labels, and domain doc layout. Includes executable `setup-gh-labels.sh`. |
| **`ask-matt`** | [`skills/ask-matt/`](./skills/ask-matt/) | `getting-started` | Master Flow Router: "Recommend and Stop". Includes Mermaid flowchart visualizer and [PHASE-BOUNDARIES.md](./skills/ask-matt/references/PHASE-BOUNDARIES.md). |

### 🔄 Main Flow (6 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`grill-with-docs`** | [`skills/grill-with-docs/`](./skills/grill-with-docs/) | `main-flow` | Stateful orchestrator uniting `grilling` and `domain-modeling` inside a repository workspace. |
| **`to-spec`** | [`skills/to-spec/`](./skills/to-spec/) | `main-flow` | Dual-mode specification synthesizer: Greenfield Living Specs (`docs/specs/<domain>/spec.md`) or Brownfield Delta Specs (`--delta`) with Given/When/Then scenarios and highest testing seams. |
| **`to-tickets`** | [`skills/to-tickets/`](./skills/to-tickets/) | `main-flow` | Tracer-bullet DAG deconstructor: maps blocking edges, Ticket 01 `[PRUNE]` deletions, expand-contract refactors, and Mermaid DAG task graphs. |
| **`implement`** | [`skills/implement/`](./skills/implement/) | `main-flow` | Single-ticket execution engine: operates as Pipeline Coordinator driving Two-Stage Micro-Swarms (`spec-implementer` builder with Skeptical Reporting, `code-reviewer` break-and-fix worker, `--direct` escape hatch, Double-Verification Gate, and completion artifacts). |
| **`code-review`** | [`skills/code-review/`](./skills/code-review/) | `main-flow` | Strict two-axis review engine: audits Standards (13 Fowler smells baseline) and Spec conformance via parallel isolated subagents (`agents/code-reviewer.md`) and side-by-side artifacts. |
| **`retro`** | [`skills/retro/`](./skills/retro/) | `main-flow` | Agent environment auditor: investigates session friction across 7 categories, synthesizes deterministic Antigravity Hooks (`hooks.json`), and reserves prose rules for the reviewer. |

### 🧭 Shaping (3 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`wayfinder`** | [`skills/wayfinder/`](./skills/wayfinder/) | `shaping` | Decision-mapping engine for massive greenfield / foggy efforts. Renders interactive Mermaid fog DAG artifacts, enforces 1 ticket/session budget, and dispatches parallel research subagents and prototype branches. |
| **`prototype`** | [`skills/prototype/`](./skills/prototype/) | `shaping` | Throwaway spike engine settling design questions. Routes to Logic Prototypes (single-file HTML demo pushing state models) or UI Prototypes (3 radically different variants with floating switcher). |
| **`research`** | [`skills/research/`](./skills/research/) | `shaping` | Delegated background fact-finding engine. Traces claims to high-trust primary sources (Tier 1/2), generates cited Markdown notes, and enforces bounded subagents to prevent recursive loops. |

### ⚙️ Engineering (8 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`improve-codebase-architecture`** | [`skills/improve-codebase-architecture/`](./skills/improve-codebase-architecture/) | `engineering` | Architectural survey engine proposing deepening opportunities (turning shallow modules into deep modules). Generates standalone visual HTML reports with side-by-side Before/After diagrams and runs grilling loops. |
| **`diagnosing-bugs`** | [`skills/diagnosing-bugs/`](./skills/diagnosing-bugs/) | `engineering` | Tight feedback loop for hard bugs, flakiness, and regressions. Enforces red-capable pass/fail signal before hypothesizing, 3-5 ranked falsifiable predictions, tagged debug probes (`[DEBUG-xxxx]`), and regression tests at verified seams. |
| **`triage`** | [`skills/triage/`](./skills/triage/) | `engineering` | Inbound issue and external PR triage engine. Manages 5-state FSM (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), verifies claims empirically, detects redundancy and `.out-of-scope/` prior rejections, and writes durable agent briefs. |
| **`wizard`** | [`skills/wizard/`](./skills/wizard/) | `engineering` | Interactive bash wizard generator for human-only steps (secrets, cloud infra, OAuth, cutovers). Features cross-platform browser opening, idempotent `.env` writes, and GitHub Actions secret synchronization. |
| **`implement-spec`** | [`skills/implement-spec/`](./skills/implement-spec/) | `engineering` | Multi-ticket task graph orchestrator: computes unblocked frontiers, runs concurrent worker subagents on Git worktrees (`Workspace: "share"`), integrates continuously, and closes specs. |
| **`codemod`** | [`skills/codemod/`](./skills/codemod/) | `engineering` | Targeted TypeScript Abstract Syntax Tree (AST) transformer (<2s execution) protected by a deterministic 3-step auto-rollback gate. |
| **`scenario`** | [`skills/scenario/`](./skills/scenario/) | `engineering` | Dual-mode, type-safe fixture and state generator synthesizing TypeScript factory functions from ORM domain models (in-memory mocks and relational DB seeders). |
| **`security-audit`** | [`skills/security-audit/`](./skills/security-audit/) | `engineering` | Semantic defense-in-depth security auditor evaluating diffs and attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, boundary input validation, mass assignment, client secret leaks). |

### 📚 Reference Skills (5 Skills)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`pr`** | [`skills/pr/`](./skills/pr/) | `reference-skills` | Evidence-driven pull request generator. Synthesizes pre-PR living spec reconciliation (`verify-spec.sh --reconcile`), visual architecture summaries (pseudocode, call trees, component trees, file trees, Mermaid, semantic diffs), empirical before/after evidence, and merge danger assessments. |
| **`codebase-design`** | [`skills/codebase-design/`](./skills/codebase-design/) | `reference-skills` | Canonical vocabulary for deep modules (module, interface, depth, seam, adapter, leverage, locality), deletion test, 4 dependency categories, and the "Design It Twice" parallel subagent swarm pattern. |
| **`domain-modeling`** | [`skills/domain-modeling/`](./skills/domain-modeling/) | `reference-skills` | Active domain terminology modeling. Enforces inline updates to `GLOSSARY.md` and evaluates decisions against the 3 mandatory ADR gates (`docs/adr/`). |
| **`grilling`** | [`skills/grilling/`](./skills/grilling/) | `reference-skills` | Structured interview engine: Design Tree, active Frontier, numbered rounds with recommended answers, and background fact-finding via subagents. |
| **`tdd`** | [`skills/tdd/`](./skills/tdd/) | `reference-skills` | Test-driven development engine driving the red-green-refactor loop. Enforces vertical slicing, testing strictly at public seams, empirical test failure verification, and lifecycle hooks integration. |

### ⚡ Productivity Skills (1 Skill)
| Skill | Path | Category | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **`writing-for-agents`** | [`skills/writing-for-agents/`](./skills/writing-for-agents/) | `productivity-skills` | Reference and meta-engineering discipline for authoring agent-consumed markdown (skills, AGENTS.md, runbooks, context pointers). Governs the two loads (context vs cognitive), progressive disclosure, completion criteria, leading words, and no-op pruning. |

---

## 3. Bundled Dedicated Subagents (`agents/` — 8 Subagents)

- [`agents/spec-implementer.md`](./agents/spec-implementer.md): Autonomous ticket builder executing single tickets in isolated Git worktrees (`Workspace: "share"`), enforcing vertical slice TDD and zero-forgiveness compiler checks.
- [`agents/code-reviewer.md`](./agents/code-reviewer.md): Dedicated subagent for parallel, unpolluted Standards and Spec diff audits.
- [`agents/bug-diagnoser.md`](./agents/bug-diagnoser.md): Dedicated subagent for isolated bug reproduction, feedback loop tightening, and minimal scenario extraction.
- [`agents/primary-researcher.md`](./agents/primary-researcher.md): Bounded fact-finding researcher tracing technical claims to high-trust Tier 1/2 primary sources and synthesizing cited markdown notes.
- [`agents/design-explorer.md`](./agents/design-explorer.md): Architectural interface designer exploring deep module abstractions and contrasting trade-offs for the Design It Twice pattern.
- [`agents/prototype-builder.md`](./agents/prototype-builder.md): Rapid throwaway spike builder constructing Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher) on isolated spike branches.
- [`agents/issue-triager.md`](./agents/issue-triager.md): Inbound issue and external PR triage auditor evaluating claims empirically, querying `.out-of-scope/` prior art, and producing actionable agent briefs.
- [`agents/security-auditor.md`](./agents/security-auditor.md): Dedicated semantic security auditor evaluating staged diffs and attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, schema validation, mass assignment, client secret leaks).

---

## 4. Bundled Rules Architecture (`rules/`)

Specially architected to counter Gemini 3.8 / Argon negative behaviors and enforce Total TypeScript rigor. Conforming to the Google Antigravity Customization Specification, the rules architecture employs the **Master Composer with Native Include Pattern** (`@[label](path)`), keeping modular rule files as standalone sources of truth while dynamically composing them under `rules/AGENTS.md` for seamless engine ingestion:
- [`rules/AGENTS.md`](./rules/AGENTS.md): **Canonical Master Composer entrypoint** dynamically including modular rule files via Antigravity `@[label](path)` directives. Ingested automatically by Antigravity in workspaces declaring `agy-matt` in `.agents/plugins.json`.
- [`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md): Enforces anti-truncation (no ellipsis/placeholders), read-before-write inspection, anti-sycophancy, recommend-and-stop discipline, and prohibits premature victory declarations.
- [`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md): Enforces autonomous transition to Swarm Orchestrator with 8 automated triggers (Triggers A through H covering the complete 8-subagent suite), anti-monolithic bias, sparse context pointers, concurrency caps (2-4 workers), reactive wakeup, and Git worktree lifecycle management.
- [`rules/typescript-standards.md`](./rules/typescript-standards.md): Total TypeScript standards: strict ban on `any`, native inference over clutter, parse at boundaries with schemas, and ban on blind casts (`as`).
- [`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md): Enforces the Red-Green-Refactor invariant, highest architectural seams, ban on mocking internals, and terminal output as ground truth.
- [`rules/architectural-principles.md`](./rules/architectural-principles.md): Deep modules over shallow sprawl (Ousterhout principles), deletion test verification, domain glossary integrity (`GLOSSARY.md`), and "never reopen settled plans".

---

## 5. Deployment & Declarative Enablement Architecture

- **Workspace-Level Canonical Discovery (`.agents/plugins/agy-matt/`)**: In line with official Google Antigravity specifications and [`docs/adr/0010-workspace-scoped-plugin-distribution.md`](./docs/adr/0010-workspace-scoped-plugin-distribution.md), `agy-matt` is strictly a **Workspace-Scoped Plugin by Default**. It is activated selectively in target workspaces (`.agents/plugins/agy-matt/` in `agy-memory`, `agy-switcher`, `agy-telemote`), completely preventing token context bloat, hook execution overhead, and rule intrusion in non-TypeScript projects. Global machine-level installation is classified as an anti-pattern.
- **Multi-Strategy Plugin Activator (ADR 0010, ADR 0011, ADR 0012)**: Executable helper [`scripts/enable-in-project.sh`](./scripts/enable-in-project.sh) deploying clean standalone physical copy mode as the authoritative default (ADR 0012) with zero `.gitignore` pollution, while supporting machine-local developer symlinks (`--dev` / `--symlink`) and version-controlled Git submodules (`--submodule`). Verified with 27/27 behavioral tests in [`tests/test_enable_in_project.sh`](./tests/test_enable_in_project.sh).
- **Clean Standalone Plugin Distribution as Canonical Default ([ADR 0012](./docs/adr/0012-clean-standalone-plugin-distribution.md))**:
  - *Physical Directory Copy as Authoritative Default*: Default activation installs self-contained runtime bundle directly into `.agents/plugins/agy-matt/` with zero symlinks and zero `.gitignore` mutations, safely committable to version control.
  - *Strict Runtime Boundary*: Deploys strictly runtime assets (`plugin.json`, `hooks.json`, `skills/`, `agents/`, `rules/`, `scripts/`, `hooks/`, `templates/`, `README.md`) while excluding development artifacts (`.git/`, `evals/`, `tests/`, `docs/`, `PROJECT_STATE.md`, etc.).
  - *Release Package Builder (`scripts/package-bundle.sh`)*: Zero-dependency runtime archiver generating `dist/agy-matt.tar.gz` and SHA256 checksums in <200ms, verified by 18 behavioral tests in `tests/test_package_bundle.sh`.
  - *Zero-Dependency Remote Installer (`scripts/install.sh`)*: Curl-pipeable one-liner installer (`curl -fsSL ... | bash`) supporting dual-strategy downloads (official release tarball with fallback to GitHub branch source archive), strictly bounded timeouts (`--connect-timeout 10 --max-time 120`), zero `.gitignore` mutation, and automated legacy symlink/config cleanup. Verified with 20 behavioral tests in `tests/test_install.sh`.
  - *Developer Symlink Preservation*: Relegates symbolic linking to explicit `--dev` / `--symlink` flag reserved for local authoring/dogfooding.
  - *Diagnostic Verification*: Updates `--verify` to recognize physical standalone directory as primary healthy state.
- **Plugin Hardening & Context Isolation ([ADR 0011](./docs/adr/0011-workspace-plugin-hardening-and-context-isolation.md))**:
  - *Host Workspace Target Ingestion*: Resolves Antigravity hook `stdin` payload `workspacePaths[0]` as primary target repository in [`scripts/internal/adaptive_gate.py`](./scripts/internal/adaptive_gate.py), guaranteeing Stop gates inspect the active host project rather than the plugin repo.
  - *Bi-Directional Transition Cleanliness*: Automatically prunes `.gitignore` when switching to `--submodule` or clean copy, and de-indexes Git submodules when switching back to local symbolic links.
  - *Declarative Local Overrides*: Honors `AGY_MATT_SKIP_GATE=1` emergency bypass and project-level `CONSTRAINTS.md` thresholds.
  - *Submodule Self-Healing Diagnostics*: Introduces `./scripts/enable-in-project.sh --verify` to detect uninitialized submodules on fresh clones and print remediation commands.
  - *Pull Request*: [PR #12 (`feat/adr-0011-workspace-plugin-hardening`)](https://github.com/satriyabajuhitam/agy-matt/pull/12)




---

## 6. Architectural Milestone & Active Optimization Roadmap

With all **25 core engineering skills** ported and classified into the 6 official categories (`getting-started`, `main-flow`, `shaping`, `engineering`, `reference-skills`, `productivity-skills`), plus dedicated subagents, hooks, model guardrails, and declarative project-level activation, the plugin represents a complete, autonomous development operating system.

The following active roadmap tracks upcoming optimizations, tooling hardenings, and Phase 2 capability expansions:

### Track 1: Mechanical Integrity & Self-Verification (High Leverage) — Completed (4/4 Tickets) 🎉
- **Status**: 🏁 100% Mechanical Integrity Self-Verification Completed.
  - Pull Request: [PR #1 (`feat/track-1-mechanical-integrity`)](https://github.com/satriyabajuhitam/agy-matt/pull/1)
  - Architectural decisions recorded in [`docs/adr/0001-zero-dependency-plugin-integrity-validator.md`](./docs/adr/0001-zero-dependency-plugin-integrity-validator.md).
  - Domain concepts committed in [`GLOSSARY.md`](./GLOSSARY.md).
  - Formal spec published at [`.scratch/track-1-integrity/spec.md`](./.scratch/track-1-integrity/spec.md) (`Status: ready-for-agent`, 9 User Stories fulfilled).
  - Active Frontier: **Track 1 fully completed**. Ready to proceed to Track 2.
- [x] **`01-core-cli-and-frontmatter-validator.md`** *(Completed)*: Core CLI entrypoint (`scripts/verify-plugin-integrity.sh`) & YAML frontmatter + strict naming invariant validator (`scripts/internal/verify_integrity.py`). Verified 22 skills, 7 subagents, 15/15 unit tests passing.
- [x] **`02-manifest-and-hooks-sync.md`** *(Completed)*: `plugin.json` schema validation, `suggestedPrompts` cross-reference to `skills/`, and `hooks.json` lifecycle command validation. 28/28 unit tests passing.
- [x] **`03-offline-link-integrity.md`** *(Completed)*: Offline Markdown internal relative paths, workspace URIs, heading anchors (`#slug`), and code line anchors (`#L10-L20`) validation across 84 documents and 178 links. 34/34 unit tests passing.
- [x] **`04-git-hook-and-ci-recipe.md`** *(Completed)*: Git pre-commit installer (`scripts/install-git-hooks.sh`) and `hooks.json` Stop gate (enforcing integrity locally and on agent termination; CI workflow disabled per user direction). Verified pre-commit rejection and quality gate; 40/40 unit tests passing.



### Track 2: Adaptive Lifecycle Hooks & Swarm Hygiene (Resilience & Ergonomics) — Completed (5/5 Tickets) 🎉
- **Status**: 🏁 100% Adaptive Lifecycle Hooks & Swarm Hygiene Completed. All 5 tickets resolved and verified.
  - Pull Request: [PR #2 (`feat/track-2-lifecycle-and-hygiene`)](https://github.com/satriyabajuhitam/agy-matt/pull/2)
  - Formal spec published at [`.scratch/track-2-lifecycle-and-hygiene/spec.md`](./.scratch/track-2-lifecycle-and-hygiene/spec.md) (All 12 User Stories fulfilled).
  - Architectural decisions recorded in [`docs/adr/0002-adaptive-lifecycle-hooks-and-swarm-hygiene.md`](./docs/adr/0002-adaptive-lifecycle-hooks-and-swarm-hygiene.md).
  - Domain concepts committed in [`GLOSSARY.md`](./GLOSSARY.md).
  - Active Frontier: **Track 2 fully completed**. Ready to proceed to Track 3.
- [x] [**`01-adaptive-quality-gate-engine.md`**](./.scratch/track-2-lifecycle-and-hygiene/issues/01-adaptive-quality-gate-engine.md) *(Completed)*: Core CLI entrypoint (`scripts/adaptive-gate.sh`) & zero-dependency Python runner (`scripts/internal/adaptive_gate.py`) implementing 4-tier cascade detection, terminationReason filtering, and JSON stdout contract. 15/15 unit tests passing.
- [x] [**`02-swarm-hygiene-and-worktree-pruner.md`**](./.scratch/track-2-lifecycle-and-hygiene/issues/02-swarm-hygiene-and-worktree-pruner.md) *(Completed)*: Automated Git worktree lifecycle cleaner (`scripts/prune-worktrees.sh`) removing dead worktree registrations and merged swarm branches (`worktree-ticket-*`, `subagent-*`) with `--dry-run` safeguard and behavioral tests in `tests/test_prune_worktrees.sh`. 14/14 behavioral tests passing.
- [x] [**`03-hooks-manifest-migration-and-config.md`**](./.scratch/track-2-lifecycle-and-hygiene/issues/03-hooks-manifest-migration-and-config.md) *(Completed)*: Migrated `hooks.json` Stop gate to `scripts/adaptive-gate.sh` (60s timeout), created declarative override template `templates/matt-gate.json`, and enhanced mechanical integrity validator (`scripts/internal/verify_integrity.py`) with script permissions, syntax checks, and gate config validation. 61/61 unit tests passing.
- [x] [**`04-feedback-hook-presets-and-docs.md`**](./.scratch/track-2-lifecycle-and-hygiene/issues/04-feedback-hook-presets-and-docs.md) *(Completed)*: Opt-in presets `templates/hooks/feedback-hooks.json` (PreInvocation diagnostic hints & PostToolUse auto-formatters), extended validator for grouped hooks and template directories, and updated `skills/implement-spec/SKILL.md` swarm lifecycle docs. 67/67 unit tests passing.
- [x] [**`05-code-review-remediation.md`**](./.scratch/track-2-lifecycle-and-hygiene/issues/05-code-review-remediation.md) *(Completed)*: Code review remediation resolving 4 findings: clamp non-positive timeouts in `adaptive_gate.py`, wrap `tsc` in exception handler in `feedback-hooks.json`, resolve dynamic `REPO_ROOT` in `adaptive-gate.sh`, and match `ticket/*` branch patterns in `prune-worktrees.sh`. 68/68 unit tests and 14/14 behavioral tests passing.





### Track 3: Generative UI & Visual Report Presets (Developer Experience) — Completed (5/5 Tickets) 🎉
- **Status**: 🏁 100% Generative UI & Visual Report Presets Completed & Remediated. All 5 tickets resolved and verified.
  - Pull Request: [PR #3 (`feat/track-3-generative-ui`)](https://github.com/satriyabajuhitam/agy-matt/pull/3)
  - Formal spec published at [`.scratch/track-3-generative-ui/spec.md`](./.scratch/track-3-generative-ui/spec.md) (All 12 User Stories fulfilled).
  - Architectural decisions recorded in [`docs/adr/0003-generative-ui-and-visual-report-presets.md`](./docs/adr/0003-generative-ui-and-visual-report-presets.md).
  - Domain vocabulary updated in [`GLOSSARY.md`](./GLOSSARY.md).
  - Active Frontier: **Track 3 fully completed and PR #3 published**. Ready for merge into `main` and proceeding to Track 4.
- [x] [**`01-core-report-preview-server.md`**](./.scratch/track-3-generative-ui/issues/01-core-report-preview-server.md) *(Completed)*: Zero-dependency local HTTP preview server CLI (`scripts/serve-report.sh` & `scripts/internal/report_server.py`) with dynamic port fallback (default `4173`), `0.0.0.0` WSL2/LAN binding, 10-minute idle timeout safeguard, clickable terminal URLs, cross-platform browser opener (`wslview`/`explorer.exe`/`xdg-open`), and 18 unit tests in `tests/test_report_server.py`.
- [x] [**`02-design-tokens-and-report-preset.md`**](./.scratch/track-3-generative-ui/issues/02-design-tokens-and-report-preset.md) *(Completed)*: Design Token Specification (`templates/report-tokens.css`) for light/dark themes and responsive visual architecture report template (`templates/report-template.html`) with Before/After Mermaid.js diagrams and Ousterhout depth criteria badges, verified with 11 unit tests in `tests/test_report_templates.py`.
- [x] [**`03-floating-prototype-switcher.md`**](./.scratch/track-3-generative-ui/issues/03-floating-prototype-switcher.md) *(Completed)*: Standalone, zero-dependency floating variant switcher bar (`templates/prototype-switcher.html`) with URL query parameter synchronization (`?variant=A|B|C`), hotkeys (`1`, `2`, `3`), DOM `[data-variant]` visibility management, and interactive demo spike in `tests/fixtures/prototype_spike_demo.html`. 20/20 unit tests in `tests/test_report_templates.py` and 106/106 total suite passing.
- [x] [**`04-integrity-and-skill-integration.md`**](./.scratch/track-3-generative-ui/issues/04-integrity-and-skill-integration.md) *(Completed)*: Mechanical integrity validator (`scripts/internal/verify_integrity.py`) extended to validate core template assets (`templates/*.html`, `templates/*.css`), enforce executable `0755` permissions and `#!/usr/bin/env bash` on `scripts/serve-report.sh`, and verify internal links across templates and fixtures. Updated operational runbooks for `skills/improve-codebase-architecture/SKILL.md` and `skills/prototype/SKILL.md` with preview server workflows and `.scratch/reports/` / `.scratch/prototypes/` storage paths. 115/115 unit tests and 14/14 behavioral tests passing.
- [x] [**`05-code-review-remediation.md`**](./.scratch/track-3-generative-ui/issues/05-code-review-remediation.md) *(Completed)*: Code review remediation resolving event loop recursion in `templates/prototype-switcher.html`, daemon exception logging and signal helper (`_bind_shutdown_signals`) in `scripts/internal/report_server.py`, deduplicating template checks via `CORE_TEMPLATE_ASSETS` in `scripts/internal/verify_integrity.py`, and aligning example URLs in skill runbooks. 120/120 unit tests and 14/14 behavioral tests passing.

### Track 4: Phase 2 Skills Expansion (Community & Pedagogical Skills)
- [ ] **`to-questionnaire`**: Targeted questionnaires and structured interview forms when blocked on external human domain knowledge.
- [ ] **`wait-what`**: Mid-conversation jargon, concept, and mental model decoder for unfamiliar codebases and deep abstractions.
- [ ] **`teach`**: Multi-session pedagogical workspace guide for interactive codebase onboarding and architecture walkthroughs.

### Track 5: Full-Stack Workflow Adaptations (Hardening & Swarm Ergonomics) — Completed (5/5 Tickets) 🎉
- **Status**: 🏁 100% Full-Stack Workflow Adaptations Completed, Reviewed, Audited & Published. All 5 tickets resolved and verified.
  - Pull Request: [PR #4 (`feat/track-5-fullstack-adaptations`)](https://github.com/satriyabajuhitam/agy-matt/pull/4)
  - Formal spec published at [`.scratch/track-5-fullstack-adaptations/spec.md`](./.scratch/track-5-fullstack-adaptations/spec.md) (All 10 User Stories fulfilled).
  - Architectural decisions locked in [`docs/adr/0004-fullstack-workflow-adaptations.md`](./docs/adr/0004-fullstack-workflow-adaptations.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md).
  - Task Graph Artifact: `track-5-task-graph.md` (Mermaid DAG & The Frontier).
  - Two-Axis Code Review: [`.scratch/track-5-fullstack-adaptations/code-review.md`](./.scratch/track-5-fullstack-adaptations/code-review.md) (**PASS** / **CONFORMANT**).
  - Session Retrospective: `session-retro.md` (4 environment enhancements C1-C4 applied and verified).
  - Active Frontier: **Track 5 fully completed and PR #4 published**. Ready for merge into `main` and proceeding to Track 6 (Macro-Refactoring & Fixtures Engine).
- [x] [**`01-harmonize-task-graph-slicing.md`**](./.scratch/track-5-fullstack-adaptations/issues/01-harmonize-task-graph-slicing.md) *(Completed)*: Amend `skills/to-tickets/SKILL.md` to authorize Ticket 01 Foundation Horizontal slices for relational schemas, and harmonize `WORKTREE-SWARM.md`.
- [x] [**`02-worktree-env-provisioner.md`**](./.scratch/track-5-fullstack-adaptations/issues/02-worktree-env-provisioner.md) *(Completed)*: Implement `scripts/setup-worktree-env.sh` for `.env.test` replication, `node_modules` symlinking, and isolated DB allocation, with behavioral tests in `tests/test_setup_worktree_env.sh`.
- [x] [**`03-adaptive-gate-monorepo-upgrade.md`**](./.scratch/track-5-fullstack-adaptations/issues/03-adaptive-gate-monorepo-upgrade.md) *(Completed)*: Upgrade `scripts/internal/adaptive_gate.py` with monorepo detection (`pnpm-workspace.yaml`, `turbo.json`, `lerna.json`), Prisma schema generation pre-checks, test runner chaining alongside typechecking, and 180s default timeout. Verified with 20/20 unit tests in `tests/test_adaptive_gate.py`.
- [x] [**`04-code-reviewer-and-dom-exemptions.md`**](./.scratch/track-5-fullstack-adaptations/issues/04-code-reviewer-and-dom-exemptions.md) *(Completed)*: Update `agents/code-reviewer.md` (Middle Man & Shotgun Surgery full-stack exceptions), `skills/code-review/resources/fowler-smells.md`, `rules/typescript-standards.md`, and `rules/AGENTS.md` (scoped DOM `as` assertions). Verified with 4 unit tests in `tests/test_reviewer_and_dom_exemptions.py`.
- [x] [**`05-fullstack-integration-and-verification.md`**](./.scratch/track-5-fullstack-adaptations/issues/05-fullstack-integration-and-verification.md) *(Completed)*: End-to-end integration across all Track 5 components, `skills/implement-spec/SKILL.md` Step 3 and `WORKTREE-SWARM.md` worktree provisioner hookup, 132/132 unit tests and 32/32 behavioral tests passing, and 10/10 user stories verified.

### Track 6: Macro-Refactoring & Fixtures Engine (High Leverage) — Completed (5/5 Tickets) 🎉
- **Status**: 🏁 100% Macro-Refactoring & Fixtures Engine Completed. All 5 tickets resolved, standards-remediated, and mechanically verified.
  - Pull Request: [PR #5 (`feat/track-6-macro-and-fixtures`)](https://github.com/satriyabajuhitam/agy-matt/pull/5)
  - Formal spec published at [`.scratch/track-6-macro-and-fixtures/spec.md`](./.scratch/track-6-macro-and-fixtures/spec.md) (All 10 User Stories fulfilled).
  - Architectural decisions locked in [`docs/adr/0005-macro-refactoring-and-state-fixtures.md`](./docs/adr/0005-macro-refactoring-and-state-fixtures.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md).
  - Task Graph Artifact: `track-6-task-graph.md` (Mermaid DAG & The Frontier).
  - Two-Axis Code Review Remediation: Resolved in Ticket 05 (`templates/scenario/factory-template.ts`).
  - Session Retrospective: `session-retro-track-6.md` (Environment audit: added template TypeScript quality checks in `scripts/internal/verify_integrity.py` and created root `CODING_STANDARDS.md` pointer).
  - Active Frontier: **Track 6 fully completed**. Ready to proceed to Track 7.
- [x] [**`01-core-codemod-engine.md`**](./.scratch/track-6-macro-and-fixtures/issues/01-core-codemod-engine.md) *(Completed)*: Standalone `/codemod` skill (`skills/codemod/SKILL.md`), executable CLI runner (`scripts/codemod.sh`) with 3-step auto-rollback gate, transformer templates (`templates/codemod/ts-morph-transformer.ts` and `templates/codemod/native-ts-transformer.ts`), and 11 unit tests in `tests/test_codemod.py`.
- [x] [**`02-dual-mode-scenario-engine.md`**](./.scratch/track-6-macro-and-fixtures/issues/02-dual-mode-scenario-engine.md) *(Completed)*: Standalone `/scenario` skill (`skills/scenario/SKILL.md`), type-safe factory blueprint (`templates/scenario/factory-template.ts`) supporting Mode `--memory` and Mode `--db`, deterministic sequence counters, multi-entity scenario composer (`createScenario`), and 9 unit tests in `tests/test_scenario.py`.
- [x] [**`03-flow-harmonization.md`**](./.scratch/track-6-macro-and-fixtures/issues/03-flow-harmonization.md) *(Completed)*: Main-Flow Harmonization & Master Router Integration. Integrated `/codemod` into `skills/to-tickets/SKILL.md` (caller migration under Expand-Contract) and `skills/improve-codebase-architecture/SKILL.md` (caller updates on deep interface changes); integrated `/scenario` into `skills/prototype/SKILL.md` (in-memory mock domain models) and `skills/tdd/SKILL.md` (type-safe factory imports in TDD Red Phase); synchronized `skills/ask-matt/SKILL.md` (24 skills) and `skills/ask-matt/references/PHASE-BOUNDARIES.md` with strict Recommend-and-Stop boundaries. Verified with 152 unit tests, 32 behavioral tests, and 257 clean markdown links.
- [x] [**`04-verification-and-integrity.md`**](./.scratch/track-6-macro-and-fixtures/issues/04-verification-and-integrity.md) *(Completed)*: Registered `codemod` and `scenario` in `plugin.json` (`skills` array and `suggestedPrompts`), authored end-to-end integration test suite `tests/test_macro_fixtures_integration.py` (verifying scenario generation, codemod transformation, typecheck pass, and auto-rollback gate restoration), updated mechanical integrity validator `scripts/internal/verify_integrity.py` with `skills` manifest validation, and verified 100% clean status across all 24 skills, 7 subagents, 159 unit tests, 32 behavioral tests, and 257 internal links via `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`05-factory-template-type-safety-and-hygiene.md`**](./.scratch/track-6-macro-and-fixtures/issues/05-factory-template-type-safety-and-hygiene.md) *(Completed)*: Standards remediation in `templates/scenario/factory-template.ts`: eliminated double-casting (`as unknown as TInput` & `as unknown as TModel`) via generic constraints and `defaultMapToInput`, replaced blind assertions in `createScenario` with precise function overloads and runtime narrowing, and pruned unreferenced `DeepPartial<T>` (Fowler Smell #9). 162 unit tests and 32 behavioral tests passing.

### Track 7: Semantic Defense-in-Depth & Pre-PR Security Gate — Completed (4/4 Tickets) 🎉
- **Status**: 🏁 100% Semantic Defense-in-Depth & Pre-PR Security Gate Completed, Reviewed, Audited & Published. All 4 tickets resolved and mechanically verified.
  - Pull Request: [PR #6 (`feat/track-7-security-audit`)](https://github.com/satriyabajuhitam/agy-matt/pull/6)
  - Formal spec published at [`.scratch/track-7-security-audit/spec.md`](./.scratch/track-7-security-audit/spec.md) (All 10 User Stories defined and fulfilled).
  - Architectural decisions locked in [`docs/adr/0006-semantic-defense-in-depth-and-pre-pr-security-gate.md`](./docs/adr/0006-semantic-defense-in-depth-and-pre-pr-security-gate.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md) (`Semantic Security Audit`, `Trigger H`, `Tenancy Isolation Invariant`).
  - Task Graph Artifact: `track-7-task-graph.md` (Mermaid DAG & The Frontier).
  - Two-Axis Code Review: [`.scratch/track-7-security-audit/code-review.md`](./.scratch/track-7-security-audit/code-review.md) (**PASS** / **CONFORMANT**).
  - Active Frontier: **Track 7 fully completed and PR #6 published**. Ready for merge into `main` and proceeding to Track 8 (Agent Prompting & Swarm UX Ergonomics).
- [x] [**`01-security-auditor-agent.md`**](./.scratch/track-7-security-audit/issues/01-security-auditor-agent.md) *(Completed)*: Dedicated subagent `agents/security-auditor.md` with 5 threat audit gates (BOLA/IDOR, unauthenticated server actions, boundary input validation, mass assignment prevention, client secret leakage), severity rubric, remediation patch diff requirement, and 5 unit tests in `tests/test_security_audit.py`.
- [x] [**`02-security-audit-skill.md`**](./.scratch/track-7-security-audit/issues/02-security-audit-skill.md) *(Completed)*: Standalone `skills/security-audit/SKILL.md` skill with structured threat matrix report template (`skills/security-audit/resources/audit-report-template.md`), CLI scoping reference (`--staged`, `--branch`, `--all`), Recommend-and-Stop operational invariant, and 6 unit tests in `tests/test_security_audit.py`.
- [x] [**`03-trigger-h-orchestration.md`**](./.scratch/track-7-security-audit/issues/03-trigger-h-orchestration.md) *(Completed)*: Pre-PR conditional gate Trigger H in `rules/subagent-orchestration.md`, `rules/AGENTS.md`, and `skills/pr/SKILL.md`, master router (`skills/ask-matt/SKILL.md`), and `PHASE-BOUNDARIES.md`. Verified with 6 unit tests in `tests/test_security_audit.py`.
- [x] [**`04-security-verification-suite.md`**](./.scratch/track-7-security-audit/issues/04-security-verification-suite.md) *(Completed)*: Comprehensive empirical unit test suite (`tests/test_security_audit.py`, 47 unit tests) verifying all 5 threat vectors, Trigger H detection, severity gates, and report parsing. Registered `security-audit` skill and `security-auditor` subagent in `plugin.json`, updated `scripts/internal/verify_integrity.py` with manifest `agents` array validation, and verified 100% CLEAN status across 25 skills, 8 subagents, 214 unit tests, and 32 behavioral tests.

### Track 8: Agent Prompting & Swarm UX Ergonomics (High Leverage) — Completed (4/4 Tickets) 🎉
- **Status**: 🏁 100% Agent Prompting & Swarm UX Ergonomics Completed, Reviewed, Audited & Published. All 4 tickets resolved and passed.
  - Pull Request: [PR #7 (`feat/track-8-prompting-and-swarm-ux`)](https://github.com/satriyabajuhitam/agy-matt/pull/7)
  - Formal spec published at [`.scratch/track-8-prompting-and-swarm-ux/spec.md`](./.scratch/track-8-prompting-and-swarm-ux/spec.md) (All 11 User Stories fulfilled).
  - Architectural decisions locked in [`docs/adr/0007-agent-prompting-discipline-and-swarm-ux-ergonomics.md`](./docs/adr/0007-agent-prompting-discipline-and-swarm-ux-ergonomics.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md) (`Ready-to-Run Starter Prompt`, `Structured Subagent Brief`, `Prompt Engineering Discipline`, `High-Signal Context Pointer`).
  - Two-Axis Code Review: [`.scratch/track-8-prompting-and-swarm-ux/code-review.md`](./.scratch/track-8-prompting-and-swarm-ux/code-review.md) (**PASS** / **CONFORMANT**).
  - Pre-PR Security Gate: [`.scratch/security/audit-track-8.md`](./.scratch/security/audit-track-8.md) (**PASSED** / **CLEAN** — 0 Critical/High findings, Gate: UNBLOCKED).
  - Active Frontier: **Track 8 fully completed and PR #7 published**. Ready for merge into `main` and proceeding to Track 4 (Phase 2 Skills Expansion).
- [x] [**`01-starter-prompt-templates.md`**](./.scratch/track-8-prompting-and-swarm-ux/issues/01-starter-prompt-templates.md) *(Completed)*: Added `## Ready-to-Run Starter Prompt` section to local and GitHub ticket templates, updated `skills/to-tickets/SKILL.md` (Step 3 & Step 5) to generate upfront prompts for ALL tickets in the Command Center, and updated `skills/implement/SKILL.md` to practice worker session hygiene and direct developers to report back to the Command Center session. Verified with 14 unit tests in `tests/test_prompt_and_swarm_ux.py`.
- [x] [**`02-structured-subagent-brief.md`**](./.scratch/track-8-prompting-and-swarm-ux/issues/02-structured-subagent-brief.md) *(Completed)*: Codified the 6-field Structured Subagent Brief contract (`<role_and_objective>`, `<context_pointers>`, `<architectural_seam>`, `<verification_gate>`, `<strict_guardrails>`, `<completion_protocol>`) in `rules/subagent-orchestration.md` (Section 3) and updated Triggers A through H. Updated `skills/implement-spec/SKILL.md` (Step 2, Step 3 dispatch example, and Step 5 `/code-review` starter prompt handoff) and `skills/implement-spec/references/WORKTREE-SWARM.md` (Section 5). Verified with 4 unit tests in `tests/test_prompt_and_swarm_ux.py`.
- [x] [**`03-prompt-engineering-discipline.md`**](./.scratch/track-8-prompting-and-swarm-ux/issues/03-prompt-engineering-discipline.md) *(Completed)*: Authored dedicated modular rule `rules/prompt-engineering-discipline.md` establishing semantic XML delimiters, positive behavioral steering, context-load budgeting, and chain-of-thought sequencing. Included dynamically in `rules/AGENTS.md` via Master Composer. Added Section 7 ("Prompt Engineering for Agents & Subagents") to `skills/writing-for-agents/SKILL.md` with session architecture, brief schemas, and patterns/anti-patterns. Verified with 12 unit tests in `tests/test_prompt_and_swarm_ux.py`.
- [x] [**`04-verification-and-integrity.md`**](./.scratch/track-8-prompting-and-swarm-ux/issues/04-verification-and-integrity.md) *(Completed)*: Extended `scripts/internal/verify_integrity.py` with `validate_ticket_templates` and `validate_rules` methods, integrated starter prompt and rules checks into `run_integrity_check`, authored comprehensive regression tests in `tests/test_prompt_and_swarm_ux.py` (22/22 unit tests passing), and verified 100% CLEAN status across all 25 skills, 8 subagents, 7 rules, 236 unit tests, and 32 behavioral tests via `./scripts/verify-plugin-integrity.sh --run-tests`.

### Track 4: Phase 2 Skills Expansion (Community & Pedagogical Skills)
- **Status**: ⏳ Queued — Follows Track 8.
- [ ] **`to-questionnaire`**: Targeted questionnaires and structured interview forms when blocked on external human domain knowledge.
- [ ] **`wait-what`**: Mid-conversation jargon, concept, and mental model decoder for unfamiliar codebases and deep abstractions.
- [ ] **`teach`**: Multi-session pedagogical workspace guide for interactive codebase onboarding and architecture walkthroughs.

### Track 9: Catalog Integrity Evals, Anti-Rationalization & Autonomous Quality Gates (Architectural Leap) — Completed (4/4 Tickets) 🎉
- **Status**: 🏁 100% Catalog Integrity Evals, Anti-Rationalization & Autonomous Quality Gates Completed & Verified. All 4 tickets resolved, reviewed, and published.
  - Pull Request: [PR #8 (`feat/track-9-integrity-evals`)](https://github.com/satriyabajuhitam/agy-matt/pull/8)
  - Formal spec published at [`.scratch/track-9-integrity-evals/spec.md`](./.scratch/track-9-integrity-evals/spec.md) (All 12 User Stories fulfilled).
  - Two-Axis Code Review: `track-9-code-review.md` artifact (Standards: **PASS** / Spec: **CONFORMANT**).
  - Session Retrospective: `track-9-retro.md` (4 environment enhancements C1-C4 applied and verified: unbounded network call validator in `verify_integrity.py`, shell script resilience standards in `CODING_STANDARDS.md`, `ARCHITECTURE.md` directory layout synchronization, and `BypassSandbox: true` subagent brief directive).
  - Manifest Sync: Completed in [`aff9c7a`](https://github.com/satriyabajuhitam/agy-matt/commit/aff9c7a) (25 skills & 8 agents registered, completeness checks enforced).
  - Architectural decisions locked in [`docs/adr/0008-zero-dependency-lexical-routing-evaluator-and-collision-gate.md`](./docs/adr/0008-zero-dependency-lexical-routing-evaluator-and-collision-gate.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md) (`Lexical Routing Evaluator`, `Pairwise Owner Assertion`, `Collision Gate`, `Skill Case Evaluation Suite`, `Pre-Release Fan-Out Gate`, `WebFetch Research Cache Hook`).
  - Active Frontier: **Track 9 fully completed and PR #8 published**. Ready for merge into `main` and proceeding to Track 4 (Phase 2 Skills Expansion).
- [x] [**`01-routing-evaluator-and-collision-gate.md`**](./.scratch/track-9-integrity-evals/issues/01-routing-evaluator-and-collision-gate.md) *(Completed)*: Zero-dependency Python 3 lexical routing evaluator (`scripts/internal/verify_routing.py`) with 2x name token weighting, suffix stemmer, pairwise owner assertions, collision matrix gate, 25 declarative eval cases (`evals/cases/*.json`), default execution with `--skip-routing` in `verify-plugin-integrity.sh`, and 10 unit tests in `tests/test_routing_evaluator.py`. 100% Rank-1 positive routing (75/75), 100% negative assertions (25/25), 0 description collisions, 248 unit tests and 32 behavioral tests passing.
- [x] [**`02-skill-anatomy-hardening.md`**](./.scratch/track-9-integrity-evals/issues/02-skill-anatomy-hardening.md) *(Completed)*: Embedded localized `## Common Rationalizations` and `## Red Flags` tables directly inside core operational skills (`skills/tdd`, `skills/implement`, `skills/code-review`, `skills/diagnosing-bugs`) rebuffing shortcuts and model degradation, and enhanced `scripts/internal/verify_integrity.py` with trigger phrase validation (`\buse (this )?when\b|\buse (before|after|during)\b`) across all 25 skills and core section enforcement. Verified with 69/69 integrity unit tests, 256/256 total unit tests, and 0 collision / 100% routing accuracy via `./scripts/verify-plugin-integrity.sh`.
- [x] [**`03-declarative-quality-gates.md`**](./.scratch/track-9-integrity-evals/issues/03-declarative-quality-gates.md) *(Completed)*: Authored standardized declarative quality templates `templates/CONSTRAINTS.md` (floor rules, numerical thresholds table, and expiring exceptions table with ISO-8601 dates) and `templates/definition-of-done.md` (unambiguous checklist across all 5 SDLC phases). Upgraded `scripts/internal/adaptive_gate.py` with `parse_constraints` and `load_constraints` to extract and execute numerical threshold commands under Tier 2 declarative resolution and reject expired exceptions on agent termination. Enhanced `scripts/internal/verify_integrity.py` with `validate_constraints_template` and `validate_definition_of_done_template` registered in `CORE_TEMPLATE_ASSETS`. Verified with 6 unit tests in `tests/test_adaptive_gate.py`, 256/256 total unit tests, 32 behavioral tests, and 100% clean verification via `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`04-pre-release-gate-and-research-cache.md`**](./.scratch/track-9-integrity-evals/issues/04-pre-release-gate-and-research-cache.md) *(Completed)*: Upgraded `skills/pr/SKILL.md` with Pre-Release Fan-Out Gate (`/ship` pattern) synthesizing parallel 1-turn dispatches (`code-reviewer` + `security-auditor`) into unified `## Ship Decision: GO | NO-GO` with mandatory Rollback Plan (trigger conditions, rollback procedure, estimated RTO). Authored executable `hooks/research-cache.sh` with SHA-256 URL hashing and HTTP 304 conditional revalidation (`curl -I --header "If-None-Match: <etag>"`) exiting with code 2 to stream cached bodies on 304 and fallback on modification. Registered `PreToolUse` web caching hook in `hooks.json`, enhanced `scripts/internal/verify_integrity.py` with hook scripts validation (`validate_hook_scripts`), and added 16 behavioral integration tests in `tests/test_research_cache.sh`. 262 unit tests, 48 behavioral tests, and 100% clean verification passed.

### Track 10: Empirical Decision Gates, Anti-Slop Discipline & Adversarial Interrogation (High Leverage) — Completed (7/7 Tickets) 🎉
- **Status**: 🏁 100% Empirical Decision Gates, Anti-Slop Discipline & Adversarial Interrogation Completed & Verified. All 7 tickets resolved and mechanically verified.
  - Pull Request: [PR #9 (`feat/track-10-empirical-gates`)](https://github.com/satriyabajuhitam/agy-matt/pull/9)
  - Formal spec published at [`.scratch/track-10-empirical-gates/spec.md`](./.scratch/track-10-empirical-gates/spec.md) (All 12 User Stories fulfilled).
  - Architectural decisions locked in [`docs/adr/0009-empirical-gates-and-behavioral-hardening.md`](./docs/adr/0009-empirical-gates-and-behavioral-hardening.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md) (`Empirical Question Gate`, `Clean Comment Discipline`, `Attack the Premise Circuit Breaker`, `Subtract-Before-Add Step`, `Adversarial Interrogation Protocol`).
  - Two-Axis Code Review: Remediated and verified (Standards: **PASS** / Spec: **CONFORMANT**).
  - Pre-PR Security Gate: [`.scratch/security/audit-track-10.md`](./.scratch/security/audit-track-10.md) (**PASSED** / **CLEAN** — 0 Critical/High findings, Gate: **UNBLOCKED**).
  - Active Frontier: **Track 10 fully completed and PR #9 published**. Ready for merge into `main` and proceeding to Track 4 (Phase 2 Skills Expansion).
- [x] [**`01-empirical-question-gate.md`**](./.scratch/track-10-empirical-gates/issues/01-empirical-question-gate.md) *(Completed)*: Codified Section 7 ("Empirical Question Classification Invariant") in `rules/gemini-behavior-guardrails.md` and summarized in `rules/AGENTS.md`, added Step 2 Empirical Classification Gate to `skills/grilling/SKILL.md`, and added Empirical Gate Pre-Flight check, rationalization, and red flags to `skills/implement/SKILL.md`. Verified with 4 unit tests in `tests/test_empirical_gates.py`.
- [x] [**`02-attack-the-premise-breaker.md`**](./.scratch/track-10-empirical-gates/issues/02-attack-the-premise-breaker.md) *(Completed)*: Codified the Attack the Premise Circuit Breaker in `skills/diagnosing-bugs/SKILL.md` (flowchart, Phase 2 premise examination, Phase 3 2-failure circuit breaker prohibiting 3rd patch, `<shared_premise>` and `<falsification_test>` schema, Phase 5 execution cycle, Common Rationalizations, and Red Flags), updated `agents/bug-diagnoser.md` system prompt and Phase 3/4 lifecycle, and updated `rules/subagent-orchestration.md` Trigger C. Verified with 3 unit tests in `tests/test_empirical_gates.py` (10/10 total), 272 unit tests, 48 behavioral tests, and 100% clean verification via `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`03-clean-comment-discipline.md`**](./.scratch/track-10-empirical-gates/issues/03-clean-comment-discipline.md) *(Completed)*: Codified Clean Comment Discipline (Fowler Smell #13: Obvious Comments) in Section 6 of `rules/typescript-standards.md`, updated `skills/code-review/resources/fowler-smells.md` with Smell #13 catalog entry, detection criteria, and clean examples, and updated `agents/code-reviewer.md` Axis A rubric with mandatory syntax-repetition inspection. Verified with 3 unit tests in `tests/test_empirical_gates.py` (10/10 total) and two-axis `code-reviewer` audit.
- [x] [**`04-subtract-before-add-slicing.md`**](./.scratch/track-10-empirical-gates/issues/04-subtract-before-add-slicing.md) *(Completed)*: Codified the Subtract-Before-Add Step into Section 1 (Core Invariants) and Execution Runbook of `skills/to-tickets/SKILL.md` (mandating Ticket 01 `[PRUNE]` / `[SUBTRACT]` on existing module refactors to eliminate dead code and obsolete wrappers before adding new abstractions). Updated `skills/implement/SKILL.md` Step 1 with dead-code verification, zero-call-site audits, test pruning, and reduced-baseline verification (`tsc --noEmit` and green tests), reinforced with common rationalizations and red flags. Harmonized `skills/implement-spec/SKILL.md` Unified Slicing Protocol. Verified with 3 unit tests in `tests/test_empirical_gates.py` (13/13 total), two-axis code review (PASS / CONFORMANT), and 100% clean verification via `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`05-adversarial-interrogation-protocol.md`**](./.scratch/track-10-empirical-gates/issues/05-adversarial-interrogation-protocol.md) *(Completed)*: Codified the two-pass Adversarial Interrogation Protocol for Trigger E in `rules/subagent-orchestration.md` (Pass 1 concurrent generation, Pass 2 adversarial cross-critique with XML critique schema, and debate matrix compilation before `ask_question`) and summarized in `rules/AGENTS.md`. Updated `skills/codebase-design/SKILL.md` (Section 3 and Mermaid workflow) and `skills/codebase-design/references/DESIGN-IT-TWICE.md` (4-step execution workflow). Updated `agents/design-explorer.md` system prompt and lifecycle for Pass 1 proposal authoring and Pass 2 adversarial cross-critique. Verified with 5 unit tests in `tests/test_empirical_gates.py`, 275 full test suite passing, and 100% clean verification via `./scripts/verify-plugin-integrity.sh`.
- [x] [**`06-verification-and-integrity.md`**](./.scratch/track-10-empirical-gates/issues/06-verification-and-integrity.md) *(Completed)*: Extended mechanical integrity validator `scripts/internal/verify_integrity.py` with `validate_track_10_invariants` checking all 5 behavioral invariants across rules, skills, and subagents. Authored comprehensive unit test suites in `tests/test_empirical_gates.py` (24/24 unit tests covering empirical classification gate, attack the premise circuit breaker, clean comment discipline & Smell #13, subtract-before-add task graph slicing, and adversarial interrogation protocol with structured brief and debate matrix). Verified 100% clean verification across 25 skills, 8 subagents, 7 rules, 5 Track 10 invariants, 101 docs, 382 internal links, 286 unit tests, and 48 behavioral tests via `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`07-code-review-remediation.md`**](./.scratch/track-10-empirical-gates/issues/07-code-review-remediation.md) *(Completed)*: Remediated Fowler Smell #13 (purged 32 redundant "What-comments" across `tests/test_empirical_gates.py`) and Fowler Smell #2 (extracted reusable parameterized mock workspace generator `_setup_mock_workspace`), verified 24/24 unit tests, 286 regression tests, 48 behavioral tests, and achieved 100% clean two-axis code review (Standards: **PASS** / Spec: **CONFORMANT**).

### Track 11: Clean Standalone Plugin Distribution as Canonical Default (ADR 0012) — Completed (5/5 Tickets) 🎉
- **Status**: 🏁 100% Clean Standalone Plugin Distribution Completed & Verified. All 5 tickets resolved, verified, and locked.
  - Pull Request: [PR #13 (`feat/adr-0011-workspace-plugin-hardening`)](https://github.com/satriyabajuhitam/agy-matt/pull/13) *(Merged)*
  - Follow-up Pull Request: [PR #14 (`feat/retro-comment-linter-and-pr-sync`)](https://github.com/satriyabajuhitam/agy-matt/pull/14)
  - Architectural decisions locked in [`docs/adr/0012-clean-standalone-plugin-distribution.md`](./docs/adr/0012-clean-standalone-plugin-distribution.md).
  - Issue tracker: [`.scratch/track-11-clean-distribution/issues/`](./.scratch/track-11-clean-distribution/issues/).
  - Downstream verification: Verified physical standalone deployment in `/srv/agy-workspaces/okara` with `--verify` and Antigravity Language Server RPC (`GetAllPlugins` returning 25 skills, 8 agents, 7 rules active, `disabled: false`).
  - Session Retrospective: `session-retro-track-11.md` artifact (Applied C1: Shell obvious comment linter in `verify_integrity.py` and C2: Upstream base sync in `skills/pr/SKILL.md`).
  - Active Frontier: **Track 11 fully completed (PR #13 merged, PR #14 published)**. Ready for merge into `main` and proceeding to Track 4 (Phase 2 Skills Expansion).
- [x] [**`01-tdd-red-harness-adaptation.md`**](./.scratch/track-11-clean-distribution/issues/01-tdd-red-harness-adaptation.md) *(Completed - TDD RED Locked)*: Adapted behavioral test harness in `tests/test_enable_in_project.sh` to encode ADR 0012 Clean Standalone Copy contract (Test 4 physical directory assertion, Test 5 zero pollution in `.gitignore`, Test 14 `--dev` / `--symlink` developer flag, Test 15 `--copy` idempotency & legacy symlink cleanup). Empirically verified RED signal (18 passed, 5 failed for expected contract reasons) against unmodified `enable-in-project.sh`.
- [x] [**`02-core-clean-copy-mode.md`**](./.scratch/track-11-clean-distribution/issues/02-core-clean-copy-mode.md) *(Completed - TDD GREEN)*: Implemented clean standalone physical copy mode as authoritative default in `scripts/enable-in-project.sh` with zero `.gitignore` mutation, strict runtime bundle boundary (`plugin.json`, `hooks.json`, `skills/`, `agents/`, `rules/`, `scripts/`, `hooks/`, `templates/`, `README.md`), authoring artifacts exclusion, developer `--dev`/`--symlink` flag, and healthy physical directory diagnostic verification. All 27 behavioral tests in `tests/test_enable_in_project.sh` turn GREEN.
- [x] [**`03-package-bundle-builder.md`**](./.scratch/track-11-clean-distribution/issues/03-package-bundle-builder.md) *(Completed - TDD GREEN)*: Implemented zero-dependency distribution packager `scripts/package-bundle.sh` (0755, bash shebang, <200ms runtime, summary metrics) creating clean standalone archive `dist/agy-matt.tar.gz` and `dist/agy-matt.tar.gz.sha256` strictly filtering out dev artifacts. Ignored `dist/` in `.gitignore`. Verified with 18/18 behavioral tests in `tests/test_package_bundle.sh` and integrated into `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`04-zero-dependency-remote-installer.md`**](./.scratch/track-11-clean-distribution/issues/04-zero-dependency-remote-installer.md) *(Completed - TDD GREEN)*: Implemented zero-dependency remote installer `scripts/install.sh` (0755, bash shebang, dual-strategy download: release tarball `agy-matt.tar.gz` + GitHub branch source archive fallback) with strictly bounded network timeouts (`--connect-timeout 10 --max-time 120` on curl, `--timeout 120` on wget), zero `.gitignore` mutation, automatic legacy symlink/skills/plugins.json cleanups, and safe target path normalization. Enhanced `scripts/internal/verify_integrity.py` to handle heredoc blocks and error strings without false matches. Verified with 20/20 behavioral tests in `tests/test_install.sh` and integrated into `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`05-full-e2e-verification-and-state-sync.md`**](./.scratch/track-11-clean-distribution/issues/05-full-e2e-verification-and-state-sync.md) *(Completed)*: Full end-to-end integration verification, mechanical integrity suite, and documentation sync. Ran `./scripts/verify-plugin-integrity.sh --run-tests` with 100% clean passes across 25 skills, 8 agents, 1 manifest, 1 hooks, 7 rules, 5 Track 10 invariants, 104 docs, 400 internal links, 300 collision pairs (0 collisions), 75/75 positive routing cases (100%), 289 Python unit tests, and 105 behavioral tests (394 total tests passing). Deployed clean standalone copy to `/srv/agy-workspaces/okara`, verified healthy physical directory via `--verify`, and confirmed Antigravity LS RPC discovery (`disabled: false`, 25 skills, 8 agents, 7 rules).

### Track 13: Single-Ticket Micro-Swarm Execution Engine (ADR 0014) — Completed (5/5 Tickets) 🎉
- **Status**: 🏁 100% Single-Ticket Micro-Swarm Execution Engine Completed, Verified & PR Published. All 5 tickets resolved, reviewed, and published.
  - Pull Request: [PR #16 (`feat/track-13-micro-swarm`)](https://github.com/satriyabajuhitam/agy-matt/pull/16)
  - Formal spec published at [`.scratch/implement-micro-swarm/spec.md`](./.scratch/implement-micro-swarm/spec.md) and reconciled into permanent living spec [`docs/specs/implement/spec.md`](./docs/specs/implement/spec.md) (`Domain: implement`, `Status: ready-for-agent`, 5 Requirements, 7 BDD Scenarios, 100% strict verification).
  - Architectural decisions locked in [`docs/adr/0014-single-ticket-micro-swarm-orchestration.md`](./docs/adr/0014-single-ticket-micro-swarm-orchestration.md).
  - Domain glossary updated in [`GLOSSARY.md`](./GLOSSARY.md) (`Two-Stage Micro-Swarm`, `Double-Verification Gate`, `Active Improvement Worker`, `Skeptical Reporting Protocol`, `Milestone Notification`).
  - Task Graph: 5 tracer-bullet tickets mapped with Mermaid DAG artifact and full ready-to-run starter prompts.
  - Two-Axis Code Review: `track-13-code-review.md` artifact (Standards: **PASS** / Spec: **CONFORMANT**).
  - Active Frontier: **Track 13 fully completed and PR #16 published**. Ready for merge into `main` and proceeding to downstream engineering tracks.
- [x] [**`01-prune-legacy-monolithic-instructions.md`**](./.scratch/implement-micro-swarm/issues/01-prune-legacy-monolithic-instructions.md) *(Completed)*: Pruned legacy monolithic execution instructions and subjective self-review guidance in `skills/implement/SKILL.md`, and cleaned up redundant single-agent execution wording in `rules/subagent-orchestration.md` (Anti-Monolithic Invariant and Trigger A scope). Verified with 100% clean passes across `./scripts/verify-plugin-integrity.sh` and 334/334 unit tests in `tests/`.
- [x] [**`02-core-micro-swarm-orchestration-rules.md`**](./.scratch/implement-micro-swarm/issues/02-core-micro-swarm-orchestration-rules.md) *(Completed)*: Codified Single-Ticket Micro-Swarm rules and Trigger A enhancement in `rules/subagent-orchestration.md` (Sub-Trigger A1 parallel worktrees vs Sub-Trigger A2 single-ticket micro-swarm with `Workspace: "inherit"`, Pipeline Coordinator Invariant, Skeptical Reporting Protocol with disclaimer and 3-tier verification record, Active Improvement Worker mandate, Double-Verification Gate, sparse milestone stream, and `--direct` escape hatch) and Master Composer integration in `rules/AGENTS.md`. 100% clean verification across 334 unit tests.
- [x] [**`03-implement-skill-runbook-transformation.md`**](./.scratch/implement-micro-swarm/issues/03-implement-skill-runbook-transformation.md) *(Completed)*: Transformed `skills/implement/SKILL.md` runbook establishing the Two-Stage Micro-Swarm loop as the authoritative standard single-ticket workflow. Encoded Pipeline Coordinator role, Step 1 pre-flight and `--direct` escape hatch, Step 2 Milestone 1 and builder subagent dispatch (`spec-implementer`, `Workspace: "inherit"`, Skeptical Reporting Protocol with 3-tier verification record), Step 3 Milestone 2 and active improvement worker dispatch (`code-reviewer`, `Workspace: "inherit"`, break-and-fix mandate), Step 4 Milestone 3 and Double-Verification Gate (`verify-build.sh` physical terminal run with exit code 0), Step 5 completion artifact & report-back hygiene, and updated rationalizations/red flags. Verified with 100% clean passes across 425 internal links, 0 collisions, 77/77 routing evals, and 334 unit tests.
- [x] [**`04-mechanical-integrity-validator.md`**](./.scratch/implement-micro-swarm/issues/04-mechanical-integrity-validator.md) *(Completed)*: Extended mechanical integrity validator `scripts/internal/verify_integrity.py` with `validate_track_13_invariants` checking all 5 micro-swarm invariants across rules and skills. Registered Track 13 validator in output summary and authored automated unit test suite `tests/test_micro_swarm.py` asserting all 5 requirements and 7 BDD scenarios across valid and invalid states. Strengthened via Stage 2 adversarial improvement worker (fixing false green on absent files, eliminating duplicate file I/O, and adding negative test coverage). Verified 100% pass rate across 360 unit tests and 8 behavioral test suites via `./scripts/verify-plugin-integrity.sh --run-tests`.
- [x] [**`05-living-spec-reconciliation-and-flow-sync.md`**](./.scratch/implement-micro-swarm/issues/05-living-spec-reconciliation-and-flow-sync.md) *(Completed)*: Reconciled `.scratch/implement-micro-swarm/spec.md` into permanent living specification `docs/specs/implement/spec.md` (5 requirements, 7 BDD scenarios, 100% strict validation, byte-identical idempotency). Enhanced `scripts/internal/verify_spec.py` with living requirements handling and `--check-coverage` auto-discovery. Synchronized master flow router `skills/ask-matt/SKILL.md` (Mermaid diagram, Section 3 Pipeline Coordinator runbook, Section 7.C ready-to-run prompt template under Zero-Click Push Invariant, and Quick-Reference matrix) and `evals/cases/implement.json` with 79/79 (100%) routing accuracy and 0 collisions. All regression and behavioral test suites passed.












