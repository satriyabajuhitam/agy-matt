---
name: to-spec
description: >-
  Synthesize the current conversation and architectural decisions into an exhaustive,
  publishable technical specification. Validates testing seams, generates extensive user
  stories, and publishes to the configured issue tracker with the ready-for-agent label.
  Use when synthesizing conversation requirements into an exhaustive, publishable technical specification.
---

# To-Spec: Technical Specification Synthesizer (Antigravity Edition)

Condense the current conversation, architectural decisions, and codebase context into an unambiguous technical specification ready for multi-session execution.

Instead of synthesizing and auditing complex specifications monolithically within a single, degrading chat session, `/to-spec` transitions the primary session into a **Pipeline Coordinator** (Two-Stage Ephemeral Spec Swarm): dispatching an isolated Stage 1 Spec Drafter Worker (`TypeName: "self"`, `Role: "Spec Drafter"`, `Workspace: "inherit"`) to write the draft directly to disk at `.scratch/<feature-slug>/spec.md`, dispatching a Stage 2 Adversarial Spec Auditor with a pristine context window (0 prior tokens) using the Three-Tag Contract (`<original_task>`, `<prior_attempt>`, `<instructions>`) to stress-test seams and inject adversarial scenarios in-place, and executing a physical Double-Verification Gate before handoff to `/to-tickets`.

> **Operational Invariant: No Interview, Just Synthesis**
> When `/to-spec` is invoked, the questioning phase is finished. Do not initiate new rounds of interviewing. Synthesize decisions already established in the conversation, `GLOSSARY.md`, `docs/adr/`, existing living specifications (`docs/specs/<domain>/spec.md`), and codebase structure.

> **Operational Invariant: Pipeline Coordinator Exclusivity & Context Hygiene**
> In standard multi-requirement specification mode, the primary orchestrator operates exclusively as the **Pipeline Coordinator**. Monolithic in-session drafting of full specifications is prohibited (**Anti-Monolithic Invariant**). All synthesis and auditing are encapsulated in ephemeral subagents, keeping the primary chat session context window lean (< 15,000 tokens) and preventing Antigravity auto-compaction.

---

## When to Reach for `/to-spec`

| Context State | Correct Action |
| :--- | :--- |
| Decisions are still unresolved | Run `/grill-with-docs` first |
| Decided, but implementation fits a single session | Skip `/to-spec`, proceed directly to `/implement` |
| **Decided, and implementation spans multiple sessions** | **Run `/to-spec`, then proceed to `/to-tickets`** |
| A `/wayfinder` decision map has cleared | Run `/to-spec #<map_issue>` |

---

## The Two-Stage Ephemeral Spec Swarm Topology

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Monolithic Authoring Invariant<br/>- Preserves Lean Context Window (< 15,000 tokens)"]

    Coord -->|Stage 1: invoke_subagent| Drafter["Stage 1: Spec Drafter Worker (TypeName: 'self')<br/>- Workspace: 'inherit'<br/>- Synthesizes initial draft directly to disk (.scratch/<feature-slug>/spec.md)<br/>- Aligned with GLOSSARY.md & ADRs"]

    Drafter -->|Draft Spec on Disk & Handoff Summary| Coord

    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| Auditor["Stage 2: Adversarial Spec Auditor (TypeName: 'self')<br/>- Pristine Context Window (Three-Tag Contract)<br/>- Mandatory Physical Seam Inspection via read_file<br/>- In-Place Injection of Adversarial Scenario Quota<br/>- Mechanical Baseline Diff Check (--delta)"]

    Auditor -->|Enriched Spec on Disk & Audit Report| Coord

    Coord --> Gate["Double-Verification Gate<br/>- agy-matt spec --validate <spec> --strict<br/>- Seam File Existence Check<br/>- Bounded Output (<= 15 lines in chat)"]

    Gate --> Sync["Task Graph Cockpit Sync<br/>- If task-graph.md exists, mark Phase 2 completed<br/>- Recommend /to-tickets & Stop"]
```

---

## The 3-Tier Knowledge Context & Dual-Mode Detection

Every specification synthesized by `/to-spec` operates within the project's **3-Tier Knowledge Hierarchy**:
1. **Tier 1 (`GLOSSARY.md`)**: Domain terms and ubiquitous language.
2. **Tier 2 (`docs/adr/`)**: High-impact architectural decisions, trade-offs, and invariants.
3. **Tier 3 (`docs/specs/<domain>/spec.md`)**: Living system specifications defining permanent observable behavioral contracts.

### Dual-Mode Execution Gate
Before drafting the specification, `/to-spec` inspects the repository to automatically select the execution mode:

| Detected State | Execution Mode | Output Artifact | Canonical Template |
| :--- | :--- | :--- | :--- |
| `docs/specs/<domain>/spec.md` does **NOT** exist | **Greenfield Mode** | Baseline Living System Specification | [Living System Spec Template](./resources/living-spec-template.md) |
| `docs/specs/<domain>/spec.md` **exists** | **Brownfield Delta Mode** | Delta Specification (`--delta`) | [Delta Spec Template](./resources/delta-spec-template.md) |

- **Greenfield Mode**: Establishes a brand-new domain's behavioral baseline. Generates a comprehensive Living System Specification with Given/When/Then scenarios covering all requirements.
- **Brownfield Delta Mode**: Automatically activated when modifying an existing domain. Mandates explicit `## ADDED Requirements`, `## MODIFIED Requirements`, and `## REMOVED Requirements` sections. Enforces the **Additive Scenario Invariant**: never rewrite or omit unaffected baseline scenarios; changes are strictly isolated to the delta.

