# Semantic Security Audit Report Template

Render this artifact to present the findings of the `/security-audit` engine and the dedicated `security-auditor` subagent (`agents/security-auditor.md`).

---

```markdown
# Semantic Security Audit Report: {target_sha_or_ref}

> **Target Ref**: `{target_ref}`  
> **Diff Range / Scope**: `{diff_scope}`  
> **Auditor**: Semantic Security Auditor (`agents/security-auditor.md`)  
> **Timestamp**: `{timestamp_iso}`  
> **Overall Threat Verdict**: {PASSED | ACTION_REQUIRED}

---

## 1. Executive Threat Summary

| Status Indicator | Critical | High | Medium | Low | Total Findings |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **{PASSED | ACTION_REQUIRED}** | {count} | {count} | {count} | {count} | {total} |

### Risk Assessment & Scope Overview
{Brief summary of the audited scope, attack surface files inspected, and aggregate architectural risk profile.}

- **Blocking Gate Action**: {None (CLEAN) | Halts PR generation pending remediation patch application}
- **Advisory Gate Action**: {None | Propagated into PR '## Merge Danger (Blast Radius)' section}

---

## 2. Threat Matrix

| ID | Severity | Threat Vector | Target File & Line | Status |
| :--- | :--- | :--- | :--- | :--- |
| SEC-01 | Critical | Tenancy & BOLA/IDOR | `api/documents.ts#L42` | Blocking |
| SEC-02 | High | Unauthenticated Server Action | `app/actions/user.ts#L18` | Blocking |
| SEC-03 | Medium | Rate Limiting & Sensitive Endpoints | `api/auth/reset.ts#L25` | Advisory |
| SEC-04 | Low | Defensive HTTP Security Headers | `middleware.ts#L12` | Advisory |

---

## 3. Detailed Vulnerability Findings & Code Evidence

### SEC-01: {Vulnerability Title}
- **Severity**: {Critical | High | Medium | Low}
- **Threat Vector**: {Tenancy & BOLA/IDOR | Unauthenticated Server Actions | Boundary Input Validation | Mass Assignment Prevention | Client Secret Exposure}
- **Target Seam**: `{path/to/file.ts#Lxx-Lyy}`
- **Exploit Scenario & Technical Description**:
  {Detailed explanation of how an attacker or untrusted payload exploits this vulnerability and why static TypeScript compilation passed despite the flaw.}

#### Vulnerable Code Evidence
```typescript
// {Code hunk with surrounding context lines demonstrating vulnerability}
```

#### Remediation Patch Diff
```diff
--- a/{path/to/file.ts}
+++ b/{path/to/file.ts}
@@ -xx,yy +xx,yy @@
-  // Vulnerable line(s)
+  // Remediated line(s)
```

---

## 4. Defensive Hardening & Advisory Recommendations

> [!NOTE]
> Advisory findings (Medium and Low severity) do not block integration or PR generation, but highlight opportunities to strengthen the application's defense-in-depth posture.

### SEC-03 / SEC-04 Advisory Notes
1. **{Recommendation 1}**: `{Explanation of defensive hardening step, e.g. adding Rate Limiter middleware or stricter Content Security Policy headers.}`
2. **{Recommendation 2}**: `{Explanation of minor boundary or logging enhancement.}`

---

## 5. Storage & Git Invariant

- **Authoritative Storage Path**: `.scratch/security/audit-{sha}.md`
- **Session Artifact**: Rendered in the current conversation artifact directory (`<conversation-artifacts>/security-audit-{sha}.md`).
- **Git State Invariant**: `.scratch/` is intentionally git-ignored for ephemeral workspace working state. Never attempt to stage `.scratch/` via `git add`.
```
