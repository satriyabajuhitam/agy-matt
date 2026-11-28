# agy-matt: Matt Pocock Engineering Plugin for Google Antigravity

This repository is the **authoring workspace** for the standalone **Antigravity Plugin ([`plugin.json`](./plugin.json))**, porting Matt Pocock's engineering methodology (Total TypeScript & AI Hero) into an autonomous developer platform.

## Authoritative Documentation & State
- **Architectural Blueprint & Component Catalog**: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- **Live Progress & Roadmap Tracker**: [`PROJECT_STATE.md`](./PROJECT_STATE.md)
- **Plugin Manifest**: [`plugin.json`](./plugin.json)
- **Rules Master Composer**: [`rules/AGENTS.md`](./rules/AGENTS.md)
- **Standalone Skills Suite**: [`skills/`](./skills/)

## Operational Invariants
1. **Decoupled Plugin Architecture**: The plugin must remain 100% standalone, fully portable, and independent of any local machine memory engine.
2. **Language Policy**: Conversational interactions with Bang Ben are conducted in Indonesian (Bahasa Indonesia). All codebase files, skill runbooks, subagent definitions, hooks, documentation, and artifacts must be authored in English.
3. **Autonomous State Tracking**: The agent MUST ALWAYS update `PROJECT_STATE.md` proactively and autonomously whenever any skill, subagent, or hook is added, modified, or completed. NEVER wait for Bang Ben to request an update.
4. **Session Startup Protocol**: On turn 1 of every new session, immediately inspect `PROJECT_STATE.md` and `ARCHITECTURE.md` to restore full context and resume work seamlessly without asking Bang Ben for reminders.
5. **Pure Plugin Layout**: This repository is a 100% standalone Antigravity Plugin (`plugin.json` + Python 3 stdlib + Bash + JSON/Markdown). There is **no `package.json`, `npm`, or `node_modules`**. All mechanical verification is executed via `./scripts/verify-plugin-integrity.sh`.
6. **Mandatory GitHub-First Release & Workspace-Scoped Sync Protocol**: All installations and updates for `agy-matt` MUST flow exclusively through GitHub (`satriyabajuhitam/agy-matt`) into workspace-scoped `.agents/plugins/agy-matt` bundles so public users and local workspaces stay identical. Whenever any fix, feature, skill, subagent, script, or hook change is made in `agy-matt`, the agent MUST:
   1. Verify locally via `./scripts/verify-plugin-integrity.sh --run-tests` and targeted unit tests.
   2. Commit and **push to GitHub (`origin/main`)** before propagating updates.
   3. Update individual workspace bundles directly from GitHub via `.agents/plugins/agy-matt/scripts/agy-matt update`, or scan and update **all projects** containing `.agents/plugins/agy-matt` across a workspace root via `./scripts/install.sh --update-projects /srv/agy-workspaces` (or `curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- --update-projects <workspace-root>`) and verify each updated project with `./scripts/enable-in-project.sh <project-dir> --verify`.

## Agent skills

### Issue tracker
Issues and specifications live as Markdown files in `.scratch/<feature-slug>/`. See [`docs/agents/issue-tracker.md`](./docs/agents/issue-tracker.md).

### Triage labels
Standard 5-role triage vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See [`docs/agents/triage-labels.md`](./docs/agents/triage-labels.md).

### Domain docs
Single-context repository layout (`GLOSSARY.md` at root + `docs/adr/`). See [`docs/agents/domain.md`](./docs/agents/domain.md).
