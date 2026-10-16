# Research Note: [Topic Title / Question]

> **Note Type**: Background Delegated Research  
> **Date**: [YYYY-MM-DD]  
> **Target Framework / Library**: `[e.g. Better Auth v1.1.0, Node.js 22 LTS, Vite 6]`  
> **Status**: Verified against Primary Sources  
> **Storage Note**: Save this file in `.scratch/research/<topic-slug>.md` to avoid repo cruft.

---

## 1. Research Question & Objective

**Explicit Question**:
> *[State the precise question being investigated, including specific constraints, versions, and desired behaviors.]*

---

## 2. Executive Summary (Direct Answer)

[Provide a direct, 2–3 sentence answer to the question. Clearly state whether the capability is officially supported, requires workarounds, or is currently impossible/unsupported.]

---

## 3. Technical Findings & Verified Behavior

### Key Finding 1: [Descriptive Headline]
[Detailed explanation of the behavior, mechanism, or API design.]

```typescript
// Verified Code Example / Type Signature from Primary Source
export interface TargetInterface {
  id: string;
  scope: "organization" | "user";
}
```

### Key Finding 2: [Descriptive Headline]
[Additional finding, schema requirement, or runtime lifecycle detail.]

---

## 4. Citation & Evidence Table

Every factual claim in this document is traced back to an authoritative primary source:

| Claim / Technical Assertion | Primary Source | Exact URL Anchor | Source Tier |
| :--- | :--- | :--- | :--- |
| *[e.g., PostgreSQL adapter supports multi-schema tenancy]* | Official Docs / PostgreSQL Guide | `https://example.com/docs/adapters/postgres#tenancy` | **Tier 1 (Canonical Docs)** |
| *[e.g., Session token rotation introduced in v1.1.0]* | GitHub Release v1.1.0 Notes | `https://github.com/org/repo/releases/tag/v1.1.0` | **Tier 2 (Release Notes)** |

---

## 5. Caveats, Constraints & Breaking Changes

- **Version Compatibility**: [e.g., Requires React 19 or Node.js >= 20.9.0].
- **Edge Cases & Limitations**: [e.g., Does not support distributed clustering without Redis adapter].
- **Unverified Third-Party Claims**: [Any claims that could not be traced to Tier 1/2 sources, flagged for local testing].

---

## 6. Recommended Next Step

Based on these findings, the recommended next action for the primary agent and developer is:
- [ ] **Hand off to `/to-spec`**: The technical path is fully proven; proceed to formal specification synthesis.
- [ ] **Hand off to `/prototype`**: Ambiguity remains regarding interaction feel; execute a single-file HTML or UI spike.
- [ ] **Hand off to `/grill-with-docs`**: The research revealed multiple competing trade-offs; conduct a stateful interview to produce an ADR.
