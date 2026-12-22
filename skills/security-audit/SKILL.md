---
name: security-audit
description: >-
  Conduct semantic defense-in-depth security audits on staged diffs and server attack
  surfaces against 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions,
  schema validation, mass assignment, and client secret exposure).
  Use when conducting semantic security audits on staged diffs and server attack surfaces.
---

# Security-Audit: Semantic Defense-in-Depth Audit Engine (Antigravity Edition)

Execute on-demand or automated pre-PR semantic security audits across TypeScript, Python, Go, Rust, and CLI/platform tooling to detect authorization flaws, tenancy leaks, unauthenticated endpoints, command/SQL injection, and secret disclosures before production.

> **Operational Invariant: Never Blend or Rerank with Coding Standards**
> Security auditing operates along its own dedicated defense axis, independent of [`/code-review`](../code-review/SKILL.md). Clean style never excuses a critical IDOR flaw.

> **Operational Invariant: Recommend and Stop**
> Present findings with remediation diffs or next steps and conclude your turn immediately. Never unilaterally apply patches or advance to PR creation without explicit authorization.

---

## When to Reach for `/security-audit`

| Work State | Action |
| :--- | :--- |
| **On-Demand / Local Branch** | `/security-audit --staged` before committing |
| **Pre-PR Attack Surface Gate (Trigger H)** | `/security-audit` (autonomously scoped against merge-base) before `/pr` |
| **Full Attack Surface Sweep** | `/security-audit --all` across all Domain A & Domain B paths |
| **Active Remediation** | `/security-audit --fix` for Critical/High findings |

---

## Threat Vectors Overview

Codified in ADR 0006 and [`agents/security-auditor.md`](../../agents/security-auditor.md); see [Polyglot Threat Patterns](./references/polyglot-threat-patterns.md) for 4-language vulnerable/remediated examples.

```mermaid
flowchart TD
    DIFF["Target Code Diff / Surface"] --> V1["1. Tenancy & BOLA/IDOR<br/>(tenantId / session.userId on mutations)"]
    DIFF --> V2["2. Unauthenticated Endpoints<br/>(auth check on routes & Server Actions)"]
    DIFF --> V3["3. Boundary Schema Validation<br/>(Zod/Valibot/Pydantic/Validator/Serde)"]
    DIFF --> V4["4. Mass Assignment Prevention<br/>(ban raw spread / **kwargs / entity bind)"]
    DIFF --> V5["5. Client Secret Exposure<br/>(ban server secrets in client bundles)"]
    DIFF --> VB["Domain B: CLI & Tooling<br/>(Subprocess / SQLite ?-bind / Tempfile)"]
    V1 & V2 & V3 & V4 & V5 & VB --> VERDICT["Synthesize Threat Matrix & Gate Verdict"]
```

- **Domain A (`[SEC-POLY-01..05]`)**: (1) **Tenancy & BOLA/IDOR** (`tenantId` / `userId` filter on all mutations/sensitive queries), (2) **Unauthenticated Endpoints / Server Actions**, (3) **Boundary Schema Validation** (no blind casts or raw dicts), (4) **Mass Assignment Prevention** (explicit field allowlists), (5) **Client Secret Exposure** (only explicit `NEXT_PUBLIC_*` / `VITE_*` publishable keys cross client boundaries).
- **Domain B (CLI, Tooling & Platform Infrastructure)**: (6) **Subprocess Injection** (no `shell=True` interpolation, `os.system`, or unquoted `$var`), (7) **SQLite Parameter Binding** (require `?` / `:name`, never f-strings), (8) **Tempfile & Path Traversal** (`tempfile.NamedTemporaryFile` / `TemporaryDirectory`, reject `..` escapes).

---

## Severity Rubric & Gating Policies

| Severity | Impact & Vulnerability Types | Gate Policy | Action Required |
| :--- | :--- | :--- | :--- |
| **Critical** | RCE, Direct BOLA/IDOR across tenants, Private server secret leak in client bundles/templates | **Blocking Gate** | Halts integration/PR. Remediation patch diff mandatory. |
| **High** | Unauthenticated endpoints/Server Actions, Unvalidated mass assignment, Bypassed boundary validation, Subprocess/SQLi/Path-traversal | **Blocking Gate** | Halts integration/PR. Remediation patch diff mandatory. |
| **Medium** | Missing rate limiting, Excessive API data exposure, Missing CSRF tokens | **Advisory Gate** | Non-blocking. Appended to PR `## Merge Danger (Blast Radius)`. |
| **Low** | Missing defensive HTTP headers (CSP, HSTS), Sub-optimal CORS, Hardening notes | **Advisory Gate** | Non-blocking. Logged as advisory notes. |

---

## Execution Runbook

