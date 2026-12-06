# Architecture Blueprint (`agy-matt`)

## 1. Executive Summary

`agy-matt` is a standalone, workspace-scoped **Google Antigravity Plugin** ([`plugin.json`](./plugin.json)) implementing Matt Pocock's engineering methodology on Python 3 stdlib + POSIX Bash with zero external runtime dependencies.

Core subsystems:
- **Skills Ecosystem (`skills/`)**: Standalone skill runbooks across 6 categories (`getting-started`, `main-flow`, `shaping`, `engineering`, `reference-skills`, `productivity-skills`), kept below Antigravity's 24 KB per-file truncation cap via progressive `references/` disclosure.
- **Dedicated Subagents (`agents/`)**: Specialized worker definitions (`spec-implementer`, `code-reviewer`, `bug-diagnoser`, `primary-researcher`, `design-explorer`, `prototype-builder`, `issue-triager`, `security-auditor`) operating in isolated Git worktrees (`Workspace: "share"`) or spike branches (`Workspace: "branch"`), reporting via `send_message`.
- **Native 1-Level Rules (`rules/`)**: [`rules/AGENTS.md`](./rules/AGENTS.md) plus `trigger: glob` language rules (`typescript-standards.md`, `python-standards.md`, `go-standards.md`, `rust-standards.md`).
- **Modular Runtime CLI (`scripts/agy_matt/`)**: Unified entrypoint [`scripts/agy-matt`](./scripts/agy-matt) backed by `cli.py`, `state.py`, `dag.py`, `phase.py`, `renderer.py`, `spawner.py`, `spec.py`, and `updater.py`, tracking state in `.scratch/<feature-slug>/state.json` and rendering `task-graph.md` unidirectionally.
- **Adaptive Lifecycle Hooks (`hooks.json`)**: Native `Stop` hook executing [`scripts/adaptive-gate.sh`](./scripts/adaptive-gate.sh) (`scripts/internal/adaptive_gate.py`) on `"model_stop"` with workspace boundary guards and `fullyIdle` worker quiescence checks.
- **Mechanical Verification (`scripts/verify-plugin-integrity.sh`)**: Runs `verify_integrity.py` (manifest, frontmatter, 9-asset parity, link integrity), `agy plugin validate --json`, `verify_routing.py` (`evals/cases/`), `verify_research.py --self-test`, `mypy --strict`, and `unittest discover`.

---

## 2. Structural Invariants

