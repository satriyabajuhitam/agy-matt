# To-Spec: Adversarial Audit, Scenario Quota & Content Reference

[← Back to to-spec SKILL.md](../SKILL.md)

Detailed Three-Tag handoff instructions for Stage 2 Adversarial Spec Auditor, Adversarial Scenario Quota rules, Mechanical Baseline Diff Check details, Failure Circuit Breaker lineage format, and Greenfield/Brownfield specification formatting checklists.

---

## Stage 2 Adversarial Auditor Instructions (`<instructions>`)

Pass these directives inside the Three-Tag contract (`<original_task>`, `<prior_attempt>` pointing to `.scratch/<feature-slug>/spec.md`, `<instructions>`, and `<strict_guardrails>` with `[SANDBOX-01]` and `[EDGE-SANDBOX-01]`):
1. **Paraphrase-First Comprehension Gate**: Before auditing seams or scenarios, Stage 2 (operating in a fresh context window with zero reliance on prior chat history) MUST emit a 2–5 sentence `## Naive-Reader Paraphrase` covering *What this proposes* and *Current system baseline per spec* derived strictly from `.scratch/<feature-slug>/spec.md`. Flag any unparaphrasable or ambiguous requirement as a blocker and clarify it in-place before proceeding.
2. **Zero-Decision Spec Rule**: Verify every architectural, schema, CLI/API signature, exit code, and error-handling decision is settled inside `.scratch/<feature-slug>/spec.md` so downstream `spec-implementer` workers never invent unapproved contracts.
3. **Codebase Reuse Check (YAGNI)**: Inspect existing repository utilities, helpers, and scripts via `read_file` to flag duplicate scaffolding or reinvented helpers before `/to-tickets`.
4. **Physical Seam Inspection (`[SEAM-01]`)**: Inspect referenced source files and test suites via `read_file` (or run `.agents/plugins/agy-matt/scripts/agy-matt spec verify-seams .scratch/<feature-slug>/spec.md --strict`). Confirm public functions, routes, or CLI flags exist; refactor non-existent paths or unexported symbols in-place to target actual public boundaries.
5. **Greenfield Contracts & Private Mocking Rejection (`[SEAM-02]`)**: For new modules without existing source files, verify parent package boundaries and declare a public interface contract for Ticket 01 vertical slice scaffolding. Reject private internal helper seams/mocks and rewrite to the highest public boundary.
6. **Adversarial Scenario Quota (`[QUOTA-01]`, `[QUOTA-02]`)**: Verify every requirement has at least one negative (`[ERR-xx]`) or boundary (`[EDGE-xx]`) scenario, probing across all three failure categories:
   - **Boundary & Schema Validation Failure**: Malformed payloads, out-of-range inputs, missing required fields, type mismatches.
   - **External Dependency & IO/Network Failure**: Timeouts, connection drops, disk write errors, downstream failures.
   - **State Conflicts & Concurrency/Idempotency**: Race conditions, duplicate submissions, expired tokens/leases, concurrent mutations.
   Synthesize and inject missing Given/When/Then scenarios directly into `.scratch/<feature-slug>/spec.md` in-place.
7. **Mechanical Baseline Diff Check (`[DIFF-01]`, `[DIFF-02]`)**: For brownfield `--delta` specs, run:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt spec diff-check .scratch/<feature-slug>/spec.md
   ```
   Verify all baseline scenarios from `docs/specs/<domain>/spec.md` not listed in `## REMOVED Requirements` remain intact. If an unmentioned baseline scenario was silently dropped or altered, restore it in-place (or pass `--restore`) and append `> [!NOTE] Mechanical Baseline Diff: Restored omitted baseline scenario '[TAG]' to requirement '...' in-place`.
8. **Assumption Lifecycle Gate**: Confirm no bare `[⚠️ UNVERIFIED]` tags remain unresolved in `.scratch/<feature-slug>/spec.md`; every external contract must be empirically verified (tag removed) or explicitly downgraded to `[⏳ ACK]` paired with a scheduled empirical test plan, as Step 4 `agy-matt spec validate .scratch/<feature-slug>/spec.md --strict` hard-blocks bare `[⚠️ UNVERIFIED]` tags.

---

## Failure Circuit Breaker Lineage Format (`[SWARM-02]`)

If any subagent stage hits unrecoverable syntax errors, timeout, or empty output, halt retries immediately and emit:
- `Input`: Specification parameters and draft path
- `Expected`: Valid specification draft conforming to strict grammar on disk
- `Actual`: Error condition (timeout, syntax error, or empty file)
- `Root Cause`: Identified failure reason

---

## Specification Format Checklists

### Greenfield Living System Spec (`docs/specs/<domain>/spec.md`)
Follow [Living System Spec Template](../resources/living-spec-template.md):
- `# Spec: {Domain or System Name}` with `Domain: {domain-slug}`, `Status: ready-for-agent`
- `## Context & Motivation`
- `## Requirements` (`### Requirement: {Name}` with `The {module} MUST ...`, `#### Scenario: [{TAG-ID}] ...`, and `- GIVEN ...`, `- WHEN ...`, `- THEN ...`)

### Brownfield Delta Spec (`.scratch/<feature-slug>/spec.md`)
Follow [Delta Spec Template](../resources/delta-spec-template.md):
- `# Spec Delta: {Feature Title}` with `Target Domain: {domain-slug}`, `Target Spec: docs/specs/{domain-slug}/spec.md`, `Status: ready-for-agent`
- `## Context & Motivation`
- At least one of `## ADDED Requirements`, `## MODIFIED Requirements` (Additive Scenario Merging preserves unmentioned baseline scenarios), or `## REMOVED Requirements` (triggers Ticket 01 `[PRUNE]`)
