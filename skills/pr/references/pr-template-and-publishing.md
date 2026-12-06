# PR Body Template & Publishing Reference

[← Back to pr SKILL.md](../SKILL.md)

Complete canonical Pull Request Markdown template, empirical evidence formatting examples, and Git/GitHub CLI publishing bash snippets.

---

## Full Canonical PR Body Template

```markdown
## Summary

<diagram, diff-sketch, or tree>

## Specification Delta

- **Domain:** <domain-slug> (`docs/specs/<domain>/spec.md`)
- **ADDED Requirements:** <count or list of added requirements/scenarios>
- **MODIFIED Requirements:** <count or list of modified requirements/scenarios>
- **REMOVED Requirements:** <count or list of removed requirements/scenarios>

## Evidence

- **Before:** <screenshot / error output / failing test run>
  **After:** <screenshot / success output / passing test run>

## Ship Decision: GO | NO-GO

- **Code Review:** PASS | FAIL
  - Axis A (Standards): <clean | findings summary>
  - Axis B (Spec Conformance): <100% conformant | gaps summary>
- **Security Audit:** PASS | FAIL | BYPASSED (<reason from state.json>)
  - IDOR / Tenancy: <PASS | FAIL>
  - Server Actions Authentication: <PASS | FAIL>
  - Boundary Input Validation: <PASS | FAIL>
  - Mass Assignment Prevention: <PASS | FAIL>
  - Client Secret Exposure: <PASS | FAIL>
- **Verdict:** GO | NO-GO

### Rollback Plan (Mandatory for GO)
- **Trigger Conditions:** <unhandled exception rate > 1%, p99 latency regression > 500ms, or data invariant breach>
- **Rollback Procedure:** <deterministic step-by-step commands, e.g. git revert <sha> and redeploy>
- **Estimated RTO:** << 2 minutes>

## Merge Danger

**Door:** <one-way or two-way>

<description of reversibility or rollback cost>

**Blast Radius:** <isolated | subsystem | critical-path | breaking-change>

<potential ramifications of merge across consumers, performance, or data>
```

> **Security Audit `BYPASSED` Formatting Rule (`[PRBYP-02]`)**: When Phase 6 clearance comes from a recorded `⏭️ bypassed` / `bypassed` status in `.scratch/<feature-slug>/state.json` (and is not stale under Trigger H), render `- **Security Audit:** BYPASSED (<reason from state.json>)` (defaulting bare `⏭️ bypassed` to `"0 attack surface files detected"`) and **omit** all 5 vector sub-bullets (`IDOR / Tenancy`, `Server Actions Authentication`, `Boundary Input Validation`, `Mass Assignment Prevention`, `Client Secret Exposure`) so zero fabricated vector verdicts appear in the PR body.

---

## Empirical Evidence Format Example

```markdown
## Evidence

- **Before:** `npm test -- test/parser.spec.ts` failed with:
  ```text
  AssertionError: expected "Use when the user wants to confi" to equal "Use when the user wants to..."
  ```
  **After:** `npm test -- test/parser.spec.ts` passes:
  ```text
  ✓ test/parser.spec.ts (4 tests passed, 0 failures, 12ms)
  ✓ tsc --noEmit (zero diagnostics found)
  ```
```

---

## Git Mergeability & Atomic GitHub CLI Publishing Snippets

### Automated Upstream Mergeability Check

Run each check as a standalone atomic command (zero `$(...)` or `if/else` wrappers so prefix auto-approval stays intact):

```bash
git fetch origin main
```

```bash
git merge-base --is-ancestor origin/main HEAD
```

*(Exit `0` means `HEAD` is fast-forwardable from `origin/main`; non-zero means rebase via `git rebase origin/main` before drafting PR evidence.)*

### Atomic Push & GitHub CLI Publishing (Sandbox Retry Protocol)

Run each step as a separate, prefix-approvable atomic command (no `timeout`, `>/dev/null 2>&1`, or `if/else` wrappers). Attempt `BypassSandbox: false` first; if any step fails due to sandbox boundaries (`.git/*.lock: Read-only file system`, network blocked, or `not logged into any GitHub hosts` because `~/.config/gh/hosts.yml` sits outside the sandbox), immediately retry that single atomic command with `BypassSandbox: true` (preserving identical `toolSummary`):

```bash
git push -u origin HEAD
```

```bash
gh auth status
```

```bash
gh pr create --title "<type>(<scope>): <concise-imperative-summary>" --body-file .scratch/pr-body.md --base main
```

Only if `gh auth status` or `gh pr create` still fails **after** retrying with `BypassSandbox: true`, fall back to emitting the one-click PR URL (`https://github.com/<owner>/<repo>/pull/new/<branch>`).
