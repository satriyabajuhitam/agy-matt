# Architecture Decision Record (ADR) Format

ADRs live under `docs/adr/` using sequential 4-digit numbers: `0001-slug.md`, `0002-slug.md`.

> **Lazy Creation**: Only create `docs/adr/` when the first valid ADR is accepted.

---

## Canonical ADR Template

```markdown
# {Short, Imperative Title of Decision}

{1-3 sentences stating: context, decision taken, and core rationale.}
```

*An ADR can be a single paragraph.* The value is in recording **that** a decision was made and **why**, not in writing bloated boilerplate.

---

## Optional Sections (Include Only When Adding Value)

- **Status**: Frontmatter (`proposed | accepted | deprecated | superseded by ADR-NNNN`).
- **Considered Options**: Only when the rejected alternatives are non-obvious and worth remembering.
- **Consequences**: Non-obvious downstream benefits or trade-offs.

---

## Numbering Rule

Scan `docs/adr/` for the highest existing prefix number and increment by one (`0001` $\to$ `0002`).

---

## The 3 Mandatory Gates: When to Record an ADR

All three criteria must be satisfied simultaneously:

1. **Hard to reverse**: High migration or refactoring cost to undo later.
2. **Surprising without context**: A future developer would question the decision without this record.
3. **Real trade-off**: Deliberate choice between viable technical alternatives.

### Examples of What Qualifies:
- Monorepo vs multi-repo architecture.
- Communication protocol between bounded contexts (e.g., asynchronous domain events vs synchronous HTTP).
- Technology choices carrying vendor or architectural lock-in (database engine, auth provider, runtime platform).
- Strict context ownership boundaries (e.g., Customer data owned solely by Customer context; other domains reference by ID only).
- Deliberate departures from conventions (e.g., using raw parameterized SQL over an ORM for explicit performance reasons).
