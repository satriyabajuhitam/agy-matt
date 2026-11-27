# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

This repository houses the official **Antigravity Plugin (`plugin.json`)** porting and optimizing Matt Pocock's complete 25-skill engineering methodology (Total TypeScript & AI Hero) into an autonomous, production-ready developer platform.

## Authoritative Documentation & State
- **Architectural Blueprint & Antigravity Integration**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Live Progress & Roadmap Tracker**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
- **Standalone Skills Suite**: [`skills/`](./skills/)

## Operational Invariants
1. **Decoupled Plugin Architecture**: The plugin must remain 100% standalone, fully portable, and independent of any local machine memory engine.
2. **Language Policy**: Conversational interactions with Bang Ben are conducted in Indonesian (Bahasa Indonesia). All codebase files, skill runbooks, subagent definitions, hooks, documentation, and artifacts must be authored in English.
3. **Autonomous State Tracking**: The agent MUST ALWAYS update `PROJECT_STATE.md` proactively and autonomously whenever any skill, subagent, or hook is added, modified, or completed. NEVER wait for Bang Ben to request an update.
4. **Session Startup Protocol**: On turn 1 of every new session, immediately inspect `PROJECT_STATE.md` and `ARCHITECTURE.md` to restore full context and resume work seamlessly without asking Bang Ben for reminders.
5. **Pure Plugin Layout**: This repository is a 100% standalone Antigravity Plugin (`plugin.json` + Python 3 stdlib + Bash + JSON/Markdown). There is **no `package.json`, `npm`, or `node_modules`**. All mechanical verification is executed via `./scripts/verify-plugin-integrity.sh`.
6. **Mandatory GitHub-First Release & Multi-Project Sync Protocol**: All installations and updates for `agy-matt` MUST flow exclusively through GitHub (`satriyabajuhitam/agy-matt`) so public users and local workspaces stay identical. Whenever any fix, feature, skill, subagent, script, or hook change is made in `agy-matt`, the agent MUST:
   1. Verify locally via `./scripts/verify-plugin-integrity.sh --run-tests` and targeted unit tests.
   2. Commit and **push to GitHub (`origin/main`)** before propagating updates.
   3. Update the global plugin installation from GitHub (`./scripts/install.sh --global` or `git -C ~/.gemini/config/plugins/agy-matt pull --ff-only origin main`).
   4. Scan and update **all projects** containing `.agents/plugins/agy-matt` **directly from GitHub** via `./scripts/install.sh --update-projects /srv/agy-workspaces` (or `curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- --global --update-projects <workspace-root>`) and verify each updated project with `./scripts/enable-in-project.sh <project-dir> --verify`.

## Standalone Skills Completed (25 / 25) — 100% Milestone Reached! 🎉

### Getting Started (2)
- [`skills/setup-matt-pocock-skills/`](./skills/setup-matt-pocock-skills/): Repo scaffolding for issue trackers and domain docs.
- [`skills/ask-matt/`](./skills/ask-matt/): Master flow router and phase boundaries guide.

### Main Flow (5)
- [`skills/grill-with-docs/`](./skills/grill-with-docs/): Stateful interview orchestrator.
- [`skills/to-spec/`](./skills/to-spec/): Technical specification synthesizer with seam verification and user stories.
- [`skills/to-tickets/`](./skills/to-tickets/): Tracer-bullet DAG deconstructor with blocking edges and Mermaid visualization.
- [`skills/implement/`](./skills/implement/): Single-ticket execution engine with TDD, continuous typechecking, and code review.
- [`skills/code-review/`](./skills/code-review/): Two-axis review engine (Standards + Spec) powered by parallel isolated subagents (`agents/code-reviewer.md`).

### Shaping (3)
- [`skills/wayfinder/`](./skills/wayfinder/): Decision-mapping engine for massive greenfield / foggy efforts with Mermaid fog DAG artifacts and research subagents.
- [`skills/prototype/`](./skills/prototype/): Throwaway spike engine settling design questions via Logic Prototypes (shareable HTML demos) or UI Prototypes (3 structural variants with floating switcher).
- [`skills/research/`](./skills/research/): Delegated background fact-finding engine tracing primary sources into cited Markdown notes with bounded subagents.

### Engineering (9)
- [`skills/improve-codebase-architecture/`](./skills/improve-codebase-architecture/): Architectural survey engine proposing deepening opportunities (turning shallow modules into deep modules) via visual Before/After HTML reports.
- [`skills/diagnosing-bugs/`](./skills/diagnosing-bugs/): Tight feedback loop for hard bugs, flakiness, and regressions with red-capable pass/fail commands and tagged probe instrumentation.
- [`skills/triage/`](./skills/triage/): Inbound issue and external PR triage engine with 5-state machine, claim verification, redundancy check, .out-of-scope/ knowledge base, and agent briefs.
- [`skills/wizard/`](./skills/wizard/): Interactive bash wizard generator for human-only steps (secrets, cloud infra, OAuth, cutovers). Features cross-platform browser opening, idempotent .env writes, and GitHub Actions secret synchronization.
- [`skills/implement-spawn/`](./skills/implement-spawn/): Programmatic one-way tab spawner and ticket orchestration engine for the Command Center.
- [`skills/codemod/`](./skills/codemod/): Targeted TypeScript Abstract Syntax Tree (AST) transformer (<2s execution) protected by a deterministic 3-step auto-rollback gate.
- [`skills/scenario/`](./skills/scenario/): Dual-mode, type-safe fixture and state generator synthesizing TypeScript factory functions from ORM domain models (in-memory mocks and relational DB seeders).
- [`skills/security-audit/`](./skills/security-audit/): Semantic defense-in-depth security auditor evaluating diffs and attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, boundary input validation, mass assignment, client secret leaks).
- [`skills/retro/`](./skills/retro/): On-demand agent environment auditor investigating session friction across 7 categories with deterministic workspace hook synthesis (`.agents/hooks.json`).