1. **Workspace-Scoped Standalone Distribution**: Installed strictly per-project under `.agents/plugins/agy-matt/` via [`scripts/install.sh`](./scripts/install.sh), [`scripts/enable-in-project.sh`](./scripts/enable-in-project.sh), [`scripts/package-bundle.sh`](./scripts/package-bundle.sh), or `.agents/plugins/agy-matt/scripts/agy-matt update`. Deploys strictly the **9 canonical runtime assets**:
   `plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `templates`.
2. **Native-First Platform Alignment ([ADR 0059](./docs/adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md))**: Relies on native Antigravity primitives (`read_file`, `edit_file`, `write_file`, `ask_question`, `generative_ui` / HTML Artifacts, `/swarm`, 1-level `rules/`) instead of redundant custom daemons or hooks.
3. **JSON-First Unidirectional State ([ADR 0054](./docs/adr/0054-json-first-unidirectional-state-and-modular-runtime.md))**: `.scratch/<feature-slug>/state.json` and ticket frontmatter (`.scratch/<feature-slug>/issues/*.md`, parsed via `[ANCHOR-RULE-01]` start-of-line anchors) are the sole sources of truth; `task-graph.md` is a derived read-only cockpit.
4. **Session-Scoped Sandbox Fallback**: Attempt sandboxed execution first; switch to `BypassSandbox: true` only upon encountering `readonly /etc/*: globs not supported`.
5. **Anti-Truncation & Read-Before-Write**: Never emit placeholder ellipsis comments or edit files without reading target lines first.

---

## 3. System Topology

```mermaid
flowchart TD
    PJ["plugin.json (Manifest & Logo)"] --> Bundle["9-Asset Runtime Bundle"]
    Bundle --> Skills["skills/ (Progressive Runbooks & References)"]
    Bundle --> Agents["agents/ (Isolated Subagents)"]
    Bundle --> Rules["rules/ (AGENTS.md + 4 Glob Language Rules)"]
    Bundle --> Hooks["hooks.json -> adaptive-gate.sh / adaptive_gate.py"]
    Bundle --> CLI["scripts/agy-matt -> scripts/agy_matt/*.py"]
    Bundle --> Templates["templates/ (CONSTRAINTS, matt-gate, HTML/CSS, handoff)"]

    CLI --> State["state.json + issues/*.md -> task-graph.md"]
    CLI --> SpecEngine["spec.py (validate, --preflight, --reconcile, drift)"]
    CLI --> Updater["updater.py (GitHub 9-asset atomic self-update)"]
    CLI --> Spawner["spawner.py (maintenance-only fallback tab spawner)"]
```

---

## 4. Core Subsystems

### 4.1 Orchestration & Subagent Swarms
- **Single-Ticket ([`/implement`](./skills/implement/SKILL.md))**: Dispatches [`spec-implementer.md`](./agents/spec-implementer.md) (`Workspace: "inherit"`), runs optional Stage 2 review, Double-Verification Gate, commits on `HEAD`, and resolves via `agy-matt resolve` (Orchestrator Mode per [`ask-matt`](./skills/ask-matt/SKILL.md)).
- **Fast-Track Lite ([`/lite`](./skills/lite/SKILL.md))**: 5-phase single-session workflow for scoped 1–3 file fixes.
- **DAG-Aware Native `/swarm` ([`swarm-dag-playbook.md`](./skills/to-tickets/references/swarm-dag-playbook.md))**: Primary engine for `>= 2` orthogonal tickets (`<= 8`-ticket soft cap), paired with [`/to-tickets`](./skills/to-tickets/SKILL.md) Dual Handoff and Single Strong Model Coordinator (`skills/ask-matt/SKILL.md`). Runs `workspace: "share"` worktrees, Worktree-Commit-Then-Land, multi-wave auto-chaining (`DAG_COMPLETE`), and Risk-Gated Lazy `@verifier` (no Turn 1 spawn; 1 `@verifier` per 2–4 `@author`; Fast Path on clean 2-ticket leaf waves).
- **Maintenance-Only Fallback ([`/implement-spawn`](./skills/implement-spawn/SKILL.md) & [`spawner.py`](./scripts/agy_matt/spawner.py))**: Frozen as a **maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features) for `> 8`-ticket sequential sidebar-tab DAGs or unattended terminal runs (`--frontier --auto`, serial `concurrency=1`).
- **`run_workflow` & Worktrees**: `run_workflow` is read-only only (permission-preset pause; `parallel()` failure cancels siblings). [`prune-worktrees.sh`](./scripts/prune-worktrees.sh) & [`setup-worktree-env.sh`](./scripts/setup-worktree-env.sh) maintain worktrees.

### 4.2 Adaptive Quality Gate & Polyglot Tooling
- **4-Tier Cascade (`scripts/internal/adaptive_gate.py`)**: Runs (1) `./scripts/verify-build.sh` / `./scripts/verify-plugin-integrity.sh`, (2) `.agents/matt-gate.json` & [`CONSTRAINTS.md`](./templates/CONSTRAINTS.md), (3) ecosystem toolchains (`tsc --noEmit`, `pytest`, `Cargo.toml`, `go.mod`), and (4) `{}` no-op on non-project workspaces.
- **Polyglot Refactoring & Fixtures**: [`codemod`](./skills/codemod/) ([`codemod.sh`](./scripts/codemod.sh)) supports TS (`ts-morph`) and Python (`LibCST`/stdlib `ast`) with 3-step auto-rollback. [`scenario`](./skills/scenario/) generates `--memory`/`--db` domain factories.
- **Visual Reports**: [`improve-codebase-architecture`](./skills/improve-codebase-architecture/) and [`prototype`](./skills/prototype/) render inline HTML via `generative_ui` / HTML Artifacts ([`report-template.html`](./templates/report-template.html), [`report-tokens.css`](./templates/report-tokens.css), [`prototype-switcher.html`](./templates/prototype-switcher.html)).

### 4.3 Review, Security & Living Specs
- **Two-Axis Review ([`/code-review`](./skills/code-review/SKILL.md))**: Dispatches [`agents/code-reviewer.md`](./agents/code-reviewer.md) across Standards (Fowler smells & typing) and Spec conformance, writing `.scratch/<feature-slug>/code-review.md`.
- **Semantic Security Audit ([`/security-audit`](./skills/security-audit/SKILL.md))**: Dispatches [`agents/security-auditor.md`](./agents/security-auditor.md) across 5 threat vectors (BOLA/IDOR, unauthenticated endpoints, boundary validation, mass assignment, secret exposure), writing `.scratch/<feature-slug>/security-audit.md`.
- **Living Spec Engine (`scripts/agy_matt/spec.py` & [`/spec-drift`](./skills/spec-drift/SKILL.md))**: Validates `.scratch/<slug>/spec.md` (gating unresolved `[⚠️ UNVERIFIED]` assumptions under `--strict`), runs `--preflight` branch/cleanliness checks, performs idempotent additive delta reconciliation into `docs/specs/<domain>/spec.md` during [`/pr`](./skills/pr/SKILL.md), and detects mechanical + semantic spec drift via `agy-matt spec drift` and read-only `/spec-drift`.

---

## 5. Authoring Repository Layout

```text
agy-matt/
├── plugin.json, hooks.json, icon.png, README.md
├── AGENTS.md, ARCHITECTURE.md, PROJECT_STATE.md, CODING_STANDARDS.md, GLOSSARY.md
├── rules/           # AGENTS.md + 4 glob-triggered language standards
├── agents/          # Specialized subagent definitions
├── skills/          # Standalone skill runbooks, references, and resources
├── templates/       # CONSTRAINTS.md, matt-gate.json, HTML/CSS templates, worker-handoff.md
├── scripts/
│   ├── agy-matt     # Unified CLI entrypoint -> scripts/agy_matt/*.py
│   ├── internal/    # Integrity, routing, research, adaptive gate & workspace validators
│   └── *.sh         # Install, package, enable, codemod, worktree & integrity wrappers
├── docs/            # adr/ (ADRs), agents/ (domain/tracker/labels), archive/, specs/
├── evals/cases/     # Routing evaluation cases & pairwise negative assertions
└── tests/           # Unit and shell behavioral test suites
```

---

## 6. Session Startup & Verification

1. Read [`PROJECT_STATE.md`](./PROJECT_STATE.md) and [`ARCHITECTURE.md`](./ARCHITECTURE.md) at Turn 1 for current state and architecture context.
2. Consult [`GLOSSARY.md`](./GLOSSARY.md), [`docs/adr/`](./docs/adr/), and [`docs/specs/`](./docs/specs/) before altering subsystems.
3. Run `./scripts/verify-plugin-integrity.sh --run-tests` to verify all integrity, native `agy plugin validate --json`, routing, `mypy --strict`, and test gates pass cleanly.