---

## Execution Runbook

### Step 1: Pre-Flight Context Verification, Dual-Mode Detection & Invocation Routing

#### 1. Pre-Flight Feature Branch Inception & Integrity Gate ([BRANCH-01], [ERR-BRANCH-DIRTY], [ERR-BRANCH-NESTED], [ERR-BRANCH-SLUG], [ERR-BRANCH-LOCK], [EDGE-BRANCH-EXISTS])
Before subagent dispatch, file creation, or branch creation, the engine MUST mechanically verify working tree cleanliness, feature slug formatting, base branch alignment, and Git lock integrity:

```bash
# Pre-Flight Feature Branch Gate
FEATURE_SLUG="${1:-}"

# 1. Feature Slug Validation Gate ([ERR-BRANCH-SLUG])
SLUG_REGEX='^[a-z0-9]+(-[a-z0-9]+)*$'
if [[ -z "$FEATURE_SLUG" || ! "$FEATURE_SLUG" =~ $SLUG_REGEX ]]; then
  echo "🛑 [ERR-BRANCH-SLUG] Malformed or empty feature slug: '${FEATURE_SLUG}'." >&2
  echo "A lowercase kebab-case slug matching '^[a-z0-9]+(-[a-z0-9]+)*$' is required (e.g. 'auth-token-refresh')." >&2
  exit 1
fi

# 2. Base Branch Alignment Gate ([ERR-BRANCH-NESTED])
CURRENT_BRANCH=$(git branch --show-current)
TARGET_BRANCH="feat/${FEATURE_SLUG}"

if [[ "$CURRENT_BRANCH" != "main" && "$CURRENT_BRANCH" != "master" && "$CURRENT_BRANCH" != "$TARGET_BRANCH" ]]; then
  echo "🛑 [ERR-BRANCH-NESTED] Active git branch '${CURRENT_BRANCH}' is an unrelated non-base branch." >&2
  echo "To prevent nested feature branching and base branch pollution, switch to 'main' or 'master' before invoking /to-spec:" >&2
  echo "  git checkout main && git pull origin main" >&2
  exit 1
fi

# 3. Working Tree Cleanliness & Domain-Doc Whitelist Gate ([ERR-BRANCH-DIRTY])
CUSTOM_DOMAIN_PATHS=()
if [[ -f "docs/agents/domain.md" ]]; then
  while IFS= read -r doc_path; do
    [[ -n "$doc_path" ]] && CUSTOM_DOMAIN_PATHS+=("$doc_path")
  done < <(tr ' \t`"'"'"'()[]' '\n' < docs/agents/domain.md | sed 's|^\./||; s/[.,;:]*$//' | grep -vE '[<>]|^https?://|^docs/specs/' | grep -E '^([A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.md/?$|^docs/([A-Za-z0-9_.-]+/)+$' | sort -u || true)
fi

is_inception_doc() {
  local p="$1"
  case "$p" in
    GLOSSARY.md|GLOSSARY-MAP.md|CONTEXT.md|docs/adr/*)
      return 0
      ;;
  esac
  local custom
  for custom in "${CUSTOM_DOMAIN_PATHS[@]+"${CUSTOM_DOMAIN_PATHS[@]}"}"; do
    if [[ "$custom" == */ ]]; then
      [[ "$p" == "${custom}"* ]] && return 0
    else
      [[ "$p" == "$custom" ]] && return 0
    fi
  done
  return 1
}

HAS_INCEPTION_CHANGES=0
UNSTAGED_INCEPTION_DOCS=()
DIRTY_NON_DOCS=()
while IFS= read -r status_line; do
  [[ -z "$status_line" ]] && continue
  xy="${status_line:0:2}"
  raw_path="${status_line:3}"
  if [[ "$xy" == *R* || "$xy" == *C* ]] && [[ "$raw_path" == *" -> "* ]]; then
    old_path="${raw_path%% -> *}"
    new_path="${raw_path#* -> }"
    old_path="${old_path#\"}" ; old_path="${old_path%\"}"
    new_path="${new_path#\"}" ; new_path="${new_path%\"}"
    if is_inception_doc "$old_path" && is_inception_doc "$new_path"; then
      HAS_INCEPTION_CHANGES=1
      [[ "${xy:1:1}" != " " ]] && UNSTAGED_INCEPTION_DOCS+=("$new_path")
    else
      DIRTY_NON_DOCS+=("$raw_path")
    fi
  else
    clean_path="${raw_path#\"}" ; clean_path="${clean_path%\"}"
    if is_inception_doc "$clean_path"; then
      HAS_INCEPTION_CHANGES=1
      if [[ "$xy" == "??" || "${xy:1:1}" != " " ]]; then
        UNSTAGED_INCEPTION_DOCS+=("$clean_path")
      fi
    else
      DIRTY_NON_DOCS+=("$clean_path")
    fi
  fi