### Step 1: Scoping, Phase Start Claim & Attack Surface Identification ([PHASE-START-01], [REPT-01], [AUTO-02], [DUDO-01])
1. **Phase Boundary Precondition Validation ([ERR-EXCL-02])**: In a fresh tab without prior completion recorded in `task-graph.md`, verify prerequisites via `.agents/plugins/agy-matt/scripts/agy-matt resolve --validate-phase-prerequisites security-audit --feature <feature-slug>`. If Phase 4 & 5 clearance is absent, halt and direct return to Command Center.
2. **Phase Start Claim Protocol ([PHASE-START-01], [REPT-01])**:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt report security-audit --start --feature <feature-slug>
   ```
   Validates Phase 5 (`code-review`) cleared `PASS`, updates `.scratch/<feature-slug>/task-graph.md` to `🟡 in-progress`, and sets `activePhase: "security-audit"` in `state.json`.
3. **Determine Target Scope ([AUTO-02], [DUDO-01])**: Without arguments on a feature branch, diff against `git merge-base main HEAD` (or working tree on `main`); otherwise honor `--staged`, `--branch <base>`, `--range <range>`, or `--all` (details in [Audit Runbook Details](./references/audit-runbook-details.md)).
4. **Dual-Domain Scoping & Lean Bypass (`[CCBYP-02]`, `[ERR-CCBYP-01]`)**:
   - Inspect changed files against Domain A (`**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, `'use server'`) and Domain B (`*.sh`, `scripts/**/*.sh`, `scripts/**/*.py` with `subprocess`/`os.system`/`sqlite3`/`tempfile`, `hooks.json`, `hooks/**/*.sh`).
   - **Absence of Web Routes Exemption & Non-Bypassable Overrides**: CLI/plugin repos modifying Domain B automation and runs carrying manual overrides (`audit_required: true`, `--audit`, `--force-audit`, or `--all`) MUST NOT be skipped.
   - **Lean Bypass Persistence**: Because Step 1.2 already transitioned Phase 6 to `🟡 in-progress`, when zero Domain A or Domain B attack surfaces are touched and `--all` (and all manual overrides `audit_required: true`, `--audit`, `--force-audit`) was omitted, first persist Phase 6 bypass clearance via the standalone atomic worker-tab command strictly without `--from-cc` (preserving worker-tab `🛑 STOP TURN` and zero `&&`, `||`, `;`, `|` shell chaining):
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>
     ```
     Then emit `"No public attack surface modifications detected; audit skipped."` and conclude cleanly with **Recommend-and-Stop** so Phase 6 never stalls at `🟡 in-progress`. (Outside a feature workspace without `.scratch/<feature-slug>/state.json`, emit the message directly.)

### Step 2: Dispatch Dedicated `security-auditor` Subagent ([EVLP-01], [DUDO-01], [ERR-TRIAGE-01])
Spawn [`agents/security-auditor.md`](../../agents/security-auditor.md) via `invoke_subagent` in read-only mode (`Workspace: "inherit"`), enforcing the Three-Tag Contract (`<original_task>`, `<context_pointers>`, `<instructions>`) and `<strict_guardrails>` (`[SANDBOX-01]`, `[EDGE-SANDBOX-01]`). Full JSON payload: [Audit Runbook Details](./references/audit-runbook-details.md).
- **Failed-Reviewer Guard (`NOT_RUN != PASS`, [ERR-TRIAGE-01])**: If `security-auditor` times out, errors, or returns empty output, retry at most once (`max_retries = 1`). On a second failure, halt further retries, record the auditor status explicitly as `NOT_RUN` (never `PASS` or `0` findings) in `.scratch/<feature-slug>/security-audit.md`, and pass `--reviewer-status NOT_RUN` to `agy-matt report security-audit FAIL`, hard-blocking `PASS` until a valid audit succeeds.

### Step 3: Enforce Severity Gate & Classify Findings via Four-Category Triage ([TRIAGE-01])
- **Four-Category Review Triage ([TRIAGE-01])**: Classify every finding into strictly one of:
  - `PROPOSE FIX`: Validated vulnerability or defect requiring a concrete patch diff.
  - `CONTEST`: Disputed finding — MUST cite checkable file path + symbol/line range or terminal command output evidence (bare "intentional" claims are rejected and reclassified as `PROPOSE FIX` or `ESCALATE`).
  - `ESCALATE`: Finding requiring out-of-band or verbal human context (e.g., undocumented public route intent) — MUST block `verdict: PASS` auto-clearance and halt for human decision.
  - `DECLINE`: Non-blocking hardening Nit with brief justification.
- **Critical or High (`ACTION_REQUIRED` / `BLOCKED`) or Open `ESCALATE` / `NOT_RUN`**: Halt integration/PR ([Trigger H in `/pr`](../pr/SKILL.md)); present remediation patch hunks (or run `--fix` for `PROPOSE FIX` items).
- **Medium, Low, or Clean (`PASSED`)**: Proceed only when zero `PROPOSE FIX` Critical/High findings, zero `ESCALATE` blockers, and zero `NOT_RUN` statuses remain; advisory findings propagate to PR `## Merge Danger (Blast Radius)`.

