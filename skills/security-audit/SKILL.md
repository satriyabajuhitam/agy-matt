---
name: security-audit
description: >-
  Conduct semantic defense-in-depth security audits on staged diffs and server attack
  surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions,
  schema validation, mass assignment, and client secret exposure).
  Use when conducting semantic security audits on staged diffs and server attack surfaces.
---

# Security-Audit: Semantic Defense-in-Depth Audit Engine (Antigravity Edition)

Execute on-demand or automated pre-PR semantic security audits against full-stack TypeScript applications to detect dangerous authorization flaws, tenancy leaks, unauthenticated endpoints, and secret disclosures before code reaches production.

> **Operational Invariant: Never Blend or Rerank with Coding Standards**
> Security auditing is strictly independent of coding conventions and feature specifications. Just as in [`skills/code-review/`](../code-review/SKILL.md), security findings operate along their own dedicated defense axis. A clean coding style never excuses a critical IDOR flaw, and semantic vulnerability audits must never be diluted by stylistic feedback.

> **Operational Invariant: Recommend and Stop**
> When presenting security findings with remediation diffs or next steps, state the recommendations clearly and conclude your turn immediately. Never unilaterally apply patches, overwrite source code, or advance to pull request publication without explicit confirmation from the human developer.

---

## When to Reach for `/security-audit`

| Work State | Action |
| :--- | :--- |
| **On-Demand / Local Feature Branch** | Run `/security-audit --staged` to verify staged changes before committing. |
| **Pre-PR Attack Surface Gate (Trigger H)** | Automatically or manually run `/security-audit` (autonomously scoped against merge-base) prior to running `/pr`. |
| **Comprehensive Attack Surface Sweep** | Run `/security-audit --all` to audit all public routes, server actions, and middleware in the codebase. |
| **Post-Ticket Implementation** | Run `/security-audit` right after completing a ticket modifying authentication, persistence, or backend APIs. |
| Standard Code Style & Smell Review | Use [`skills/code-review/`](../code-review/SKILL.md) (Standards & Spec axes). |
| Hard Bug Diagnosis & Flakiness | Use [`skills/diagnosing-bugs/`](../diagnosing-bugs/SKILL.md). |

---

## The 5 Full-Stack Threat Vectors

The security engine evaluates code specifically against 5 critical vulnerabilities codified in [ADR 0006](../../docs/adr/0006-semantic-defense-in-depth-and-pre-pr-security-gate.md) and [`agents/security-auditor.md`](../../agents/security-auditor.md):

```mermaid
flowchart TD
    DIFF["Target Code Diff / Surface"] --> V1["1. Tenancy & BOLA/IDOR<br/>(Enforces tenantId / session.userId on all DB mutations)"]
    DIFF --> V2["2. Unauthenticated Server Actions<br/>(Ensures 'use server' exports authenticate caller)"]
    DIFF --> V3["3. Boundary Input Validation<br/>(Requires runtime schema parsing with Zod/Valibot)"]
    DIFF --> V4["4. Mass Assignment Prevention<br/>(Bans unvalidated object spread into ORM mutations)"]
    DIFF --> V5["5. Client Secret Exposure<br/>(Prevents private server keys from leaking into 'use client')"]
    
    V1 --> VERDICT["Synthesize Threat Matrix & Gate Verdict"]
    V2 --> VERDICT
    V3 --> VERDICT
    V4 --> VERDICT
    V5 --> VERDICT
```

1. **Tenancy & BOLA/IDOR (Broken Object Level Authorization)**:
   Every database mutation (`update`, `delete`, `upsert`, `deleteMany`, `updateMany`) and sensitive query must strictly enforce tenant isolation (`where: { tenantId }`) or authenticated user session matching (`where: { userId: session.userId }`).
2. **Unauthenticated Server Actions**:
   Exported functions in `'use server'` files or `*.action.ts` files represent public HTTP endpoints. They must authenticate the caller via session context before mutating state or accessing private domain logic.
