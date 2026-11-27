# Retrospective Proposal Template

Render these proposals **directly in chat** (no mandatory Brain UI Artifact mirroring) to present Two-Bucket environment improvement candidates to the operator.

---

```markdown
# Session Retrospective: Environment Audit

> **Workspace Mode**: `{Consumer Mode | Authoring Mode}`  
> **Target Session**: `{session_id_or_current}`  
> **Commits Produced**: `{commit_count}`  
> **Primary Friction Areas**: `{comma_separated_friction_types}`

---

## 1. Project Environment Fixes (Ranked by Severity)

### [C1] {Title, e.g. Missing Workspace Typecheck Stop Gate}
- **Category**: `Automated Checks` | `Navigation` | `Coding Standards` | `Rules Bloat` | `Tool Economy` | `No-Ops` | `Information Access`
- **Observed Friction**: `{Describe turn where agent struggled or failed to catch an issue}`
- **Evidence**: `{Quote transcript line or terminal output}`
- **Classification**: `Mechanical (Deterministic Check)` vs `Judgement Call (Reviewer Rule)`
- **Target File**: `{.agents/hooks.json | CODING_STANDARDS.md | .agents/rules/*.md | AGENTS.md | GLOSSARY.md | project scripts/ or CI config}` *(Authoring Mode only: canonical root `rules/*.md | hooks.json | skills/** | scripts/**` — NEVER `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**`)*
- **Proposed Environment Fix**:
  ```json
  {
    "workspace-quality-gate": {
      "Stop": [
        {
          "type": "command",
          "command": "<workspace-native typecheck/test command>",
          "timeout": 60
        }
      ]
    }
  }
  ```

---

### [C2] {Title, e.g. Hidden Module Dependency}
- **Category**: `Navigation`
- **Observed Friction**: `{Agent executed 6 grep searches across wrong directories}`
- **Target File**: `AGENTS.md` | `GLOSSARY.md`
- **Proposed Environment Fix**:
  Add navigation pointer to `AGENTS.md`:
  > _"For billing entity resolvers, see `src/billing/resolvers/index.ts`."_

---

## 2. Upstream `agy-matt` Friction *(read-only triage)*

> Friction caused by bugs, gaps, or limitations in `agy-matt` itself. Local vendored bundles (`.agents/plugins/agy-matt/**`, `~/.gemini/config/plugins/agy-matt/**`) remain strictly **read-only**.
> **Opt-In Report Target**: `.scratch/retro-upstream-agy-matt.md` *(created **only** if you approve upstream triage items via `ask_question`; skipped if declined)*.

### [U1] {Upstream Symptom, e.g. Skill or Plugin Script Defect}
- **Observed Friction**: `{Describe plugin behavior or gap observed during the session}`
- **Evidence**: `{Quote error output, skill step, or command trace}`
- **Suggested Upstream Fix**: `{Describe the fix needed in the upstream agy-matt repository}`

---

## 3. No-Op Cleanup Candidates
- [ ] `{Propose deletion of any workspace rule or instruction with zero observable effect on agent behavior}`

---

## 4. Recommended Actions & Operator Approval (`ask_question`)

| Bucket | ID | Category | Target File | Remediation | Action |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Project Environment Fixes | **C1** | Automated Checks | `.agents/hooks.json` | Install `Stop` quality gate with workspace-native check | `Approve / Skip` |
| Project Environment Fixes | **C2** | Navigation | `AGENTS.md` | Add billing resolver pointer | `Approve / Skip` |
| Upstream `agy-matt` Friction | **U1** | Upstream Triage *(read-only)* | `.scratch/retro-upstream-agy-matt.md` *(opt-in)* | Capture portable upstream friction brief | `Approve / Skip` |

> [!IMPORTANT]
> No workspace files (including `.scratch/retro-upstream-agy-matt.md`) will be created or modified before your explicit `ask_question` approval, and `.agents/plugins/agy-matt/**` and `~/.gemini/config/plugins/agy-matt/**` will never be modified.
```
