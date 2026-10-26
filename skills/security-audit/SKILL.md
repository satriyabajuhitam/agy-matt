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
```

- **Zero-Argument Autonomous Scoping ([AUTO-02])**: When invoked without arguments on a feature branch, `/security-audit` autonomously computes the diff against the base branch (`git merge-base main HEAD`) and evaluates the changes against the 5 full-stack threat vectors without prompting for scoping flags. If invoked on `main`/default branch without staged changes, it audits the working tree diff against `HEAD`.
- `--staged`: Limits audit scope to changes staged in the git index (`git diff --staged`).
- `--branch <base>`: Audits all commits and working diff on the active branch compared to the merge-base of `<base>`.
- `--all`: Sweeps all attack surface paths matching:
  - `**/api/**`
  - `**/routes/**`
  - `**/server-actions/**`
  - `**/*.action.ts`
  - `**/middleware.ts`
  - `**/auth/**`
  - Any file containing `'use server'`

---

## Execution Runbook

### Step 1: Scoping & Attack Surface Identification
1. **Determine Target Scope ([AUTO-02])**:
   - If arguments are omitted on a feature branch: autonomously determine the base ref using `git merge-base main HEAD` and evaluate against the 5 full-stack threat vectors without prompting for scoping flags.
   - If user explicitly passed `--staged`, `--branch <base>`, `--range <range>`, or `--all`, respect those flags.
2. Gather changed files:
   ```bash
   # For zero-argument feature branch diff against merge base:
   git diff $(git merge-base main HEAD)...HEAD --name-only

   # For staged changes:
   git diff --staged --name-only

   # For branch diff against explicit base:
   git diff <base>...HEAD --name-only
   ```
3. Check whether changed files touch the public attack surface:
   - If no attack surface files are modified and `--all` was not specified:
     Output a zero-overhead notice (`"No public attack surface modifications detected; audit skipped."`) and conclude cleanly.
   - If attack surface files are modified: extract target diff hunks and proceed to Step 2.

### Step 2: Dispatch Dedicated `security-auditor` Subagent
Spawn the dedicated security subagent using Antigravity's native `invoke_subagent` with [`agents/security-auditor.md`](../../agents/security-auditor.md):

```json
{
  "Subagents": [
    {
      "TypeName": "security-auditor",
      "Role": "Semantic Security Auditor",
      "Model": "inherit",
      "Workspace": "inherit",
      "Prompt": "Perform a semantic security audit on target diff <scope> against the 5 full-stack threat vectors. Focus on files touching API routes, server actions, and database mutations. Report findings using the standard threat matrix and generate remediation diffs for Critical/High findings."
    }
  ]
}
```

*Note*: The subagent executes in an isolated read-only workspace context (`Workspace: "inherit"`), preserving the primary orchestrator's context window.

### Step 3: Parse Findings & Synthesize Report
Synthesize the subagent's evaluation into the [Audit Report Template](./resources/audit-report-template.md):
1. Compute the overall verdict:
   - `PASSED`: Zero Critical or High findings.
   - `ACTION_REQUIRED`: One or more Critical or High findings detected.
2. Render the full threat matrix table, code evidence hunks, and copy-paste remediation diffs.
3. Write the authoritative report to `.scratch/security/audit-<sha>.md` (where `<sha>` is the target commit hash, branch name, or `head`).
4. Note that `.scratch/` is git-ignored and never committed to the repository.

### Step 4: Enforce Severity Gate
- **If findings include Critical or High vulnerabilities**:
  - The gate status is **BLOCKED**.
  - In automated pre-PR pipelines ([Trigger H in `/pr`](../pr/SKILL.md)), pull request generation is immediately halted.
  - Present the exact remediation patch hunks to the user.
- **If findings are exclusively Medium or Low (or Clean)**:
  - The gate status is **PASSED (Advisory)**.
  - Advisory findings are logged in the audit report and propagated into the PR's `## Merge Danger (Blast Radius)` section.

### Step 5: Phase Reporting & Strict PR Airgap ([REPT-01], [AIRGAP-01], [CASC-01])
After presenting the audit report and remediation diffs:
1. **Execute Resilient Phase Reporting Cascade ([REPT-01], [CASC-01])**:
   Execute the two-stage resilient CLI cascade to dispatch the standardized Key-Value signal (`SECURITY_AUDIT_RESULT`) to the Command Center and update `activePhase` in `.scratch/<feature-slug>/session.json`, eliminating `Exit 127` failures across both repository checkouts and workspace-scoped consumer plugins:
   ```bash
   # If PASSED (clean or advisory only):
   [ -f "./scripts/report-phase.sh" ] && ./scripts/report-phase.sh security-audit PASS --summary "0 Critical, 0 High findings" || .agents/plugins/agy-matt/scripts/report-phase.sh security-audit PASS --summary "0 Critical, 0 High findings"

   # If BLOCKED (one or more Critical or High findings):
   [ -f "./scripts/report-phase.sh" ] && ./scripts/report-phase.sh security-audit FAIL --summary "<count> Critical/High findings detected" || .agents/plugins/agy-matt/scripts/report-phase.sh security-audit FAIL --summary "<count> Critical/High findings detected"
   ```
2. **Strict PR Airgap Invariant ([AIRGAP-01])**:
   - The `/security-audit` session is an evaluation gate and is **strictly barred from drafting PR bodies** or outputting pull request descriptions.
   - The agent is **strictly prohibited from creating or modifying `.scratch/pr-body.md`**.
   - The agent is **strictly prohibited from executing `gh pr create`** or opening pull requests. Pull request authoring and submission are reserved exclusively for the dedicated `/pr` skill session or autonomous Command Center delivery.
3. **Recommend-and-Stop Protocol**:
   - Clearly state the recommended action:
     - If blocked: *"Critical/High vulnerabilities detected. Recommended action: apply the remediation patch diffs below, then re-run `/security-audit` (or `/security-audit --staged`)."*
     - If clean/advisory: *"Security audit passed. Phase reported to Command Center via the resilient phase reporter."*
4. **STOP YOUR TURN IMMEDIATELY**:
   - Conclude turn with **Recommend-and-Stop** upon observing the conspicuous STOP TURN banner emitted by the phase reporting command.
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
    IMP["/implement (Ticket Done)"] --> AUDIT["/security-audit<br/>(5 Threat Vectors)"]
    AUDIT -->|Clean or Remediated| REV["/code-review<br/>(Standards & Spec)"]
    REV --> PR["/pr<br/>(Trigger H Pre-PR Check)"]
```

- **Preceding Phase**: Invoked after `/implement` finishes code implementation, or independently on any feature branch.
- **Succeeding Phase**: Once security checks are clean or resolved, proceed to [`/code-review`](../code-review/SKILL.md) for Standards & Spec verification, followed by [`/pr`](../pr/SKILL.md) for pull request authoring.