3. **Boundary Input Validation (Parse at Boundaries)**:
   Untrusted external inputs (`req.json()`, `formData`, query parameters) must be validated with runtime schema parsers (e.g., Zod, Valibot) before ingestion. Blind type casting (`as SomeType`) is treated as an unvalidated boundary.
4. **Mass Assignment Prevention**:
   Database mutations must never directly spread unvalidated request dictionaries (`data: { ...body }`) into ORM calls. Explicit field allowlists or schema-parsed payloads are required.
5. **Client Secret Exposure**:
   Private environment variables (`STRIPE_SECRET`, database connection URLs, private keys) must never be imported into browser client bundles (`'use client'`).

### Domain B Threat Vectors: CLI, Tooling & Platform Infrastructure

When evaluating Domain B attack surfaces (CLI scripts `*.sh`, `*.py`, subprocess invocations, SQLite query logic, and temporary file operations), code is evaluated against 3 platform vulnerability categories defined in [`agents/security-auditor.md`](../../agents/security-auditor.md):

6. **Subprocess Injection & Unsafe Command Execution**:
   Calls to `subprocess.run`, `subprocess.Popen`, `os.system`, or shell execution helpers must never concatenate unescaped external input or invoke `shell=True` with formatted command strings. Safe argument vectors (`["cmd", arg]`) and `shlex.quote` are mandatory.
7. **SQLite Parameter Binding & Query Injection**:
   All SQLite queries (`sqlite3.connect().execute`, `cursor.execute`) must use parameterized placeholder bindings (`?` or `:name`) and never format or concatenate raw string variables into SQL statements.
8. **Insecure Temporary File Operations & Path Traversal**:
   Temporary files and directories must use secure, race-free standard library primitives (`tempfile.NamedTemporaryFile`, `tempfile.TemporaryDirectory`) with explicit cleanup and permissions, avoiding deprecated `tempfile.mktemp()` or predictable paths in `/tmp`. Path manipulation must validate against directory traversal (`../`).

---

## Severity Rubric & Gating Policies

Findings are categorized into four strict severity tiers:

| Severity | Impact & Vulnerability Types | Gate Policy | Action Required |
| :--- | :--- | :--- | :--- |
| **Critical** | Remote Code Execution (RCE), Direct BOLA/IDOR across tenants, Private server secret leak in client bundles. | **Blocking Gate** | Halts integration/PR. Copy-paste remediation patch diff is mandatory. |
| **High** | Unauthenticated Server Actions with state mutations, Unvalidated mass assignment in ORM mutations, Bypassed boundary validation. | **Blocking Gate** | Halts integration/PR. Copy-paste remediation patch diff is mandatory. |
| **Medium** | Missing rate limiting on sensitive routes, Excessive data exposure in API responses, Missing CSRF tokens on mutation routes. | **Advisory Gate** | Non-blocking. Automatically appended to PR `## Merge Danger (Blast Radius)`. |
| **Low** | Missing defensive HTTP security headers (CSP, HSTS), Sub-optimal CORS configurations, Defensive hardening opportunities. | **Advisory Gate** | Non-blocking. Logged as advisory notes in audit report. |

---

## Scoping Arguments & CLI Reference

When invoking `/security-audit`, developers and agents can invoke without arguments or specify diff scoping via standard flags:

```bash
# 1. Zero-argument autonomous scoping against base branch (Default on feature branch)
/security-audit

# 2. Audit currently staged git changes
/security-audit --staged

# 3. Audit all branch changes relative to a specific base branch (e.g. main)
/security-audit --branch main

# 4. Audit a specific commit range or SHA
/security-audit --range HEAD~2..HEAD

# 5. Comprehensive sweep across all attack surface files in the repository
/security-audit --all

# 6. Opt-in active remediation mode for blocking (Critical/High) vulnerabilities
/security-audit --fix
```

