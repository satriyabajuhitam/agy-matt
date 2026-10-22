---
name: domain-modeling
description: >-
  Actively build, challenge, and sharpen a project's domain model and domain vocabulary.
  Enforces canonical terminology synchronization in GLOSSARY.md and documents
  high-impact architectural decisions via 3-gate ADR evaluation in docs/adr/.
  Use when actively building domain models, updating GLOSSARY.md, or conducting 3-gate ADR evaluation.
---

# Domain Modeling (Antigravity Edition)

Actively establish and refine the project's domain model as architectural decisions are made. 

> **Active vs. Passive**: Merely reading `GLOSSARY.md` for context is a background habit. This skill is the *active discipline* of challenging terms, inventing boundary scenarios, and committing glossary entries and ADRs to disk the moment they crystallize.

---

## File Layout Conventions

### Single-Context Repository (Default)
```text
/
├── GLOSSARY.md
├── docs/adr/
│   ├── 0001-slug.md
│   └── 0002-slug.md
└── src/
```

### Multi-Context Repository (Monorepos with `GLOSSARY-MAP.md`)
```text
/
├── GLOSSARY-MAP.md
├── docs/adr/                          ← System-wide decisions
└── src/
    ├── ordering/
    │   ├── GLOSSARY.md
    │   └── docs/adr/                  ← Context-scoped decisions
    └── billing/
        ├── GLOSSARY.md
        └── docs/adr/
```

> **Lazy Creation Rule**: Never scaffold empty documentation in advance. Create `GLOSSARY.md` only when the first domain term is established. Create `docs/adr/` only when the first ADR passes all three qualification gates.

---

## Active Disciplines During Session

### 1. Challenge Against the Glossary
Whenever the user uses a synonym or terminology that conflicts with `GLOSSARY.md`, call it out immediately:
> _"The glossary defines 'Order' as X, but you just mentioned 'Transaction'. Should we use 'Order' or has the concept shifted?"_

### 2. Sharpen Fuzzy and Overloaded Words
Identify words doing multiple jobs (e.g., "Account" meaning both "Customer" and "User") and propose exact canonical terms.

### 3. Stress-Test with Concrete Scenarios
Invent edge cases that probe concept boundaries:
> _"What happens if an Order contains items from two different fulfillment centers? Does that produce one Shipment or two?"_

### 4. Cross-Reference with Existing Code
Verify user claims against actual code. If an implementation contradiction exists, highlight it before settling the domain model.

### 5. Update `GLOSSARY.md` Inline
When a term is resolved, append or update `GLOSSARY.md` immediately—never batch updates at the end of the session. Keep definitions devoid of implementation details (see [Glossary Format](./references/GLOSSARY-FORMAT.md)).

---

## The 3 Mandatory Gates for ADRs

An Architecture Decision Record (`docs/adr/NNNN-slug.md`) must be offered **only when all three gates are satisfied**:

1. **Hard to reverse**: The cost of undoing this decision in the future is significant (e.g., database schema, event bus protocol).
2. **Surprising without context**: A future engineer reading the code would reasonably wonder *"Why did they build it this way?"*.
3. **Real trade-off**: Genuine alternatives were evaluated and rejected for specific, deliberate reasons.

If any gate is missing, skip the ADR. See [ADR Format Guide](./references/ADR-FORMAT.md) for structure and numbering conventions.
