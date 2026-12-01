# ADR 0006: Semantic Defense-in-Depth & Pre-PR Security Gate

## Status
Accepted

## Context
Full-stack web applications developed using `agy-matt` enjoy strict TypeScript rigor, deep module encapsulation, and two-axis code reviews (Standards & Spec Conformance). However, a significant vulnerability surface remains unaddressed:
1. **Semantic Authorization & Tenancy Gaps**: Code can be 100% type-safe, compile with zero warnings, and satisfy all functional spec tests while remaining vulnerable to Broken Object Level Authorization (BOLA/IDOR), unauthenticated Next.js Server Actions, mass assignment spreads (`db.user.update({ data: { ...input } })`), and server secret exposure in `'use client'` bundles.
2. **Environment Sandbox Constraints**: The Antigravity execution environment lacks a Docker daemon (`no docker`), rendering external containerized Dynamic Application Security Testing (DAST) tools and heavy proxy scanners inoperable.
3. **Preserving the Two-Axis Invariant**: In [`skills/code-review/SKILL.md`](../../skills/code-review/SKILL.md), the core operational invariant mandates *"Never Blend or Rerank Across Axes"*. Adding security scanning directly into `/code-review` would conflate coding standards with adversarial threat modeling, inflating reviewer prompt sizes and adding unnecessary latency to routine UI changes.

## Decision
We establish a lightweight, zero-dependency semantic defense-in-depth architecture consisting of a dedicated subagent, a standalone engineering skill, and a conditional pre-PR gate:

1. **Dedicated Semantic Security Auditor Subagent (`agents/security-auditor.md`)**:
   - We introduce a dedicated subagent operating in an isolated, read-only context (`Workspace: "inherit"`).
   - The auditor strictly evaluates staged git diffs against **5 Full-Stack Threat Vectors**:
     1. **Tenancy & BOLA/IDOR**: Every database mutation (`update`, `delete`, `upsert`) must explicitly filter by `tenantId` or a verified `session.userId` derived from server context.
     2. **Unauthenticated Server Actions**: Functions declared with `'use server'` must verify caller authentication before executing business logic.
     3. **Boundary Input Validation**: Request payloads must be parsed through runtime schema validators (Zod/Valibot) before persistence.
     4. **Mass Assignment Prevention**: Raw request bodies must never be directly spread into ORM mutations without explicit field allowlists.
     5. **Client Secret Exposure**: Private environment variables (`STRIPE_SECRET`, private keys, database URLs) must never be imported into client components (`'use client'`).

2. **Standalone Security Audit Skill (`skills/security-audit/SKILL.md`)**:
   - We introduce `/security-audit`, allowing developers and agents to run on-demand security inspections at any phase of development.
   - Outputs a structured markdown artifact (`.scratch/security/audit-<sha>.md`) detailing affected code hunks, threat ratings, and suggested remediation diffs.

3. **Autonomous Attack Surface Gate (Trigger H)**:
   - We codify **Trigger H** (originally in `rules/subagent-orchestration.md`, now enforced via [`skills/security-audit/SKILL.md`](../../skills/security-audit/SKILL.md)) and integrate it conditionally into [`skills/pr/SKILL.md`](../../skills/pr/SKILL.md).
   - The security auditor is dispatched automatically prior to PR creation **if and only if** the staged git diff modifies files matching public attack surfaces:
     `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or files declaring `'use server'`.
   - Presentational and documentation changes bypass Trigger H with zero overhead.

4. **Severity Enforcement & Remediation Policy**:
   - **Critical / High Findings** (IDOR, Unauthenticated Server Action, Secret Leak) act as a **Blocking Gate**: `/pr` halts with a clear remediation patch diff, requiring resolution before publication.
   - **Medium / Low Findings** (Rate limiting recommendations, minor header suggestions) act as an **Advisory Gate**: findings are automatically appended to the `## Merge Danger (Blast Radius)` section of the PR description.

## Consequences
- **Zero-Dependency Security Assurance**: Fast semantic vulnerability auditing (<5s) executes reliably inside the container-free sandbox using standard AST and diff inspection.
- **Zero-Friction Invariant Preserved**: Non-security-sensitive commits (styling, copywriting, utilities) proceed to PR with zero added latency or prompt pollution.
- **Strict Separation of Concerns**: Preserves the clean separation between coding standards (Axis A), specification conformance (Axis B), and adversarial threat modeling (Trigger H).
- **Hardened Production Readiness**: Proactively catches the most prevalent full-stack authorization vulnerabilities before code reaches production branches.