- **Zero-Argument Autonomous Scoping ([AUTO-02])**: When invoked without arguments on a feature branch, `/security-audit` autonomously computes the diff against the base branch (`git merge-base main HEAD`) and evaluates the changes against the 5 full-stack threat vectors without prompting for scoping flags. If invoked on `main`/default branch without staged changes, it audits the working tree diff against `HEAD`.
- `--fix`: Authorizes the coordinator to dispatch an Ephemeral Remediation Worker in `Workspace: "inherit"` to apply verified in-place patches and regression tests for blocking Critical or High vulnerabilities ([REMD-01], [REMD-02]).
- `--staged`: Limits audit scope to changes staged in the git index (`git diff --staged`).
- `--branch <base>`: Audits all commits and working diff on the active branch compared to the merge-base of `<base>`.
- `--all`: Sweeps all attack surface paths matching:
  - **Domain A (Web & Application Endpoints)**:
    - `**/api/**`
    - `**/routes/**`
    - `**/server-actions/**`
    - `**/*.action.ts`
    - `**/middleware.ts`
    - `**/auth/**`
    - Any file containing `'use server'`
  - **Domain B (CLI, Tooling & Platform Infrastructure)**:
    - All shell scripts (`scripts/**/*.sh`, `hooks/**/*.sh`, CLI `*.sh`)
    - Python execution scripts and CLI tools `*.py` using subprocess, SQLite parameter bindings, or temporary file operations
    - Lifecycle hook manifests (`hooks.json`)
    - Cross-conversation IPC clients (`agentapi_client.py`)

---

## Execution Runbook

### Step 1: Scoping, Phase Start Claim & Attack Surface Identification ([PHASE-START-01], [REPT-01])
1. **Phase Boundary Precondition Validation ([ERR-EXCL-02])**:
   - When `/security-audit` is invoked in a fresh session tab without prior phase completion recorded in the task graph, the evaluation skill MUST inspect on-disk state (`task-graph.md` and prerequisite phase artifacts) via `agy-matt resolve --validate-phase-prerequisites security-audit --feature <feature-slug>` (or `.agents/plugins/agy-matt/scripts/agy-matt resolve --validate-phase-prerequisites security-audit --feature <feature-slug>`).
   - If prerequisite phase clearance (prior completion of Implementation Swarm Phase 4 and Two-Axis Code Review Phase 5) is absent, the skill MUST halt execution immediately with an actionable diagnostic notice directing the operator to return to the Command Center to obtain a contextual evaluation brief.
2. **Phase Start Claim Protocol ([PHASE-START-01], [REPT-01])**:
   - Claim active execution of the security audit phase to transition the phase status from `⏳ ready-for-audit` to `🟡 in-progress` in `.scratch/<feature-slug>/task-graph.md` on disk (using `.agents/plugins/agy-matt/scripts/agy-matt` in consumer workspaces without `PATH` symlink):
   ```bash
   agy-matt report security-audit --start --feature <feature-slug>
   ```
   - *Note*: This validates that Phase 5 (`code-review`) has cleared with `PASS`, atomically updates `.scratch/<feature-slug>/task-graph.md` from `⏳ ready-for-audit` to `🟡 in-progress`, and sets `activePhase: "security-audit"` in `session.json` without network IPC.
3. **Determine Target Scope ([AUTO-02], [DUDO-01])**:
   - If arguments are omitted on a feature branch: autonomously determine the base ref using `git merge-base main HEAD` and evaluate against the 5 full-stack threat vectors (Domain A) and CLI/infrastructure vectors (Domain B) without prompting for scoping flags.
   - If user explicitly passed `--staged`, `--branch <base>`, `--range <range>`, or `--all`, respect those flags.
4. Gather changed files:
   ```bash
   # For zero-argument feature branch diff against merge base:
   git diff $(git merge-base main HEAD)...HEAD --name-only

   # For staged changes:
   git diff --staged --name-only

   # For branch diff against explicit base:
   git diff <base>...HEAD --name-only
   ```
