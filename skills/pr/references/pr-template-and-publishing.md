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

## Git Mergeability & GitHub CLI Timeout Fallback Snippets

### Automated Upstream Mergeability Check

```bash
# Verify that origin/<base-branch> is an ancestor of HEAD with zero divergence
if [ "$(git merge-base origin/<base-branch> HEAD)" != "$(git rev-parse origin/<base-branch>)" ]; then
  echo "Branch is not fast-forwardable from upstream. Rebase required: git rebase --onto origin/<base-branch> <merge-base> HEAD"
fi
```

### Fast 2-Second GraphQL Probe & Fallback Publication

```bash
# Fast probe for GitHub GraphQL API reachability
if ! timeout 2s gh auth status >/dev/null 2>&1; then
  # API egress blocked by sandbox firewall; push via git and emit direct one-click PR URL
  git push -u origin HEAD
  # Emit direct URL: https://github.com/<owner>/<repo>/pull/new/<branch>
else
  gh pr create \
    --title "<type>(<scope>): <concise-imperative-summary>" \
    --body-file .scratch/pr-body.md \
    --base main
fi
```