### Reference Skills (5)
- [`skills/pr/`](./skills/pr/): Evidence-driven pull request generator with visual architecture summaries (pseudocode, trees, diffs), empirical before/after evidence, and merge danger assessments.
- [`skills/codebase-design/`](./skills/codebase-design/): Canonical vocabulary for deep modules, deletion test, 4 dependency categories, and the "Design It Twice" parallel subagent swarm pattern.
- [`skills/domain-modeling/`](./skills/domain-modeling/): Active domain vocabulary modeling and 3-gate ADR management.
- [`skills/grilling/`](./skills/grilling/): Design tree interview primitive with unblocked frontier rounds.
- [`skills/tdd/`](./skills/tdd/): Test-driven development engine driving the red-green-refactor loop with vertical slicing and seam contracts.

### Productivity Skills (1)
- [`skills/writing-for-agents/`](./skills/writing-for-agents/): Meta-engineering reference for authoring agent-consumed markdown (skills, AGENTS.md, context pointers). Covers the two loads, progressive disclosure, completion criteria, leading words, and no-op pruning.

---

## Dedicated Subagents (`agents/` — 8 Subagents)

- **[`spec-implementer`](./agents/spec-implementer.md)**: Autonomous ticket builder operating in isolated Git worktrees (`Workspace: "share"`), enforcing vertical slice TDD and zero-error compilation.
- **[`code-reviewer`](./agents/code-reviewer.md)**: Independent 2-axis reviewer auditing Standards violations and Spec conformance side-by-side.
- **[`bug-diagnoser`](./agents/bug-diagnoser.md)**: Isolated bug reproduction and minimal feedback loop explorer.
- **[`primary-researcher`](./agents/primary-researcher.md)**: Bounded fact-finding researcher tracing technical claims to high-trust Tier 1/2 primary sources and synthesizing cited markdown notes.
- **[`design-explorer`](./agents/design-explorer.md)**: Architectural interface designer exploring deep module abstractions and contrasting trade-offs for the Design It Twice pattern.
- **[`prototype-builder`](./agents/prototype-builder.md)**: Rapid throwaway spike builder constructing Logic Prototypes (single-file HTML demos) or UI Prototypes (3 structural variants with switcher) on isolated spike branches.
- **[`issue-triager`](./agents/issue-triager.md)**: Inbound issue and external PR triage auditor evaluating claims empirically, querying `.out-of-scope/` prior art, and producing actionable agent briefs.
- **[`security-auditor`](./agents/security-auditor.md)**: Dedicated semantic security auditor evaluating staged diffs and server attack surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, schema validation, mass assignment, client secret exposure).

---

## Rules Architecture & Master Composer (`rules/` — 7 Rules)

The plugin enforces Total TypeScript rigor and Gemini behavior guardrails via the **Master Composer with Native Include Pattern** (`@[label](path)`):
- **[`rules/AGENTS.md`](./rules/AGENTS.md)**: Canonical entrypoint dynamically composing modular rules.
- **[`rules/prompt-engineering-discipline.md`](./rules/prompt-engineering-discipline.md)**: Dual-session architecture, session hygiene, anti-drift invariants, and context budget management.
- **[`rules/subagent-orchestration.md`](./rules/subagent-orchestration.md)**: 8 automatic delegation triggers (Triggers A through H) and the canonical 6-field Structured Subagent Brief contract.
- **[`rules/gemini-behavior-guardrails.md`](./rules/gemini-behavior-guardrails.md)**: Anti-truncation, read-before-write inspection, anti-sycophancy, and "recommend-and-stop" enforcement.
- **[`rules/typescript-standards.md`](./rules/typescript-standards.md)**: Zero tolerance on `any`, native inference over clutter, parse at boundaries with Zod, and strict cast bans.
- **[`rules/tdd-and-verification.md`](./rules/tdd-and-verification.md)**: Red-Green-Refactor loop at verified public seams, zero internal mocking, and terminal output as truth.
- **[`rules/architectural-principles.md`](./rules/architectural-principles.md)**: Deep modules over shallow sprawl, deletion test, domain glossary integrity, and never reopen settled plans.

---

## Agent skills

### Issue tracker
Issues and specifications live as Markdown files in `.scratch/<feature-slug>/`. See `docs/agents/issue-tracker.md`.

### Triage labels
Standard 5-role triage vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs
Single-context repository layout (`GLOSSARY.md` at root + `docs/adr/`). See `docs/agents/domain.md`.