5. **Dual-Domain Attack Surface Scoping ([DUDO-01])**:
   Evaluate changed files against both attack surface domains:
   - **Domain A (Web & Application Endpoints)**:
     - `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or any file declaring `'use server'`.
   - **Domain B (CLI, Tooling & Platform Infrastructure)**:
     - CLI automation scripts (`*.sh`, `*.py`).
     - Subprocess boundary execution (`subprocess.run`, `os.system`, `os.popen`, `os.exec*`).
     - Local database query parameterization and SQLite query logic (`sqlite3`, `cursor.execute`, `conn.execute`).
     - Temporary file operations and filesystem helpers (`tempfile`, `mktemp`).
     - Lifecycle manifests and hooks (`hooks.json`, `hooks/**/*.sh`).
     - Cross-conversation IPC clients (`agentapi_client.py`).
   - **Absence of Web Routes Exemption**:
     Repositories without web endpoints (such as CLI tooling, developer tools, or Antigravity plugins) MUST NOT be skipped when Domain B security-sensitive automation logic is modified.
   - **Lean Bypass Preservation**:
     If no attack surface files are modified (i.e. changes are strictly confined to documentation, living specs, ADRs, glossary, or pure unit tests) and `--all` was not specified:
     Output a zero-overhead notice (`"No public attack surface modifications detected; audit skipped."`) and conclude cleanly.
   - If attack surface files are modified (Domain A, Domain B, or both): extract target diff hunks and proceed to Step 2.

### Step 2: Dispatch Dedicated `security-auditor` Subagent ([EVLP-01], [DUDO-01])
Spawn the dedicated security subagent using Antigravity's native `invoke_subagent` with [`agents/security-auditor.md`](../../agents/security-auditor.md):

**Ephemeral Reviewer Prompting Invariant ([EVLP-01], [DUDO-01], [SANDBOX-01])**:
Prompts dispatched to `security-auditor` MUST enforce the standardized Three-Tag Contract (`<original_task>`, `<context_pointers>`, `<instructions>`) along with `<strict_guardrails>`:
- `<original_task>`: Encloses target diff boundaries (e.g. `<scope>` or `git diff <fixed-point>...HEAD`).
- `<context_pointers>`: Encloses threat vector definitions (`agents/security-auditor.md`, 5 full-stack threat vectors for Domain A, and Domain B vectors for CLI scripts/subprocess/sqlite/tempfile).
- `<instructions>`: Encloses audit and reporting directives targeting detected attack surfaces (Domain A: API routes, server actions, DB mutations; Domain B: subprocess invocations, SQLite parameter bindings, temporary file operations, command injections). Dispatches the `security-auditor` subagent with targeted Domain B threat vectors without skipping audits due to absence of web routes.
- `<strict_guardrails>`: Encloses mandatory execution constraints: Session-Scoped Sandbox Fallback ([SANDBOX-01]) attempting `BypassSandbox: false` first once per session on healthy hosts, and ONLY upon observing "readonly /etc/*: globs not supported", immediately retrying with `BypassSandbox: true` (preserving identical `toolSummary`) and switching to direct `BypassSandbox: true` with atomic commands ([EDGE-SANDBOX-01], without wrapping in `env`, `sudo`, `eval` or multi-stage pipelines) for the remainder of that session.

```json
{
  "Subagents": [
    {
      "TypeName": "security-auditor",
      "Role": "Semantic Security Auditor",
      "Model": "inherit",
      "Workspace": "inherit",
      "Prompt": "<original_task>\nPerform a semantic security audit on target diff <scope> (git diff <fixed-point>...HEAD).\n</original_task>\n<context_pointers>\nThreat vectors defined in agents/security-auditor.md and SKILL.md: 5 full-stack threat vectors for Domain A (IDOR/tenancy, unauthenticated server actions, boundary schema parsing, mass assignment, client secret exposure) and Domain B vectors (subprocess injection, shell command interpolation, SQLite parameter bindings, insecure temporary file operations).\n</context_pointers>\n<instructions>\nEvaluate detected attack surfaces (Domain A routes/server actions/mutations, Domain B CLI scripts/subprocess/SQLite/tempfiles). Report findings using the standard threat matrix and generate remediation diffs for Critical/High findings.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
    }
  ]
}
```

*Note*: The subagent executes in an isolated read-only workspace context (`Workspace: "inherit"`), preserving the primary orchestrator's context window.

### Step 3: Enforce Severity Gate & Parse Subagent Findings
1. Compute the overall verdict from the `security-auditor` subagent evaluation:
   - `PASSED`: Zero Critical or High findings.
   - `ACTION_REQUIRED`: One or more Critical or High findings detected.
2. Severity gate enforcement:
   - **If findings include Critical or High vulnerabilities**:
     - The gate status is **BLOCKED**.
     - In automated pre-PR pipelines ([Trigger H in `/pr`](../pr/SKILL.md)), pull request generation is immediately halted.
     - Present the exact remediation patch hunks to the user (or dispatch the remediation worker if `--fix` is passed).
   - **If findings are exclusively Medium or Low (or Clean)**:
     - The gate status is **PASSED (Advisory)**.
     - Advisory findings are logged in the audit report and propagated into the PR's `## Merge Danger (Blast Radius)` section.

