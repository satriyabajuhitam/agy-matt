# Security Audit: Scoping, Subagent Payload & Remediation Reference

[← Back to security-audit SKILL.md](../SKILL.md)

Detailed CLI scoping patterns, `security-auditor` `invoke_subagent` payload contract, lean chat summary template, and remediation workflows.

---

## Detailed CLI Scoping & `--all` Glob Paths

```bash
/security-audit                  # Zero-arg: git merge-base main HEAD...HEAD (or working tree on main)
/security-audit --staged         # Staged index diff only (git diff --staged)
/security-audit --branch main    # Explicit base branch comparison
/security-audit --range HEAD~2..HEAD
/security-audit --all            # Sweep all Domain A + Domain B attack surfaces
/security-audit --fix            # Opt-in Ephemeral Remediation Worker for Critical/High findings
```

### Target Surface Globs for `--all`
- **Web & Application Endpoints (Domain A)**: `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or any file declaring `'use server'`.
- **CLI, Tooling & Platform Infrastructure (Domain B)**: `scripts/**/*.sh`, `hooks/**/*.sh`, CLI `*.sh`, Python `*.py` scripts using `subprocess`/`sqlite3`/`tempfile`, and `hooks.json`.

---

## Subagent Dispatch Payload (`invoke_subagent`)

```json
{
  "Subagents": [
    {
      "TypeName": "security-auditor",
      "Role": "Semantic Security Auditor",
      "Model": "inherit",
      "Workspace": "inherit",
      "Prompt": "<original_task>\nPerform a semantic security audit on target diff <scope> (git diff <fixed-point>...HEAD).\n</original_task>\n<context_pointers>\nThreat vectors defined in agents/security-auditor.md and skills/security-audit/references/polyglot-threat-patterns.md: 5 full-stack threat vectors for Domain A (IDOR/tenancy, unauthenticated server actions, boundary schema parsing, mass assignment, client secret exposure) and Domain B vectors (subprocess injection, shell command interpolation, SQLite parameter bindings, insecure temporary file operations).\n</context_pointers>\n<instructions>\nEvaluate detected attack surfaces (Domain A routes/server actions/mutations, Domain B CLI scripts/subprocess/SQLite/tempfiles). Report findings using the standard threat matrix and generate remediation diffs for Critical/High findings.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
    }
  ]
}
```

---

## Lean Security Summary Format (15 Lines Max)

```markdown
## Semantic Security Audit Complete

| Status Indicator | Critical | High | Medium | Low | Total Findings |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **PASSED** | 0 | 0 | 0 | 0 | 0 |

📁 **Audit Report**: [`.scratch/<feature-slug>/security-audit.md`](file:///path/to/.scratch/<feature-slug>/security-audit.md)
🎯 **Next Phase**: Return to Command Center (CC) for release readiness evaluation ([ERR-EVAL-02])
```

---

## Applying Remediation Patches & Advisory Triage

### Critical & High Blocking Remediation
1. Inspect the target file with `read_file`.
2. Apply the replacement code using `edit_file` adhering strictly to the remediated pattern in [Polyglot Threat Patterns](./polyglot-threat-patterns.md).
3. Verify compilation/typechecking (`tsc --noEmit`, `python3 -m mypy`, `go vet`, `cargo check`) and tests exit 0.
4. Re-run `/security-audit` (or `/security-audit --staged`) to confirm `PASSED`.

### Medium & Low Advisory Notes
- Record accepted temporary risk under `## Merge Danger (Blast Radius)` in the PR description, or file a backlog hardening ticket (rate limiting, CSP/HSTS headers).
