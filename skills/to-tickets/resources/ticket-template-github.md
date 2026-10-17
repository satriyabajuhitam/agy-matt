## Parent
Part of #{parent_issue_number}

## What to build
{Describe the end-to-end demonstrable behavior this ticket makes work, written from the user's perspective, not a layer-by-layer technical checklist.}

## Acceptance Criteria
- [ ] {Observable behavior criterion 1}
- [ ] {Observable behavior criterion 2}
- [ ] {Observable behavior criterion 3}

## Blocked by
{List references to blocking issues, e.g., "#12, #14", or "None (Frontier - can start immediately)". Omit when set via native tracker dependency edges.}

## Ready-to-Run Starter Prompt
```markdown
/implement #{issue_number}
Context: <spec_reference_or_url>
Seam: <Target Public Architectural Seam>
Verification: <Deterministic Test / Typecheck Command>
Guardrails: Follow TDD Red-Green-Refactor, zero any, no internal mocking, verify tsc --noEmit.
```

## Execution Notes
- Target Seam: {Specify the architectural seam where external behavior will be tested}
- Sizing: Must fit completely within a single fresh context window (~150k token smart zone).