### Step 4: On-Disk Report Persistence & Bounded Output ([SEC-01], [SEC-02], [ERR-SEC-01], [EVLP-02], [BND-01], [BND-02])
Synthesize findings into [Audit Report Template](./resources/audit-report-template.md):
- **Exclusive Disk Persistence ([SEC-01], [ERR-SEC-01])**: Write via `write_file` (without `ArtifactMetadata`) exclusively to `.scratch/<feature-slug>/security-audit.md` (fallback outside a feature branch: `.scratch/security/security-audit-<sha>.md`). Brain UI Artifact cards (`<appDataDir>/brain/`) are deprecated and prohibited. Never `git add .scratch/`.
- **Lean Chat Summary ([SEC-02], [BND-01], [BND-02])**: Emit at most 15 lines in chat showing verdict (`PASSED`, `BLOCKED`, or `NOT_RUN`), severity/triage counts, and a clickable `file://` link (template in [Audit Runbook Details](./references/audit-runbook-details.md)). Never dump full reports or raw hunks into chat.

### Step 5: Phase Reporting & Opt-In Remediation ([REMD-01], [REMD-02], [REPT-01], [AIRGAP-01], [AIRGAP-02], [CASC-01], [ERR-EVAL-01], [ERR-EVAL-02], [ERR-TRIAGE-01], [EDGE-TRIAGE-01])
1. **Opt-In Active Remediation (`--fix`) & Circuit Breaker ([REMD-01], [REMD-02], [ERR-EVAL-01], [EDGE-TRIAGE-01])**:
   When `--fix` is passed and `PROPOSE FIX` Critical/High vulnerabilities exist (if `ESCALATE` or `NOT_RUN` is present, halt for human decision or re-audit before `PASS` clearance):
   - Track **Settled-vs-Fixed** findings across remediation attempts versus newly introduced findings so previously settled/fixed items are never silently reopened.
   - Dispatch a fresh Ephemeral Remediation Worker (`Workspace: "inherit"`) to apply patches and regression tests (`BUILDER_GREEN`).
   - Run Coordinator Double-Verification Gate (`[POLY-01]`, `[TYPE-01]`, test suites exit 0) and commit:
     ```bash
     git commit -m "fix(security): remediate critical and high security vulnerabilities"
     ```
   - Report remediation and sync `.scratch/<feature-slug>/state.json` (`remediated: true`, `commitSha`, `reviewedCommits`):
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --summary "Remediated security vulnerabilities" --remediated --commit-sha "$(git rev-parse --short HEAD)" --feature <feature-slug>
     ```
   - **Circuit Breaker & Churn Detection ([ERR-EVAL-01], [EDGE-TRIAGE-01])**: If findings persist, a previously settled/fixed finding re-opens without new factual evidence, or edits oscillate across attempts within `fixLoopCount >= 2`, halt automated patching immediately, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, invoke `.agents/plugins/agy-matt/scripts/agy-matt report security-audit FAIL --summary "ESCALATION_CIRCUIT_BREAKER_TRIGGERED: remediation churn or persistent findings" --feature <feature-slug>` to mark `⚠️ escalated-to-human` in `task-graph.md`, and direct manual resolution in Command Center.
2. **Default Canonical Phase Reporting ([REPT-01], [CASC-01], [ERR-TRIAGE-01])**:
   Without `--fix`, update `activePhase` in `.scratch/<feature-slug>/state.json` and emit the STOP TURN banner (passing `--reviewer-status NOT_RUN` whenever the auditor failed after retry, hard-blocking `PASS`):
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --summary "0 Critical, 0 High findings" --feature <feature-slug>
   # or on findings / ESCALATE:
   .agents/plugins/agy-matt/scripts/agy-matt report security-audit FAIL --summary "<count> Critical/High or ESCALATE findings detected" --feature <feature-slug>
   # or on Failed-Reviewer Guard (NOT_RUN != PASS):
   .agents/plugins/agy-matt/scripts/agy-matt report security-audit FAIL --reviewer-status NOT_RUN --summary "Security auditor failed after retry (NOT_RUN)" --feature <feature-slug>
   ```
3. **Strict PR Airgap & Prompt Emission Rejection ([AIRGAP-01], [AIRGAP-02], [ERR-EVAL-02])**:
   - Strictly barred from drafting PR bodies, creating `.scratch/pr-body.md`, executing `gh pr create`, emitting `/pr` starter briefs, or recommending `/retro`.
   - On `BLOCKED`, recommend applying remediation diffs or `/security-audit --fix`; on `PASSED`, direct operator return to Command Center for release readiness evaluation and conclude immediately with **Recommend-and-Stop**.

---

## Phase Boundaries & References
- **Preceding Phase**: [`/code-review`](../code-review/SKILL.md) (Phase 5) or Trigger H. **Succeeding Phase**: [`/pr`](../pr/SKILL.md) (Phase 7, initiated exclusively via Command Center).
- [Polyglot Threat Patterns](./references/polyglot-threat-patterns.md): Vulnerable/remediated code across TS, Python, Go, Rust, and Domain B.
- [Audit Runbook Details](./references/audit-runbook-details.md): `--all` glob paths, `invoke_subagent` payload, lean summary format, and patch application steps (`read_file` / `edit_file`).
- [Audit Report Template](./resources/audit-report-template.md): On-disk report template.
