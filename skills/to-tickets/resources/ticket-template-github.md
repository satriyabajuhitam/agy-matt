## Parent
Part of #{parent_issue_number}

**Status:** ready-for-agent
**Blocked by:** {List references to blocking issues, e.g., "#12, #14", or "None (Frontier - can start immediately)". Omit when set via native tracker dependency edges.}
**Context:** <spec_reference_or_url#Lxx-Lyy>
**Seam:** <path/to/file.ts#symbol_or_handler (Concrete public architectural seam: file path and exported symbol, class, or handler. Broad directories or ambiguous module paths are strictly prohibited.)>
**Verification:** <Targeted test command (e.g., npm test -- tests/<target>.test.ts -t "<scenario>" --bail 1 or pytest <file> -k "<tag>" --maxfail=1). Broad repository test suites strictly prohibited.>
**Guardrails:** Follow TDD Red-Green-Refactor, zero any, no internal mocking, verify tsc --noEmit.

## What to build:
{Describe the end-to-end demonstrable behavior this ticket makes work, written from the user's perspective, not a layer-by-layer technical checklist.}

## Acceptance Criteria
- [ ] **[SCENARIO-01]**: {Observable Given/When/Then behavior criterion 1}
- [ ] **[SCENARIO-02]**: {Observable Given/When/Then behavior criterion 2 (Max 2 scenarios per ticket; split >= 3 scenarios into sequential tickets)}

## Execution Notes
- Target Seam: {Specify the exact concrete architectural seam (path/to/file.ts#symbol) where external behavior will be tested. Broad directories prohibited.}
- Sizing: Must fit completely within a single fresh context window (~150k token smart zone) and strictly <= 2 scenarios.