### Step 4: Report Synthesis & Remediation Routing — Authoritative On-Disk Persistence & Brain Artifact Deprecation ([SEC-01], [SEC-02], [ERR-SEC-01], [EVLP-02], [BND-01], [BND-02])
Synthesize the subagent's evaluation into the [Audit Report Template](./resources/audit-report-template.md):
- Render the full threat matrix table, code evidence hunks, and copy-paste remediation diffs.
- **Authoritative On-Disk Persistence & Brain Artifact Deprecation ([SEC-01], [ERR-SEC-01], [EVLP-02], [BND-01], [BND-02])**:
  1. **Exclusive Workspace Disk Persistence ([SEC-01])**:
     - Render the authoritative detailed security audit report directly and exclusively to `.scratch/<feature-slug>/security-audit.md` on the workspace filesystem using `write_file` without `ArtifactMetadata`.
     - The agent is **strictly prohibited** from writing or mirroring the report into the Antigravity Brain UI Artifact directory (`<appDataDir>/brain/<conversation-id>/`).
     - Zero Antigravity Brain UI Artifact cards are created for security audit reports. Legacy `<conversation-artifacts>/security-audit.md` or `.scratch/security/audit-<sha>.md` Brain UI cards / paths are permanently deprecated in favor of exclusive workspace persistence to `.scratch/<feature-slug>/security-audit.md`. Note that `.scratch/` is intentionally git-ignored for ephemeral workspace working state; never attempt to stage `.scratch/` via `git add`.
  2. **Resilient Fallback Resolution for Standalone Audit Runs ([ERR-SEC-01])**:
     - When a security audit is executed outside of an active feature branch or where `.scratch/<feature-slug>/` cannot be resolved, the engine writes the report to `.scratch/security/security-audit-<sha>.md` on the workspace filesystem using `write_file` without `ArtifactMetadata`.
     - The agent emits a valid clickable `file://` link to the fallback report path without writing to `<appDataDir>/brain/`.
  3. **Lean Chat Transcript Summary with Direct File Link ([SEC-02], [EVLP-02], [BND-01], [BND-02])**:
     - In the conversational chat transcript, emit a concise, token-bounded summary displaying the overall gate verdict, critical/high findings count, and a clickable `file://` link pointing directly to `.scratch/<feature-slug>/security-audit.md` (or the fallback path).
     - Bound the chat transcript summary strictly to 15 lines or fewer.
     - The agent is **strictly prohibited** from dumping the full multi-page security report, raw diff hunks, or verbose traces into the conversational chat transcript. The primary coordinator context window remains protected from raw hunk flooding.

Example Lean Chat Summary:
```markdown
## Semantic Security Audit Complete

| Status Indicator | Critical | High | Medium | Low | Total Findings |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **PASSED** | 0 | 0 | 0 | 0 | 0 |

📁 **Audit Report**: [`.scratch/<feature-slug>/security-audit.md`](file:///path/to/.scratch/<feature-slug>/security-audit.md)
🎯 **Next Phase**: Return to Command Center (CC) for release readiness evaluation ([ERR-EVAL-02])
```

