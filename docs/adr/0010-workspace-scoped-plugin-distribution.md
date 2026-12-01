# ADR 0010: Workspace-Scoped Plugin Distribution & Canonical Discovery Standard

## Status
Superseded by [ADR 0012](./0012-clean-standalone-plugin-distribution.md) and [ADR 0058](./0058-strict-workspace-scoped-github-distribution-and-isolated-self-hosting.md)

## Context
Following an architectural review of the official Google Antigravity documentation ([`https://antigravity.google/docs/plugins/`](https://antigravity.google/docs/plugins/)), two distinct plugin installation scopes were evaluated for the `agy-matt` plugin ecosystem:

1. **Workspace Level**: Saved directly into `.agents/plugins/<plugin-name>/` at the project root. Activated strictly when working within that specific project.
2. **Global Level**: Saved into `~/.gemini/config/plugins/` (or `~/.gemini/antigravity-cli/plugins/`). Activated unconditionally across all workspaces on the workstation.

`agy-matt` packages an extensive engineering suite: 25 standalone skills across 6 categories, 8 dedicated subagents, 7 strict behavioral/language rules (Total TypeScript rigor, zero `any`, Zod runtime boundary parsing, Fowler Smell #13 ban on syntax-repeating comments, vertical-slice TDD), and lifecycle event hooks (adaptive `Stop` gate and `PreToolUse` web caching).

Installing `agy-matt` globally introduces severe drawbacks:
- **Context Bloat & Token Inefficiency**: Injects 25 skill descriptions and 7 rule files into the system prompt of every conversation turn across all projects.
- **Cross-Domain Rule Intrusion & False Violations**: Total TypeScript and TDD rules are enforced inappropriately on non-TypeScript projects (e.g., Python, Go, Rust, DevOps/Terraform, shell scripts, and Markdown wikis).
- **Lifecycle Hook Pollution**: The adaptive stop gate (`adaptive-gate.sh`) executes on every session termination across all projects, adding latency and unexpected gate checks.

Additionally, our previous activation helper (`scripts/enable-in-project.sh`) removed `.agents/plugins/agy-matt` and relied on `.agents/plugins.json` with machine-specific absolute paths (`/srv/agy-workspaces/booster`), breaking team portability and diverging from Antigravity's first-class canonical discovery standard.

## Decision
We establish three binding architectural standards:

1. **Workspace-Level Plugin Invariant**:
   - `agy-matt` is formally designated as a **Workspace-Scoped Plugin by Default**.
   - Global machine-level installation (`~/.gemini/config/plugins/agy-matt`) is officially classified as an **Anti-Pattern** and prohibited in standard deployment guides.
   - `agy-matt` must only be loaded in projects that explicitly opt in.

2. **Canonical Plugin Discovery Standard**:
   - Align target project integration with the official Google Antigravity discovery root: **`.agents/plugins/agy-matt/`** at the project root.
   - Antigravity App, CLI, and IDE automatically discover, load, and namespace plugins placed in `.agents/plugins/` without requiring secondary configuration files (`plugins.json`).

3. **Dual-Strategy Plugin Activation Engine**:
   - Upgrade `scripts/enable-in-project.sh` to support two distinct onboarding modes:
     - **Local / Booster Mode (Default)**: Creates a symbolic link (`.agents/plugins/agy-matt -> /path/to/agy-matt`). Provides zero disk duplication and real-time synchronization during local development, while automatically ensuring the symlink is recorded in `.gitignore` or `.git/info/exclude` to prevent breaking teammates' environments.
     - **Team / Standalone Mode (`--submodule`)**: Executes `git submodule add <repo-url> .agents/plugins/agy-matt` for version-controlled collaborative repositories, enabling team members to clone and immediately receive `agy-matt` workflows via standard Git submodules.

## Consequences
- **Absolute Domain Isolation**: Projects outside the TypeScript/Fullstack scope remain completely untouched by `agy-matt` rules, skills, and hooks.
- **Zero Context Pollution**: System prompts in unrelated workspaces retain their full, uncompromised token budget.
- **Native Antigravity Compatibility**: Leverages Antigravity's first-class directory structure, guaranteeing full visibility in the Antigravity App Customizations tab, CLI `agy plugin list`, and IDE settings.
- **Portable Team Onboarding**: Repositories choosing team-wide adoption can safely commit Git submodules, while solo developers retain lightweight symlink options.
