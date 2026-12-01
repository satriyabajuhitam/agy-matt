---
name: retro
description: >-
  Conduct a retrospective on a coding session to audit and improve the agent's environment.
  Analyzes session friction across 7 categories, turns mechanical mistakes into automated
  checks or lifecycle hooks, and reserves coding standards for the reviewer agent.
  Use after completing a coding session to audit environment friction and synthesize automated checks or hooks.
disable-model-invocation: true
---

# Retro: Agent Environment Auditor (Antigravity Edition)

Conduct a retrospective on a development session to improve the coding agent's **environment** for all future runs.

> **Operational Invariant: Audit the Environment, Not the Code**
> `/retro` does not review feature code (that is the role of `/code-review`). It investigates friction, dead ends, and mistakes during a session to make the agent's environment more ergonomic, deterministic, and self-correcting.

---

## When to Reach for `/retro`

- **After a high-friction session**: The agent struggled to find files, made mistakes an automated check could have prevented, or hit walls due to missing access.
- **After fixing a hard bug (`/diagnosing-bugs`)**: To determine what check, hook, or test would have prevented the bug in the first place.
- *Smooth sessions have little to teach*: Do not run `/retro` after trivial, frictionless tasks where no meaningful environment improvements exist.

---

## The Core Rule: Implementer vs. Reviewer Context Pressure

All development involves two distinct agent roles:
1. **The Implementer Agent**: Carries the highest context pressure. It reads files, writes code, experiments, and debugs.
2. **The Reviewer Agent**: Carries minimal context pressure. It only inspects a diff.

> **Crucial Rule**: Never add new coding standards to `AGENTS.md`—it inflates the context window of every single implementer session. Direct coding standards to `CODING_STANDARDS.md` or `.agents/rules/*.md` in **Consumer Mode** (or canonical root `rules/*.md` / `CODING_STANDARDS.md` only in **Authoring Mode**) where the **reviewer agent** enforces them.

---

## The 7 Audit Categories

| Category | Indicator of Friction | Remediation Action |
| :--- | :--- | :--- |
| **1. Navigation** | Agent spent multiple turns searching for a file or dependency | Add a **navigation pointer** in an existing file the agent already reads (`AGENTS.md` or `GLOSSARY.md`). |
| **2. Automated Checks** | Agent made a mechanical mistake (syntax, import shape, type error) | Create an **automated check**: compiler check, linter rule, CI check, or Antigravity Hook (`.agents/hooks.json` in Consumer Mode; canonical root `hooks.json` in Authoring Mode). |
| **3. Coding Standards** | Reviewer agent missed a nuanced design or style mistake | Add a targeted heuristic rule to `CODING_STANDARDS.md` or `.agents/rules/*.md` (Consumer Mode) / canonical root `rules/*.md` (Authoring Mode) for the reviewer. |
| **4. Rules Bloat** | `AGENTS.md` has grown large or unwieldy | Move domain rules into modular files under `.agents/rules/*.md` (or root `rules/*.md` in Authoring Mode) or into automated checks. |
| **5. Tool Economy** | Agent executed verbose tool calls flooding the context | Streamline command outputs (e.g. pipe to `jq`, limit search depths). |
| **6. No-Ops** | Instructions in rule files that never actually affect behavior | Delete the redundant prose (**Delete No-Ops**). |
| **7. Information Access** | Agent lacked visibility into logs, databases, or services | Broaden access: pipe server logs to a file, provide read-only CLI access. |

---

## Mechanical Mistakes vs. Judgement Calls

Before drafting any recommendation, classify the issue:
- **Mechanical Violations** (fixed syntax, banned API, wrong directory, missing typecheck):  
  $\rightarrow$ **Must become a deterministic check!** Propose a workspace-native Antigravity Hook (`.agents/hooks.json` `Stop` gate or `PostToolUse` script) or a linter rule. Never solve a mechanical mistake with prose rules.
- **Judgement Calls** (architectural consistency, readability, design taste):  
  $\rightarrow$ Propose a concise rule in `CODING_STANDARDS.md` or `.agents/rules/*.md` for the Reviewer agent.

---

## Execution Runbook

### Step 1: Authoring vs. Consumer Mode Detection, Boundary Guard, & Session Evidence

#### 1A. Deterministic Authoring vs. Consumer Mode Detection
Classify the active workspace deterministically **before** formulating any remediation candidates:
- Resolve canonical paths (`realpath` / symlink resolution) for `<workspace_root>` and `<workspace_root>/plugin.json`.
- **Authoring Mode** activates **if and only if**:
  1. `<workspace_root>/plugin.json` exists and is **not** a symlink resolving into `.agents/plugins/` or `~/.gemini/config/plugins/`,
  2. `<workspace_root>/plugin.json` parses cleanly as valid JSON with exact `"name": "agy-matt"`, AND
  3. canonical `<workspace_root>` is located outside `.agents/plugins/` and `~/.gemini/config/plugins/`.