### Step 5: Phase Reporting & Opt-In Remediation ([REMD-01], [REMD-02], [REPT-01], [AIRGAP-01], [AIRGAP-02], [CASC-01], [ERR-EVAL-01], [ERR-EVAL-02])
After presenting the audit report and remediation diffs:

1. **Opt-In Active Remediation Mode (`--fix`) & Remediation Circuit Breaker ([REMD-01], [REMD-02], [ERR-EVAL-01])**:
   - By default, `/security-audit` operates in **pure read-only mode** with Recommend-and-Stop.
   - When invoked with the explicit `--fix` flag (e.g. `/security-audit --fix`) and blocking violations (Critical or High vulnerabilities) are detected:
     1. **Ephemeral Remediation Worker Dispatch ([REMD-01])**:
        The primary coordinator dispatches a freshly spawned Ephemeral Remediation Worker with clean context in `Workspace: "inherit"`.
        The worker applies remediation patches in-place and writes regression tests covering the vulnerability.
        The worker verifies that all test suites and compiler checks pass cleanly with exit code 0 (`BUILDER_GREEN`).
     2. **Coordinator Double-Verification Gate & Atomic Commit ([REMD-02])**:
        The coordinator verifies exit code 0 at the Double-Verification Gate (`tsc --noEmit` and test suites exit 0).
        The coordinator creates an atomic git commit on HEAD:
        ```bash
        git commit -m "fix(security): remediate critical and high security vulnerabilities"
        ```
     3. **Canonical Phase Reporting & Session Anchor Sync ([REMD-02])**:
        The coordinator executes canonical `agy-matt report` with `--remediated` and `--commit-sha` (or `.agents/plugins/agy-matt/scripts/agy-matt report` in consumer workspaces without `PATH` symlink):
        ```bash
        agy-matt report security-audit PASS --summary "Remediated security vulnerabilities" --remediated --commit-sha "$(git rev-parse --short HEAD)" --feature <feature-slug>
        ```
        This updates `.scratch/<feature-slug>/session.json` recording `remediated: true`, `commitSha`, and appends the commit to `reviewedCommits`.
     4. **Remediation Circuit Breaker Activation on Persistent Findings ([ERR-EVAL-01])**:
        If security audit findings persist after two successive remediation attempts (`fixLoopCount >= 2`), activate the remediation circuit breaker ([ERR-EVAL-01]): halt automated fixes, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, mark status as `⚠️ escalated-to-human` in `task-graph.md`, and direct the operator to resolve the defect manually in the Command Center.
     5. **Recommend-and-Stop Protocol ([AIRGAP-01], [AIRGAP-02])**:
        The coordinator concludes the turn immediately with **Recommend-and-Stop** upon seeing the conspicuous STOP TURN banner without authoring pull request descriptions, creating `.scratch/pr-body.md`, or calling `gh pr create` ([AIRGAP-02]).

2. **Default Canonical Phase Reporting ([REPT-01], [CASC-01])**:
   When `--fix` is not passed, execute canonical `agy-matt report` (or `.agents/plugins/agy-matt/scripts/agy-matt report` in consumer workspaces) to dispatch the standardized Key-Value signal (`SECURITY_AUDIT_RESULT`) to the Command Center and update `activePhase` in `.scratch/<feature-slug>/session.json`:
   ```bash
   # If PASSED (clean or advisory only):
   agy-matt report security-audit PASS --summary "0 Critical, 0 High findings" --feature <feature-slug>

   # If BLOCKED (one or more Critical or High findings):
   agy-matt report security-audit FAIL --summary "<count> Critical/High findings detected" --feature <feature-slug>
   ```

