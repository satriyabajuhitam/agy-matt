# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

This repository houses the official **Antigravity Plugin (`plugin.json`)** porting and optimizing Matt Pocock's complete 20-skill engineering methodology (Total TypeScript & AI Hero) into an autonomous, production-ready developer platform.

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

## Standalone Skills Completed (22 / 22) — 100% Milestone Reached! 🎉

### Getting Started (2)
- [`skills/setup-matt-pocock-skills/`](./skills/setup-matt-pocock-skills/): Repo scaffolding for issue trackers and domain docs.
- [`skills/ask-matt/`](./skills/ask-matt/): Master flow router and phase boundaries guide.

### Main Flow (6)
- [`skills/grill-with-docs/`](./skills/grill-with-docs/): Stateful interview orchestrator.
- [`skills/to-spec/`](./skills/to-spec/): Technical specification synthesizer with seam verification and user stories.
- [`skills/to-tickets/`](./skills/to-tickets/): Tracer-bullet DAG deconstructor with blocking edges and Mermaid visualization.
- [`skills/implement/`](./skills/implement/): Single-ticket execution engine with TDD, continuous typechecking, and code review.
- [`skills/code-review/`](./skills/code-review/): Two-axis review engine (Standards + Spec) powered by parallel isolated subagents (`agents/code-reviewer.md`).
- [`skills/retro/`](./skills/retro/): Agent environment auditor with automated check and Antigravity hook synthesis (`hooks.json`).

### Shaping (3)
- [`skills/wayfinder/`](./skills/wayfinder/): Decision-mapping engine for massive greenfield / foggy efforts with Mermaid fog DAG artifacts and research subagents.
- [`skills/prototype/`](./skills/prototype/): Throwaway spike engine settling design questions via Logic Prototypes (shareable HTML demos) or UI Prototypes (3 structural variants with floating switcher).
- [`skills/research/`](./skills/research/): Delegated background fact-finding engine tracing primary sources into cited Markdown notes with bounded subagents.

### Engineering (5)
- [`skills/improve-codebase-architecture/`](./skills/improve-codebase-architecture/): Architectural survey engine proposing deepening opportunities (turning shallow modules into deep modules) via visual Before/After HTML reports.
- [`skills/diagnosing-bugs/`](./skills/diagnosing-bugs/): Tight feedback loop for hard bugs, flakiness, and regressions with red-capable pass/fail commands and tagged probe instrumentation.
- [`skills/triage/`](./skills/triage/): Inbound issue and external PR triage engine with 5-state machine, claim verification, redundancy check, .out-of-scope/ knowledge base, and agent briefs.
- [`skills/wizard/`](./skills/wizard/): Interactive bash wizard generator for human-only steps (secrets, cloud infra, OAuth, cutovers). Features cross-platform browser opening, idempotent .env writes, and GitHub Actions secret synchronization.
- [`skills/implement-spec/`](./skills/implement-spec/): Multi-ticket task graph orchestrator driving parallel worker subagents on Git worktrees (`Workspace: "share"`).

### Reference Skills (5)
- [`skills/pr/`](./skills/pr/): Evidence-driven pull request generator with visual architecture summaries (pseudocode, trees, diffs), empirical before/after evidence, and merge danger assessments.
- [`skills/codebase-design/`](./skills/codebase-design/): Canonical vocabulary for deep modules, deletion test, 4 dependency categories, and the "Design It Twice" parallel subagent swarm pattern.
- [`skills/domain-modeling/`](./skills/domain-modeling/): Active domain vocabulary modeling and 3-gate ADR management.
- [`skills/grilling/`](./skills/grilling/): Design tree interview primitive with unblocked frontier rounds.
- [`skills/tdd/`](./skills/tdd/): Test-driven development engine driving the red-green-refactor loop with vertical slicing and seam contracts.

### Productivity Skills (1)
- [`skills/writing-for-agents/`](./skills/writing-for-agents/): Meta-engineering reference for authoring agent-consumed markdown (skills, AGENTS.md, context pointers). Covers the two loads, progressive disclosure, completion criteria, leading words, and no-op pruning.

---

## Agent skills

### Issue tracker
Issues and specifications live as Markdown files in `.scratch/<feature-slug>/`. See `docs/agents/issue-tracker.md`.

### Triage labels
Standard 5-role triage vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs
Single-context repository layout (`GLOSSARY.md` at root + `docs/adr/`). See `docs/agents/domain.md`.

