# Technical Specification Template

Use this canonical template when synthesizing feature specifications via `/to-spec`.

---

```markdown
# Spec: {Feature Title}

## Problem Statement
{Describe the exact problem that the user or system is facing, articulated from the end user's perspective.}

## Solution
{Describe the proposed solution and user experience, articulated from the end user's perspective.}

## User Stories
{An exhaustive, numbered list of user stories covering all functional aspects of the feature.}

1. As an {actor}, I want {feature}, so that {benefit}.
2. As an {actor}, I want {feature}, so that {benefit}.
3. As an {actor}, I want {feature}, so that {benefit}.

## Implementation Decisions
{A structured list of concrete technical decisions established during planning:}

- **Modules Built / Modified**: {Names of deep modules and components affected}
- **Public Interfaces & Contracts**: {Signatures and schemas exposed across seams}
- **Architectural Constraints**: {Alignment with ADRs and domain glossary definitions}
- **Schema & Data Models**: {Entity shapes and validation schemas (e.g. Zod)}

> **Prohibition**: Do NOT include fragile raw file paths or implementation code snippets. They quickly become stale.
> **Exception**: Minimal state machine definitions, schema shapes, or reducer fragments established during a `/prototype` spike may be inlined.

## Testing Decisions
{Testing strategy and verification seams:}

- **Primary Seam**: {The single highest architectural boundary where external behavior will be tested}
- **Verification Criteria**: {Testing pure observable behavior without asserting internal private state}
- **Prior Art**: {Existing reference test files in the codebase demonstrating preferred patterns}

## Out of Scope
{Explicit list of features, refactors, or edge cases deliberately excluded from this scope.}

- {Excluded item 1}
- {Excluded item 2}

## Further Notes
{Any contextual observations, future evolution paths, or performance considerations.}
```