3. **Strict PR Airgap Invariant & Prompt Emission Rejection ([AIRGAP-01], [AIRGAP-02], [ERR-EVAL-02])**:
   - The `/security-audit` session is an evaluation gate and is **strictly barred from drafting PR bodies** or outputting pull request descriptions.
   - Even when executing with `--fix`, the agent is **strictly prohibited from creating or modifying `.scratch/pr-body.md`** and **strictly prohibited from executing `gh pr create`** ([AIRGAP-02]).
   - **Evaluation Tab Prompt Emission Rejection ([ERR-EVAL-02])**: When completing with `verdict: PASS`, the agent MUST NOT draft or emit the contextual `/pr` starter brief, and any attempt to do so in the evaluation tab MUST be strictly rejected. The agent MUST instruct the operator to return to the Command Center so that CC can evaluate release readiness and synthesize the `/pr` starter brief ([ERR-EVAL-02]).

4. **Recommend-and-Stop Protocol**:
   - Clearly state the recommended action:
     - If blocked: *"Critical/High vulnerabilities detected. Recommended action: apply the remediation patch diffs below, then re-run `/security-audit` (or `/security-audit --staged` or `/security-audit --fix`)."*
     - If clean/advisory: *"Security audit passed. Phase reported to Command Center via the resilient phase reporter. Return to Command Center for release readiness evaluation."*

5. **STOP YOUR TURN IMMEDIATELY**:
   - Conclude turn with **Recommend-and-Stop** upon observing the conspicuous STOP TURN banner emitted by the phase reporting command.
   - Do not unilaterally modify files, apply patches, draft PR bodies, or proceed to other workflow phases without developer authorization.
   - Do not unilaterally modify files, apply patches, draft PR bodies, or proceed to other workflow phases without developer authorization.

---

## Standalone Mode vs Automated Trigger H

### 1. Standalone / On-Demand Execution
Developers and agents can invoke `/security-audit` at any time during development:
- Run locally before committing security-sensitive code.
- Audit a vendor PR or third-party contribution during inbound triage (`/triage`).
- Conduct periodic defense-in-depth sweeps across the repository.

### 2. Automated Pre-PR Gate (Trigger H)
When `/pr` is invoked, the orchestrator inspects the staged diff against the attack surface glob patterns:
- If attack surface files are modified, Trigger H automatically dispatches the `security-auditor` subagent.
- Critical and High findings block PR creation with actionable patches.
- Non-attack surface PRs (documentation, tests, styling) bypass Trigger H with zero latency.

---

## Responding to Findings

### Applying Remediation Patches (Critical & High)
For blocking findings, the audit report provides concrete `git diff` hunks. Developers or agents resolve these by:
1. Inspecting the target file with `view_file`.
2. Applying the replacement code using `replace_file_content` adhering strictly to the remediated pattern.
3. Verifying that the application continues to compile (`tsc --noEmit`) and tests pass.
4. Re-running `/security-audit` (or `/security-audit --staged`) to confirm the vulnerability is resolved (`PASSED`).

### Acknowledging Advisory Notes (Medium & Low)
For Medium and Low findings:
1. Evaluate whether the advisory suggestion aligns with the current project milestone.
2. If accepting risk temporarily, record the finding under `## Merge Danger (Blast Radius)` in the PR description.
3. If remediation is desired, create a backlog issue for defensive hardening (e.g., rate limiting middleware or CSP header configuration).

---

## Phase Boundaries & Cross-Skill Workflow

```mermaid
flowchart LR
    REV["/code-review (Phase 5)<br/>(Standards & Spec)"] --> AUDIT["/security-audit (Phase 6)<br/>(5 Threat Vectors & Domain B)"]
    AUDIT -->|Clean or Remediated| PR["/pr (Phase 7)<br/>(Pull Request & Living Spec Reconciliation)"]
```

- **Preceding Phase**: Invoked after [`/code-review`](../code-review/SKILL.md) finishes Standards & Spec verification, or independently on any feature branch when public attack surfaces are modified (Trigger H).
- **Succeeding Phase**: Once security checks are clean or resolved, proceed to [`/pr`](../pr/SKILL.md) for Living System Specification reconciliation and pull request authoring.
