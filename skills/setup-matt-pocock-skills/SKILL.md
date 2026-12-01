---
name: setup-matt-pocock-skills
description: >-
  Configure a repository for Matt Pocock's engineering skills: set up its issue tracker,
  triage label vocabulary, and domain doc layout. Run once before first use of the other
  skill categories (such as main-flow, shaping, or engineering).
  Use before first use of engineering skills to configure issue trackers, triage labels, and domain docs.
disable-model-invocation: true
---

# Setup Matt Pocock's Skills (Antigravity Edition)

Scaffold the per-repository configuration that Matt Pocock's engineering skills assume:

- **Issue tracker**: Where issues live (GitHub Issues via `gh` CLI, GitLab via `glab`, or Local Markdown in `.scratch/`).
- **Triage labels**: Label vocabulary for the five canonical triage roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`).
- **Domain docs**: Where `GLOSSARY.md` and ADRs (`docs/adr/`) live, and the consumer rules for reading them.

This is an interactive runbook. Explore the repository state, present recommendations to the user, confirm choices, and generate the configuration.

---

## Process

### 1. Explore Repository State

Analyze the current repository to understand its configuration. Do not assume—verify by inspecting:

1. **Git Remote & Origin**:
   - Check `git remote -v`: Does it point to GitHub, GitLab, or is it a local repo without a remote?
2. **Existing Agent Rule Files**:
   - Check `AGENTS.md`, `GEMINI.md`, or `CLAUDE.md` at the repository root.
   - Look for an existing `## Agent skills` section.
3. **Domain Documentation**:
   - Check for `GLOSSARY.md` or `GLOSSARY-MAP.md` at the repo root.
   - Check for `docs/adr/` or `src/*/docs/adr/`.
4. **Prior Skill Configurations**:
   - Check if `docs/agents/` already exists.
   - Check if `.scratch/` exists (indicator of local markdown tracking).
5. **Installed Skills Check**:
   - Check if the `triage` skill is present or available. If not present, Section B (Triage labels) is skipped.
6. **Monorepo Signals**:
   - Check for `pnpm-workspace.yaml`, `workspaces` in `package.json`, or populated `packages/*/src/`.

---

### 2. Present Findings & Collect Decisions

Present a concise summary of findings to the user and resolve each section sequentially:

#### Section A: Issue Tracker
- **Default Posture**:
  - If a `git remote` points to GitHub $\rightarrow$ Recommend **GitHub Issues** (using `gh` CLI).
  - If a `git remote` points to GitLab $\rightarrow$ Recommend **GitLab Issues** (using `glab` CLI).
  - If no remote or preferred by user $\rightarrow$ Recommend **Local Markdown** (in `.scratch/<feature-slug>/`).
  - Other (e.g., Linear, Jira) $\rightarrow$ Ask the user for a one-paragraph workflow description.
- Record choice in `docs/agents/issue-tracker.md`. PRs as a triage surface defaults to **no**.

#### Section B: Triage Label Vocabulary
*(Skip entirely if the `triage` skill is not installed.)*
- Ask: *"Do you want to use the default triage labels? (recommended: yes)"*
- Defaults:
  - `needs-triage`: Maintainer needs to evaluate this issue.
  - `needs-info`: Waiting on reporter for more info.
  - `ready-for-agent`: Fully specified, ready for an autonomous agent.
  - `ready-for-human`: Requires human implementation.
  - `wontfix`: Will not be actioned.
- If user requests overrides, record their custom strings in `docs/agents/triage-labels.md`.

#### Section C: Domain Docs Layout
- **Single-context** (default for almost all repos):
  - Root `GLOSSARY.md` + `docs/adr/`.
- **Multi-context** (only propose if monorepo signals were detected):
  - Root `GLOSSARY-MAP.md` pointing to per-package `GLOSSARY.md` and `docs/adr/`.
- Record rules in `docs/agents/domain.md`.

---

### 3. Review & Write

#### 3.1 Update Rules File
Select the primary rules file to edit:
1. If `AGENTS.md` exists, edit it.
2. Else if `GEMINI.md` exists, edit it.
3. Else if `CLAUDE.md` exists, edit it.
4. If none exist, create `AGENTS.md`.

Insert or update the `## Agent skills` block in-place without disturbing existing content:

```markdown
## Agent skills

### Issue tracker
[one-line summary of where issues are tracked]. See `docs/agents/issue-tracker.md`.

### Triage labels
[one-line summary of label vocabulary]. See `docs/agents/triage-labels.md`.

### Domain docs
[one-line summary of layout: "single-context" or "multi-context"]. See `docs/agents/domain.md`.
```
*(Omit the `### Triage labels` sub-block if triage is not installed).*

#### 3.2 Write Documentation Files
Create the directory `docs/agents/` and write the tailored files using templates from `./resources/`:
- `docs/agents/issue-tracker.md`: From `./resources/issue-tracker-github.md`, `./resources/issue-tracker-gitlab.md`, or `./resources/issue-tracker-local.md`.
- `docs/agents/domain.md`: From `./resources/domain.md`.
- `docs/agents/triage-labels.md`: From `./resources/triage-labels.md` (only if triage is active).

#### 3.3 Bootstrap Labels (if GitHub / GitLab)
If GitHub is chosen and `gh` is authenticated, run `./scripts/setup-gh-labels.sh` or execute `gh label create` for any missing canonical labels.

---

### 4. Verification

1. Verify that `docs/agents/issue-tracker.md` and `docs/agents/domain.md` exist and are readable.
2. Verify that `AGENTS.md` (or equivalent) contains the `## Agent skills` section with accurate relative links.
3. If local tracker is chosen, verify that `.scratch/` exists with proper `.gitignore` considerations.
4. If `agy-matt` is mounted as a workspace plugin, run `.agents/plugins/agy-matt/scripts/enable-in-project.sh --verify` to validate canonical discovery and submodule initialization status (ADR 0011).
5. Report completion to the user.

