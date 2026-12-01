# Domain Docs: The 3-Tier Knowledge Hierarchy

How engineering skills and autonomous subagents consume and maintain this repository's domain knowledge when exploring, planning, or modifying the codebase.

---

## The 3-Tier Knowledge Hierarchy

System knowledge is structured across three authoritative, non-overlapping tiers:

| Tier | Artifact | Responsibility | Enforcing Skills & Rules |
| :--- | :--- | :--- | :--- |
| **Tier 1: Vocabulary** | `GLOSSARY.md` (or `GLOSSARY-MAP.md`) | Canonical domain terms, ubiquitous language, and explicit definitions. | `/domain-modeling`, `/grill-with-docs` |
| **Tier 2: Decisions** | `docs/adr/` | Architectural Decision Records: hard-to-reverse structural choices, trade-offs, and invariants. | `/grill-with-docs`, 3-Gate ADR Review |
| **Tier 3: Living Specs** | `docs/specs/<domain>/spec.md` | Living System Specifications: executable, permanent behavioral contracts with Given/When/Then scenarios. | `/to-spec`, `/to-tickets`, `/implement`, `/pr` |

---

## Before Exploring, Read These

1. **`GLOSSARY.md`** at the repository root, or **`GLOSSARY-MAP.md`** in multi-context repositories (points to one `GLOSSARY.md` per bounded context). Read each glossary relevant to your task.
2. **`docs/adr/`**: Read ADRs that touch the subsystem or architecture you are about to inspect or modify. In multi-context repositories, also check `src/<context>/docs/adr/`.
3. **`docs/specs/<domain>/spec.md`**: Read living specifications for the domains you are modifying to understand existing behavioral guarantees and testing seams before proposing changes.

> **Silent Proceed Invariant**: If any of these files do not exist, **proceed silently**. Do not flag their absence or suggest creating empty placeholders upfront. Skills like `/domain-modeling` and `/to-spec` generate them lazily when domain concepts, decisions, or specifications actually crystallize.

---

## File Structure

### Single-Context Repository (Default)

```text
/
├── GLOSSARY.md                         ← Tier 1: Canonical vocabulary
├── docs/adr/                           ← Tier 2: Architectural decisions
│   ├── 0001-event-sourced-orders.md
│   └── 0002-postgres-for-write-model.md
├── docs/specs/                         ← Tier 3: Living system specifications
│   ├── ordering/
│   │   └── spec.md
│   └── billing/
│       └── spec.md
└── src/
```

### Multi-Context Repository (Presence of `GLOSSARY-MAP.md`)

```text
/
├── GLOSSARY-MAP.md                     ← Points to context glossaries
├── docs/adr/                           ← System-wide decisions
├── docs/specs/                         ← System-wide living specifications
└── src/
    ├── ordering/
    │   ├── GLOSSARY.md                 ← Context vocabulary
    │   ├── docs/adr/                   ← Context decisions
    │   └── docs/specs/                 ← Context living specifications
    │       └── spec.md
    └── billing/
        ├── GLOSSARY.md
        ├── docs/adr/
        └── docs/specs/
            └── spec.md
```

---

## Operating Across the 3 Tiers

### 1. Tier 1: Use the Glossary's Vocabulary
When your output names a domain concept (in an issue title, spec, refactor proposal, hypothesis, or test name), use the exact term as defined in `GLOSSARY.md`. Do not drift to synonyms that the glossary explicitly avoids.

If a required concept is not in the glossary, that indicates either:
- You are introducing ad-hoc vocabulary the project deliberately avoids (reconsider), or
- An uncaptured domain concept has emerged (flag it for `/domain-modeling`).

### 2. Tier 2: Flag ADR Conflicts
If your proposal contradicts an existing ADR in `docs/adr/`, surface the conflict explicitly rather than silently overriding it:
> _"Contradicts ADR-0007 (event-sourced orders), but worth reopening because..."_

Evaluate significant new architectural choices against the 3 mandatory ADR gates:
1. *Reversibility Gate*: Is this a one-way door decision?
2. *Blast Radius Gate*: How many modules does this decision impact?
3. *Precedent Gate*: Does this set a conflicting precedent for other modules?

### 3. Tier 3: Living Specifications as Permanent Behavioral Contracts
Living specifications (`docs/specs/<domain>/spec.md`) define the observable behavioral guarantees of each domain.
- **Permanent Behavioral Contracts**: Once merged, living specifications are binding contracts. Agents must NEVER silently alter or delete existing requirements.
- **Dual-Mode `/to-spec`**:
  - *Greenfield Mode*: If `docs/specs/<domain>/spec.md` does not exist, synthesize a baseline Living System Specification.
  - *Brownfield Delta Mode*: If `docs/specs/<domain>/spec.md` exists, synthesize a Delta Specification with `## ADDED Requirements`, `## MODIFIED Requirements`, and `## REMOVED Requirements`.
- **Additive Scenario Invariant**: When modifying requirements, unmentioned preexisting scenarios are automatically preserved by the reconciler. Deletions must occur exclusively through `## REMOVED Requirements`.
- **Pre-PR Reconciliation**: In `/pr`, delta specifications are reconciled into `docs/specs/<domain>/spec.md` via `.agents/plugins/agy-matt/scripts/agy-matt spec --reconcile`, committing living specifications directly to version control.