done < <(git status --porcelain -uall)

if [[ ${#DIRTY_NON_DOCS[@]} -gt 0 ]]; then
  echo "🛑 [ERR-BRANCH-DIRTY] Uncommitted non-inception modifications detected in working tree." >&2
  echo "Please commit or stash changes before invoking /to-spec:" >&2
  echo "  git stash push -m 'wip: pre-/to-spec stash'" >&2
  exit 1
fi

# 4. Feature Branch Inception, Lock Contention & Idempotent Checkout Gate ([BRANCH-01], [ERR-BRANCH-LOCK], [EDGE-BRANCH-EXISTS])
GIT_DIR="$(git rev-parse --git-dir 2>/dev/null || echo '.git')"
if [[ -f "${GIT_DIR}/index.lock" || -f "${GIT_DIR}/HEAD.lock" || -f "${GIT_DIR}/refs/heads/${TARGET_BRANCH}.lock" ]]; then
  echo "🛑 [ERR-BRANCH-LOCK] Git lock contention detected in '${GIT_DIR}'." >&2
  echo "A stale lockfile (.git/index.lock, .git/HEAD.lock, or ref lock) is present, preventing branch inception." >&2
  echo "Please verify no other git process is running, resolve lock contention or filesystem permissions, and re-run:" >&2
  echo "  rm -f \"${GIT_DIR}/index.lock\" \"${GIT_DIR}/HEAD.lock\" \"${GIT_DIR}/refs/heads/${TARGET_BRANCH}.lock\"" >&2
  exit 1
fi

if [[ "$CURRENT_BRANCH" != "$TARGET_BRANCH" ]]; then
  if git show-ref --verify --quiet "refs/heads/${TARGET_BRANCH}"; then
    if ! GIT_OUTPUT=$(git checkout "$TARGET_BRANCH" 2>&1); then
      echo "🛑 [ERR-BRANCH-LOCK] Failed to checkout branch '${TARGET_BRANCH}': ${GIT_OUTPUT}" >&2
      echo "Git lock contention or filesystem permissions error detected during branch checkout." >&2
      echo "Please resolve lock contention or filesystem permissions and re-run:" >&2
      echo "  rm -f \"${GIT_DIR}/index.lock\" \"${GIT_DIR}/HEAD.lock\" \"${GIT_DIR}/refs/heads/${TARGET_BRANCH}.lock\"" >&2
      echo "  chmod -R u+w \"${GIT_DIR}\"" >&2
      exit 1
    fi
    echo "ℹ️ [EDGE-BRANCH-EXISTS] Checked out existing feature branch '${TARGET_BRANCH}'."
  elif REMOTE_REF=$(git for-each-ref --format='%(refname:short)' "refs/remotes/origin/${TARGET_BRANCH}" "refs/remotes/*/${TARGET_BRANCH}" 2>/dev/null | head -n 1) && [[ -n "$REMOTE_REF" ]]; then
    if ! GIT_OUTPUT=$(git checkout "$TARGET_BRANCH" 2>&1) && ! GIT_OUTPUT=$(git checkout --track "$REMOTE_REF" 2>&1); then
      echo "🛑 [ERR-BRANCH-LOCK] Failed to checkout remote branch '${TARGET_BRANCH}' tracking '${REMOTE_REF}': ${GIT_OUTPUT}" >&2
      echo "Git lock contention or filesystem permissions error detected during branch checkout." >&2
      echo "Please resolve lock contention or filesystem permissions and re-run:" >&2
      echo "  rm -f \"${GIT_DIR}/index.lock\" \"${GIT_DIR}/HEAD.lock\" \"${GIT_DIR}/refs/heads/${TARGET_BRANCH}.lock\"" >&2
      echo "  chmod -R u+w \"${GIT_DIR}\"" >&2
      exit 1
    fi
    echo "ℹ️ [EDGE-BRANCH-EXISTS] Checked out existing remote feature branch '${TARGET_BRANCH}'."
  else
    if ! GIT_OUTPUT=$(git checkout -b "$TARGET_BRANCH" 2>&1); then
      echo "🛑 [ERR-BRANCH-LOCK] Failed to create branch '${TARGET_BRANCH}': ${GIT_OUTPUT}" >&2
      echo "Git lock contention or filesystem permissions error detected during branch inception." >&2
      echo "Please resolve lock contention or filesystem permissions and re-run:" >&2
      echo "  rm -f \"${GIT_DIR}/index.lock\" \"${GIT_DIR}/HEAD.lock\" \"${GIT_DIR}/refs/heads/${TARGET_BRANCH}.lock\"" >&2
      echo "  chmod -R u+w \"${GIT_DIR}\"" >&2
      exit 1
    fi
  fi
fi

# 5. Branch-First Inception Commit (strictly on feat/<feature-slug>; never on main/master)
CONFIRMED_BRANCH=$(git branch --show-current)
if [[ "$CONFIRMED_BRANCH" != "$TARGET_BRANCH" ]]; then
  echo "🛑 [ERR-BRANCH-NESTED] Refusing inception commit on '${CONFIRMED_BRANCH}'; expected '${TARGET_BRANCH}'." >&2
  exit 1
fi
if [[ "$HAS_INCEPTION_CHANGES" -eq 1 ]]; then
  if [[ ${#UNSTAGED_INCEPTION_DOCS[@]} -gt 0 ]]; then
    if ! GIT_OUTPUT=$(git add -- "${UNSTAGED_INCEPTION_DOCS[@]}" 2>&1); then
      echo "🛑 [ERR-BRANCH-LOCK] Failed to stage inception docs: ${GIT_OUTPUT}" >&2
      exit 1
    fi
  fi
  if ! git diff --cached --quiet; then
    if ! GIT_OUTPUT=$(git commit -m "docs(inception): record settled decisions from /grill-with-docs" 2>&1); then
      echo "🛑 [ERR-BRANCH-LOCK] Failed to commit inception docs: ${GIT_OUTPUT}" >&2
      exit 1
    fi
  fi
fi
```

- **Deterministic Branch Inception ([BRANCH-01])**: When invoked on `main` (or `master`), the engine validates slug, base branch, working tree cleanliness (whitelisting `GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/*`, and custom paths declared in `docs/agents/domain.md`), executes `git checkout -b feat/<feature-slug>` FIRST, and ONLY AFTER confirming `git branch --show-current == feat/<feature-slug>` stages and commits any pending inception domain documents onto `feat/<feature-slug>` so `main`/`master` NEVER receives inception commits.
- **Working Tree Cleanliness ([ERR-BRANCH-DIRTY])**: The engine checks `git status --porcelain` (with `-uall`) before switching branches or committing. If any non-inception uncommitted modifications exist (including mixed dirty trees containing both `CONTEXT.md` and code edits), the engine halts execution with exit code 1 and outputs an actionable diagnostic directing the operator to commit or stash changes before proceeding.
- **Feature Slug Validation ([ERR-BRANCH-SLUG])**: The engine validates the target feature slug against the lowercase kebab-case format matching `^[a-z0-9]+(-[a-z0-9]+)*$`. If the slug is empty, whitespace, or contains illegal characters, the engine halts execution with exit code 1 and outputs an actionable diagnostic requiring a lowercase kebab-case slug.
- **Base Branch Alignment ([ERR-BRANCH-NESTED])**: The engine checks `git branch --show-current` against authoritative base branches (`main` or `master`) or the intended target feature branch (`feat/<feature-slug>`). If the active git branch is an unrelated non-base branch, the engine halts execution with exit code 1 and outputs an actionable diagnostic preventing nested feature branching.
- **Git Lock Contention & Branch Inception ([ERR-BRANCH-LOCK])**: Before and during executing `git checkout -b feat/<feature-slug>` or `git checkout feat/<feature-slug>`, the engine checks for Git index lock contention (`.git/index.lock`, `.git/HEAD.lock`) or filesystem write permission errors. If lock contention or an IO error is detected, the engine catches the failure, halts execution with exit code 1, and emits an actionable diagnostic directing the operator to resolve lock contention or filesystem permissions.
- **Idempotent Feature Branch Checkout ([EDGE-BRANCH-EXISTS])**: If the target branch `feat/<feature-slug>` already exists locally or remotely, the engine safely executes `git checkout feat/<feature-slug>` without creating duplicate branch references or crashing, and commits any pending inception domain docs strictly onto `feat/<feature-slug>`.

#### 2. Context Verification & Dual-Mode Detection
1. Verify that issue tracker conventions exist in [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md). If missing, advise running `/setup-matt-pocock-skills`.
2. Inspect existing domain vocabulary (`GLOSSARY.md`, `GLOSSARY-MAP.md`), session context (`CONTEXT.md`), custom domain docs declared in `docs/agents/domain.md`, and relevant ADRs (`docs/adr/`). Strictly use canonical domain terms and respect architectural constraints.
3. **Execute Dual-Mode Detection**:
   - Check if `docs/specs/<domain>/spec.md` exists for the target domain.
   - If missing $\to$ Proceed in **Greenfield Mode** using [Living System Spec Template](./resources/living-spec-template.md).
   - If present $\to$ Proceed in **Brownfield Delta Mode** using [Delta Spec Template](./resources/delta-spec-template.md).
4. **Invocation Routing & Single-Turn Direct Escape Hatch (`--direct`) ([SWARM-02])**:
   - For trivial single-requirement spec updates, minor docstring corrections, or single-scenario amendments, the operator may supply `--direct` (`/to-spec --direct` or `/to-spec --delta <domain> --direct`).
   - Under `--direct`, the coordinator synthesizes the specification directly in the primary session without spawning background subagents, bypassing the two-stage swarm, and advances directly to the Double-Verification Gate (Step 4).
   - Otherwise, without `--direct`, `/to-spec` proceeds as the Two-Stage Ephemeral Spec Swarm.

### Step 2: Establish & Verify Testing Seams (Mandatory Physical Testing Seam Verification Protocol) ([SEAM-01], [SEAM-02])
Before finalizing the specification, identify and physically verify the **seams** at which the feature will be verified:
- **Prefer Existing Seams**: Utilize established architectural boundaries rather than creating artificial ones.
- **Highest Seam Possible**: Test external behavior at the highest boundary (e.g., public API, service boundary, CLI entrypoint, end-to-end integration) rather than private internals.
- **Minimal Seams**: The fewer seams across the codebase, the cleaner the architecture—ideally **one primary seam** for the feature.
- **Architectural Seam Partitioning for Parallel Slices ([SEAM-03])**: When specifying features spanning multiple user stories or requirement groups within a domain, design distinct modular interfaces and physical file seams where practical, or explicitly document execution ordering constraints so that downstream ticket deconstruction can serialize shared-file access without working tree collisions.
- *Verify with the user that the proposed seam matches architectural expectations.*

#### Mandatory Physical Testing Seam Verification Protocol
During specification auditing, the Stage 2 Adversarial Spec Auditor MUST physically inspect target codebase source files, module exports, CLI entrypoints, and test runner configurations using `read_file` to verify that declared testing seams physically exist:

1. **Physical Source File Inspection & Export Validation ([SEAM-01])**:
   - The Stage 2 Adversarial Spec Auditor physically inspects referenced source files and test suites using `read_file`.
   - The auditor confirms that target public functions, API routes, or CLI flags exist in the physical codebase.
   - If a draft references non-existent files or unexported symbols, the auditor refactors the testing seam in-place in `.scratch/<feature-slug>/spec.md` to target the actual public module boundary.

2. **Greenfield Module Contracts & Private Mocking Rejection ([SEAM-02])**:
   - **Greenfield Module Interface Contract**: If proposing a brand-new module without existing source files, the auditor verifies parent package boundaries and explicitly declares the seam as a new public interface contract requiring vertical slice scaffolding in Ticket 01.
   - **Prohibition on Private Helper Mocking**: If the draft attempts to anchor a testing seam to a private internal helper or mock internal implementation details, the auditor rejects the seam as a violation and rewrites the scenario in-place to exercise the highest public boundary.

### Step 3: Two-Stage Ephemeral Spec Swarm Execution

#### 1. Transition to Pipeline Coordinator Persona ([SWARM-01])
When invoked without flags, the primary orchestrator transitions to the **Pipeline Coordinator** persona. Inline specification authoring in the primary chat session is strictly prohibited. The primary context window remains lean (< 15,000 tokens), preventing Antigravity auto-compaction and memory loss during subsequent ticket decomposition. Stage 1 Spec Drafter Worker and Stage 2 Adversarial Spec Auditor execute directly on the checked-out `feat/<feature-slug>` branch (via `Workspace: "inherit"`), preserving clean context isolation (< 15,000 tokens).

#### 2. Stage 1: Spec Drafter Worker Dispatch ([SWARM-01])
1. Dispatch Stage 1 Spec Drafter Worker via `invoke_subagent`:
   - **TypeName**: `"self"`
   - **Role**: `"Spec Drafter"`
   - **Model**: `"inherit"` (`"Model": "inherit"`, inheriting coordinator's active model)
   - **Workspace**: `"inherit"` (executing directly on checked-out `feat/<feature-slug>` branch)
   - **Prompt**: Enclose the design decisions, target domain, active glossary, ADR constraints, canonical template (Greenfield vs Brownfield Delta), and `<strict_guardrails>` explicitly mandating Session-Scoped Sandbox Fallback ([SANDBOX-01]) (attempt `BypassSandbox: false` first once per session on healthy hosts; ONLY upon observing "readonly /etc/*: globs not supported", immediately retry with `BypassSandbox: true` preserving identical `toolSummary` and switch to direct `BypassSandbox: true` for the remainder of that session) and Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]) (invoking focused atomic commands without wrapping in shell wrappers `env`, `sudo`, `eval`, or pipelines).
2. The worker synthesizes the initial specification draft directly to disk at `.scratch/<feature-slug>/spec.md`.
3. The worker reports stage completion via `send_message` with a concise summary (feature slug, mode, requirement count, proposed seams, scenario count).
4. Emits milestone notification:
   `> 📝 **Stage 1 (Spec Drafter)**: Synthesizing initial specification draft in background...`

#### 3. Stage 2: Adversarial Spec Auditor Dispatch ([SWARM-01])
1. Upon receiving Stage 1 completion, the coordinator dispatches Stage 2 Adversarial Spec Auditor as a distinct subagent via `invoke_subagent`:
   - **TypeName**: `"self"`
   - **Role**: `"Adversarial Spec Auditor"`
   - **Model**: `"inherit"` (`"Model": "inherit"`, inheriting coordinator's active model)
   - **Workspace**: `"inherit"` (executing directly on checked-out `feat/<feature-slug>` branch)
   - **Pristine Context Window**: Spawns as a brand-new subagent with a pristine context window (0 prior tokens), completely insulated from conversational history and Stage 1 tool traces.
   - **Three-Tag Worker Handoff Contract**: State is encapsulated strictly using three tags (plus `<strict_guardrails>`):
     - `<original_task>`: Feature title, target domain, and core requirements from `/grill-with-docs`.
     - `<prior_attempt>`: Spec file pointer (`.scratch/<feature-slug>/spec.md`) and Stage 1 summary.
     - `<instructions>`: Adversarial red-teaming directives:
       1. Physically inspect referenced source files and test suites using `read_file`, confirming public functions, API routes, or CLI flags exist in the physical codebase; if a draft references non-existent files or unexported symbols, refactor the testing seam in-place in `.scratch/<feature-slug>/spec.md` to target the actual public module boundary ([SEAM-01]).
       2. For greenfield modules without existing source files, verify parent package boundaries and declare the seam as a new public interface contract requiring vertical slice scaffolding in Ticket 01; reject private internal helper seams or mocking internal implementation details and rewrite the scenario in-place to exercise the highest public boundary ([SEAM-02]).
       3. Enforce Adversarial Scenario Quota ([QUOTA-01], [QUOTA-02]): verify every requirement contains at least one negative (`[ERR-xx]`) or boundary (`[EDGE-xx]`) scenario, probe across the 3 mandatory failure categories (Boundary & Schema Validation Failure, External Dependency & IO/Network Failure, State Conflicts & Concurrency/Idempotency), and if any category is missing or a requirement contains only happy-path scenarios, actively synthesize missing scenarios and inject the Given/When/Then steps directly into `.scratch/<feature-slug>/spec.md` in-place.
        4. Enforce Mechanical Baseline Diff Check ([DIFF-01], [DIFF-02]): for brownfield delta specifications (`--delta`), execute the mechanical baseline diff check against `docs/specs/<domain>/spec.md` (`agy-matt spec --diff-check .scratch/<feature-slug>/spec.md` or `.agents/plugins/agy-matt/scripts/agy-matt spec --diff-check .scratch/<feature-slug>/spec.md`). Verify that all baseline scenarios not declared in `## REMOVED Requirements` remain intact, preserving Additive Scenario Discipline ([DIFF-01]). If the delta specification draft silently omits or alters an unmentioned baseline scenario, restore the omitted baseline scenario in-place into the delta specification (`.scratch/<feature-slug>/spec.md`) and append an advisory notice in the audit report confirming mechanical restoration ([DIFF-02]).
     - `<strict_guardrails>`: Session-Scoped Sandbox Fallback ([SANDBOX-01]): attempt `BypassSandbox: false` first once per session on healthy hosts; ONLY upon observing "readonly /etc/*: globs not supported", immediately retry with `BypassSandbox: true` (preserving identical `toolSummary`) and switch to direct `BypassSandbox: true` for the remainder of that session. Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]): invoke focused atomic commands without wrapping in shell wrappers (`env`, `sudo`, `eval`) or multi-stage pipelines.
2. The auditor refines and enriches `.scratch/<feature-slug>/spec.md` directly on disk and reports audit completion via `send_message`.
3. Emits milestone notification:
   `> 🔍 **Stage 2 (Adversarial Auditor)**: Stress-testing physical seams and injecting negative scenarios...`

#### 4. Adversarial Scenario Quota & Anti-Happy-Path Enforcement ([QUOTA-01], [QUOTA-02])
The Stage 2 Adversarial Spec Auditor MUST enforce the **Adversarial Scenario Quota** across all requirements in the specification, combating model happy-path bias:

1. **Mandatory Error or Boundary Scenario per Requirement ([QUOTA-01])**:
   - GIVEN a completed specification reviewed by the Stage 2 Auditor, when evaluating each requirement group, every requirement MUST contain at least one negative scenario (`[ERR-xx]`) or boundary scenario (`[EDGE-xx]`).
   - Requirements lacking negative scenarios are rejected by the auditor for in-place enrichment. The auditor actively synthesizes explicit negative/boundary scenarios directly into the specification draft.

2. **Three-Category Failure Coverage & In-Place Injection ([QUOTA-02])**:
   - GIVEN the aggregate scenarios across the specification, when auditing failure mode distribution, the specification MUST probe at least three risk categories:
     1. **Boundary & Schema Validation Failure**: Malformed payloads, out-of-range parameters, missing required fields, type mismatches.
     2. **External Dependency & IO/Network Failure**: Timeouts, connection drops, filesystem or disk write errors, downstream service failures.
     3. **State Conflicts & Concurrency/Idempotency**: Race conditions, duplicate submissions, expired tokens/leases, concurrent mutations.
   - If any category is missing or a requirement contains only happy-path scenarios, the auditor actively synthesizes missing scenarios and injects the Given/When/Then steps directly into `.scratch/<feature-slug>/spec.md` in-place.

#### 5. Mechanical Baseline Diff Check for Brownfield Delta Specifications ([DIFF-01], [DIFF-02])
For brownfield delta specifications (`--delta`), the Stage 2 Adversarial Spec Auditor and spec engine MUST mechanically verify that all baseline scenarios from `docs/specs/<domain>/spec.md` are preserved unless explicitly declared under `## REMOVED Requirements`:

1. **Baseline Scenario Preservation on Delta Specification ([DIFF-01])**:
   - GIVEN a brownfield delta specification modifying an existing domain, when the Stage 2 auditor executes the Mechanical Baseline Diff Check against `docs/specs/<domain>/spec.md`:
   - The auditor verifies that all baseline scenarios not declared in `## REMOVED Requirements` remain intact.
   - The auditor verifies that Additive Scenario Discipline is preserved, ensuring no existing behaviors are accidentally dropped or orphaned.

2. **Detection & In-Place Restoration of Silently Dropped Scenarios ([DIFF-02])**:
   - GIVEN a delta specification draft that silently omits or alters an unmentioned baseline scenario:
   - When the Stage 2 auditor detects the scenario omission during the baseline diff check:
   - The auditor restores the omitted baseline scenario in-place into the delta specification (`.scratch/<feature-slug>/spec.md`).
   - The auditor appends an advisory notice in the audit report confirming mechanical restoration (e.g., `> [!NOTE] Mechanical Baseline Diff: Restored omitted baseline scenario '[TAG]' to requirement '...' in-place`).

#### 6. Failure Circuit Breaker & Lineage Alert ([SWARM-02])
If any subagent stage encounters unrecoverable syntax errors, timeout, or empty file generation:
- The coordinator trips the **circuit breaker** immediately, halting retries and avoiding runaway loops.
- Emits a high-priority diagnostic alert in chat with structured **failure lineage**:
  - `Input`: Specification parameters and draft path.
  - `Expected`: Valid specification draft conforming to grammar on disk.
  - `Actual`: Error condition (e.g., timeout, syntax error, or empty file).
  - `Root Cause`: Identified failure reason.

#### Specification Content Requirements (Worker Reference)

##### Mode A: Greenfield Mode (New Domain Baseline)
Follow [Living System Spec Template](./resources/living-spec-template.md) or legacy [Spec Template](./resources/spec-template.md):
- `# Spec: {Domain or System Name}`
- Metadata headers: `Domain: {domain-slug}`, `Status: ready-for-agent`.
- `## Context & Motivation`: Problem statement, business drivers, and domain scope.
- `## Requirements`: Modular requirements (`### Requirement: {Name}`) containing:
  - Exact behavioral guarantee (`The {module} MUST ...`).
  - One or more BDD scenarios (`#### Scenario: [{TAG-ID}] {Scenario Name}`).
  - Step-by-step BDD steps: `- GIVEN ...`, `- WHEN ...`, `- THEN ...`.
- User stories and testing decisions establishing public seams and prior test art.

##### Mode B: Brownfield Delta Mode (Existing Domain Modification)
Follow [Delta Spec Template](./resources/delta-spec-template.md):
- `# Spec Delta: {Feature Title}`
- Metadata headers: `Target Domain: {domain-slug}`, `Target Spec: docs/specs/{domain-slug}/spec.md`, `Status: ready-for-agent`.
- `## Context & Motivation`: Rationale for changing the living specification.
- Delta sections (at least one is required):
  - `## ADDED Requirements`: New requirements introduced by this feature, each with complete Given/When/Then scenarios.
  - `## MODIFIED Requirements`: Requirements whose guarantees or scenarios are changing. Under **Additive Scenario Merging**, unmentioned baseline scenarios are automatically preserved.
  - `## REMOVED Requirements`: Requirements deprecated or removed by this feature. Provides deprecation rationale and triggers downstream Ticket 01 `[PRUNE]`.
- **Prohibition on Omission**: Never silently delete existing scenarios. Deletions must occur explicitly via `## REMOVED Requirements`.
- **Mechanical Baseline Diff Check & In-Place Restoration ([DIFF-01], [DIFF-02])**: The Stage 2 Adversarial Spec Auditor mechanically compares delta drafts against `docs/specs/<domain>/spec.md` (`agy-matt spec --diff-check`). All baseline scenarios not declared in `## REMOVED Requirements` must remain intact under Additive Scenario Discipline ([DIFF-01]). Silently omitted baseline scenarios are restored in-place with an advisory notice ([DIFF-02]).

### Step 4: Double-Verification Gate & Specification Grammar Validation ([GATE-01])
Once the Stage 2 Adversarial Spec Auditor reports completion (or directly under `--direct`), the Pipeline Coordinator executes the physical **Double-Verification Gate** in the primary terminal:

1. **Physical Seam Existence & Interface Contract Check ([SEAM-01], [SEAM-02])**:
   - The coordinator physically verifies that existing source files declared in target testing seams exist on disk using `read_file`.
   - For greenfield modules, verifies that a public interface contract is declared and routed for vertical slice scaffolding in Ticket 01.

2. **Mechanical Strict Grammar Validation via Spec Engine ([GATE-01])**:
   - Validates the finalized specification mechanically using the zero-dependency spec engine before publishing, asserting exit code 0 (using `.agents/plugins/agy-matt/scripts/agy-matt` in consumer workspaces if `agy-matt` is not on `PATH`):
     ```bash
     agy-matt spec --validate .scratch/<feature-slug>/spec.md --strict
     ```
   - The validator strictly confirms:
     1. Valid title and metadata headers (`Domain` or `Target Domain`).
     2. Correct section headings (`ADDED`, `MODIFIED`, `REMOVED`, or `Requirements`).
     3. Strict scenario grammar (valid scenario tag `[TAG-ID]`, ordered `GIVEN`, `WHEN`, and `THEN` steps).
     4. No empty descriptions or missing scenarios.

3. **Task Graph Cockpit Synchronization ([GATE-01])**:
   - **Deterministic Scaffolding Invariant**: Note that on greenfield features prior to ticket deconstruction, `.scratch/<feature-slug>/task-graph.md` does not yet exist on disk (and cannot exist because ticket files under `issues/` are required to scaffold Stage II). The coordinator **MUST NOT** attempt to manually synthesize an empty or free-text `task-graph.md` file (which violates `[DISK-01]` and fails with `[ERR-SCAFFOLD-EMPTY]`).
   - If `.scratch/<feature-slug>/task-graph.md` already exists on disk (e.g. brownfield specification revisions or pre-existing feature tracks), the coordinator updates Stage I Phase 2 (Living / Delta Spec) in `.scratch/<feature-slug>/task-graph.md` to `✅ completed`:
     ```markdown
     | 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/<feature-slug>/spec.md` |
     ```
   - Otherwise, when `task-graph.md` does not yet exist on disk, canonical cockpit initialization and Phase 2 completion registration are deferred to and handled automatically by `/to-tickets` when the task graph cockpit is first scaffolded.
   - Preserves canonical on-disk synchronization across all workspace sessions before ticket decomposition.

### Step 5: Publish to Issue Tracker, Bounded Output & Handoff ([GATE-02])
Retrieve the configured issue tracker from [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md):

1. **GitHub Issues**:
   - Create the issue using the `gh` CLI:
     ```bash
     gh issue create --title "Spec: <Feature Name>" --body-file <spec-file> --label "ready-for-agent"
     ```

2. **Local Markdown Tracker (`.scratch/`)**:
   - Ensure `.scratch/<feature-slug>/` exists.
   - Save the specification to `.scratch/<feature-slug>/spec.md`.
   - Set metadata header: `Status: ready-for-agent`.

3. **Bounded Chat Transcript Output Invariant ([GATE-02])**:
   - The chat summary **MUST NOT dump the raw specification content** into the transcript.
   - Strictly bounds chat output to 15 lines or fewer displaying:
     1. **Requirements count**: Total modular requirements defined.
     2. **Happy vs adversarial scenario metrics**: Ratio of baseline/happy-path scenarios vs error (`[ERR-xx]`) and boundary (`[EDGE-xx]`) scenarios.
     3. **Verified physical seams**: List of concrete file paths and exports verified on disk.
   - Example bounded chat output:
     ```markdown
     ✅ Double-Verification Gate Passed: `.scratch/<feature-slug>/spec.md`
     - Domain: `<domain>` | Status: `ready-for-agent`
     - Requirements: 4 requirements verified
     - Scenarios: 10 total (6 happy-path, 4 adversarial: 2 [ERR], 2 [EDGE])
     - Physical Seams Verified: `src/domain/auth.ts`, `tests/auth.test.ts`
     - Task Graph Cockpit: Stage I Phase 2 marked ✅ completed

     Next Step: Deconstruct into tracer-bullet tickets:
     `/to-tickets .scratch/<feature-slug>/spec.md`
     ```

4. **Recommend-and-Stop Handoff ([GATE-02])**:
   - The coordinator outputs the exact copy-pasteable execution command:
     ```bash
     /to-tickets .scratch/<feature-slug>/spec.md
     ```
   - Concludes its turn without making further tool calls or initiating implementation (Recommend-and-Stop discipline).

