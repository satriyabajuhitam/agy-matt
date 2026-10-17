# <NN>: <Ticket Title>

**What to build:**
{Describe the end-to-end demonstrable behavior this ticket makes work, written from the user's perspective, not a layer-by-layer technical checklist.}

**Blocked by:**
{List the specific ticket numbers and titles that must be resolved before this ticket can start, or "None (Frontier - can start immediately)".}

**Status:** ready-for-agent

## Acceptance Criteria
- [ ] {Observable behavior criterion 1}
- [ ] {Observable behavior criterion 2}
- [ ] {Observable behavior criterion 3}

## Ready-to-Run Starter Prompt
```markdown
/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
Context: .scratch/<feature-slug>/spec.md#Lxx-Lyy
Seam: <Target Public Architectural Seam>
Verification: <Deterministic Test / Typecheck Command>
Guardrails: Follow TDD Red-Green-Refactor, zero any, no internal mocking, verify tsc --noEmit.
```

## Execution Notes
- Target Seam: {Specify the architectural seam where external behavior will be tested}
- Sizing: Must fit completely within a single fresh context window (~150k token smart zone).