- **Consumer Mode (Fail-Closed Default)** activates for **every other workspace** without exception—never throw unhandled parse errors or guess Authoring Mode:
  - Missing, malformed JSON, missing `"name"`, or unreadable (`PermissionError`) `<workspace_root>/plugin.json` $\rightarrow$ fail closed to **Consumer Mode**.
  - Symlinked `<workspace_root>/plugin.json` resolving into `.agents/plugins/agy-matt/plugin.json` or `~/.gemini/config/plugins/agy-matt/plugin.json` $\rightarrow$ fail closed to **Consumer Mode**.
  - Consumer repositories authoring an unrelated plugin (e.g., `"name": "acme-devtools"` or `"other-tool"`) alongside `.agents/plugins/agy-matt/` $\rightarrow$ fail closed to **Consumer Mode**.
  - Sessions whose `<workspace_root>` is rooted inside `.agents/plugins/agy-matt` or `~/.gemini/config/plugins/agy-matt` $\rightarrow$ fail closed to **Consumer Mode**.

**Mode-Scoped Remediation Target Maps**:
- **Consumer Mode Targets** (workspace-owned files only):
  - `AGENTS.md`, `GLOSSARY.md` (navigation pointers), `CODING_STANDARDS.md`, `.agents/rules/*.md` (reviewer standards / rules bloat extraction), `.agents/hooks.json` (workspace lifecycle hooks), project `scripts/`, and project CI/linter/typecheck configs.
  - Never target `rules/AGENTS.md`, root `hooks.json` (unless authoring an unrelated non-`agy-matt` plugin's own root manifest), or any vendored plugin directory.
- **Authoring Mode Targets** (canonical repository root sources only):
  - `rules/*.md`, `hooks.json`, `skills/**`, `scripts/**`, `CODING_STANDARDS.md`, `AGENTS.md`.
  - Installed plugin bundles must be updated strictly via the GitHub-first `.agents/plugins/agy-matt/scripts/agy-matt update` / `install.sh` (`origin/main`) workflow after committing/pushing—never via direct local edits inside plugin install paths.

#### 1B. Universal Consumer Plugin Boundary Guard (Both Modes)
- Direct mutations (`write_file`, `edit_file`, or shell edits) targeting `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**` are **strictly prohibited in BOTH Consumer Mode and Authoring Mode** (protecting dogfooding copies inside the authoring repository).
- Always resolve the canonical (`realpath`) destination path before proposing or applying any edit. Reject relative path traversals (e.g., `../.agents/plugins/agy-matt/...`) and workspace symlinks resolving inside `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**`.

#### 1C. Ingest Session Evidence
1. Read the session transcript log: `.gemini/antigravity/brain/<id>/transcript.jsonl` (or task logs).
2. Inspect the git commit history: `git log -n 5 --stat`.
3. Note where errors, repeated retries, or excessive tool turns occurred.

### Step 2: Formulate Two-Bucket Candidates in Severity Order
Synthesize candidate improvements across the 7 categories, ordered by severity (highest impact on future runs first), and separate them into two buckets:
1. **Project Environment Fixes**: Workspace-owned improvements targeting strictly the Step 1 target map for the active mode.
2. **Upstream `agy-matt` Friction** *(read-only triage)*: Friction caused by bugs, gaps, or limitations in `agy-matt` itself (never patched locally in vendor bundles).

### Step 3: Present Two-Bucket Proposals Directly in Chat
Render the proposals **directly in chat** (no mandatory Brain UI Artifact mirroring) using the [Retro Proposal Template](./resources/retro-artifact-template.md):
- Present **Project Environment Fixes** and **Upstream `agy-matt` Friction** *(read-only triage)* clearly separated.
- Clearly differentiate mechanical check proposals from prose rules and verify every target path passes the Step 1 target map and Consumer Plugin Boundary Guard.
- If proposing an Antigravity Hook in Consumer Mode, target `.agents/hooks.json` with workspace-native verification commands matching the [Hook Proposal Template](./resources/hook-proposal-template.json).

### Step 4: Explicit `ask_question` Sign-Off & Opt-In Remediation
- Modify **zero files** prior to explicit operator confirmation via `ask_question`.
- Apply only the approved **Project Environment Fixes** whose canonical paths pass the Consumer Plugin Boundary Guard.
- **Opt-In Upstream Plugin Friction Report**: Write a portable triage brief to `.scratch/retro-upstream-agy-matt.md` **strictly opt-in** and **only when** the operator explicitly approves upstream friction items via `ask_question`. Declining upstream friction items MUST NOT create or modify `.scratch/retro-upstream-agy-matt.md`.
- **IO Safety & Boundary Preservation**: If `.scratch/` is unwritable or writing fails, report an explicit IO error cleanly without leaving partial files and without mutating `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**`.
- **Authoring Mode Sync**: After applying approved canonical root edits in Authoring Mode, propagate changes to installed plugin bundles strictly via the GitHub-first `.agents/plugins/agy-matt/scripts/agy-matt update` / `install.sh` (`origin/main`) workflow.
